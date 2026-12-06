# Design

## Context

- 生产形态没有 Web 端，只有 HTTP 服务；前端是本地验证台。
- 右侧“本轮意图理解”面板依赖 `GET /messages/{id}/analysis`、`POST /analyses/{id}/corrections`、`POST /analyses/{id}/feedback`，以及 `AnalysisQueryService` / `AnalysisCorrectionService` / `AnalysisFeedbackService` / `analysis_dto.py` / `apps/api/routers/analyses.py`。
- 现有前端 `api.listMessages(sessionId)` 默认 `limit=50`，后端按 `message_order ASC` 返回第一页，前端不跟随 `next_cursor`；50 条消息 = 25 轮（用户+助手），所以第 26 轮起不显示。
- `message_analyses` / `extracted_fields` 是内部处理与证据链的一部分；`analysis_feedback` / `analysis_corrections` 是 UI-only 表。
- CI 有 Alembic 模型-迁移漂移检查（`.github/workflows/ci.yml`），不能直接删表/模型而不做破坏性迁移。

## Goals / Non-Goals

**Goals:**

- 删除分析展示/反馈/纠正 API 与 UI-only 服务/组件/测试。
- 保留内部 `message_analyses` / `extracted_fields` 与所有核心领域能力。
- 本地验证台完整展示会话历史（含首屏之后的消息）与实时增量。
- 文档明确生产 HTTP-only、Web 仅本地验证。

**Non-Goals:**

- 不做破坏性数据库迁移；不删 feedback/correction 表。
- 不改消息分页 REST 契约（cursor + limit + next_cursor）。
- 不删除冲突、问题计划、报告、控制、确认/撤回/制度核验 API。
- 不改变内部意图分析、字段抽取、自动确认、回复路由。
- 不实现 token 流式输出。

## Decisions

### D1. 删除分析展示 API 与服务，保留内部模型

- 删除：
  - `apps/api/routers/analyses.py` 三个端点；
  - `analysis_query_service.py`、`analysis_correction_service.py`、`analysis_feedback_service.py`、`analysis_dto.py`；
  - `container.py` 的 wiring、`apps/api/main.py` 的 router include、`dependencies.py` 对应字段；
  - `analysis.corrected` SSE 事件与相关测试。
- 保留：
  - `message_analyses` / `extracted_fields` 模型、表与仓库读取（证据、报告、内部审计需要）。
  - `analysis_feedback` / `analysis_corrections` 模型与表；停止写入，保留历史；后续如需清理另起破坏性迁移并获批。
  - `analysis.completed` 事件（内部可观测性与消息刷新；不含展示字段）。
- 理由：生产没有分析展示消费者；保留内部数据不破坏证据链与漂移检查。
- 备选：保留极简 `GET /messages/{id}/analysis`（拒绝：用户明确要求删除；本地验证台不需要）。

### D2. 前端删除理解面板与操作按钮

- 删除 `frontend/src/features/analysis/` 整个目录（`AnalysisPanel`、`FieldCorrectionForm`、测试）。
- `WorkspacePage` 删除“理解”tab；右侧保留“冲突 / 跟进”和“报告”，默认进入冲突。
- 删除 `analysisSelection.ts` 与 `workspaceStore` 中仅供分析面板使用的选择逻辑；保留消息高亮/来源定位所需的 `selectedMessageId`。
- `RequirementDetail` 改为只读：保留字段、证据、版本历史、状态历史、制度核验展示；删除确认/编辑/状态/撤回/制度核验按钮与 `ActionModal`。
- 后端 `confirm/withdraw/status/authority-verifications` API 保留，供 HTTP 客户端与授权角色使用。
- 聊天纠正通过 `MODIFY_REQUIREMENT` 新版本 + 证据 + 审计完成。

### D3. 完整历史与增量

- 前端将 `messagesQuery` 改为 `useInfiniteQuery`，`getNextPageParam` 读取 `next_cursor`；首次加载自动请求后续页直到 `next_cursor` 为空。
- 合并页面时按 `message_order` 去重排序；滚动到底部。
- SSE `agent.message.completed` / `message.accepted` / `requirement.*` 后 `invalidateQueries(messages)`，TanStack Query 重新取所有页；本地验证台可接受。若历史很长，后续可改为只刷新最后一页或 append 事件内容（本次不做）。
- 不改变后端 `GET /sessions/{id}/messages` 的游标分页契约。
- 保留 `Restore` 快照的 `message_order_contiguous` 校验。

### D4. API 与容器清理

- 删除 `apps/api/routers/analyses.py` 与 `main.py` include。
- `container.py`/`dependencies.py` 删除三个 service 字段与构造。
- `AnalysisRepository` 保留分析与字段读取；删除仅供 UI 的 `corrections_for`/`add_correction`/`add_feedback` 方法（模型保留）。
- `AnalysisFeedbackType` 枚举保留（模型 check constraint 依赖），代码不再写入。
- 更新 `tests/contract`/`tests/integration` 中分析端点用例；新增“端点不存在”的契约断言（404/405）。

### D5. 文档与验收

- PRD：把三栏 Web 从生产 P0 降为本地验证工具；WEB-007/6.6 标注为本地验证；删除生产验收中的 Web 三栏完成率。
- 技术方案 7.4：右侧意图理解改为本地验证/历史；生产只保留 HTTP。
- `docs/api.md`：删除三个分析端点；说明消息分页与完整历史由客户端跟随 cursor。
- `docs/architecture.md`：第 3/8/9 节删除分析面板相关描述；补充分页与本地验证台。
- README/frontend README：生产 HTTP-only；本地启动与验证说明。
- 基线 `specs/001-*`/`.specify/` 只读，不修改；在 proposal 中标注 FR-009 移除。

## Risks / Trade-offs

- [外部 HTTP 客户端依赖分析端点] → 生产定位是聊天/HTTP；若确有消费者，需在后续 change 增加新的只读端点；本次按用户决策删除。
- [删除 UI-only 服务但保留表] → 漂移检查通过；表保留历史；代码不再写入；后续清理需单独迁移。
- [全量分页在长会话下变慢] → 本地验证台可接受；先保证正确性；后续可改“加载更早”。
- [SSE 全量重取导致闪烁] → 保持消息 key 稳定；后续可优化为 append。
- [需求详情只读影响本地确认测试] → 确认/撤回通过聊天意图与 HTTP API 测试；UI 不再覆盖。

## Migration Plan

1. 删除 API 路由/wiring/services/DTO 与测试；跑后端测试与漂移检查。
2. 删除前端 analysis 目录/理解 tab/需求详情操作；更新 workspace 测试。
3. 改为 `useInfiniteQuery` 并验证 50+ 消息与 SSE 增量。
4. 更新 API 文档/PRD/技术方案/README。
5. 跑 `npm run lint/typecheck/test:unit/build`、`pytest`、`ruff`、`pyright`、`openspec validate --strict`。
6. 回滚：从 Git 恢复删除的代码/路由/组件；表与数据未动，无迁移回滚。

## Open Questions

- 无。若未来需要外部分析展示，另起 change 设计只读端点。
