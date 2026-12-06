# Proposal

## Why

生产环境没有 Web 端，只有 HTTP 服务；当前右侧“本轮意图理解”面板及其反馈/纠正 API 只服务于本地演示，却带来大量 UI-only 服务、DTO、路由、测试与 Prompt 展示字段。用户已确认删除这些字段与面板。同时本地对话只在首屏加载 50 条消息（25 轮），后续对话永远不显示。需要把 HTTP 表面收敛到生产真正需要的能力，并把本地验证台修到能完整展示对话。

## What Changes

- **删除分析展示 API**：
  - 删除 `GET /messages/{message_id}/analysis`、`POST /analyses/{id}/corrections`、`POST /analyses/{id}/feedback`。
  - 删除 `AnalysisQueryService`、`AnalysisCorrectionService`、`AnalysisFeedbackService`、`analysis_dto.py`、`apps/api/routers/analyses.py`、容器 wiring、相关单元/集成/契约测试。
  - 保留 `message_analyses` / `extracted_fields` 模型与表（内部处理与 Alembic 漂移检查需要）；`analysis_feedback` / `analysis_corrections` 表保留但停止写入；后续如需清理另起迁移。
- **删除前端理解面板与 UI-only 控件**：
  - 删除 `AnalysisPanel`、`FieldCorrectionForm` 及对应测试/e2e；右侧删除“理解”tab，保留“冲突/跟进”和“报告”。
  - 需求详情改为只读（字段/证据/版本），删除确认/编辑/状态/撤回/制度核验按钮与 Modal；后端 API 保留给 HTTP 客户端与授权角色。
  - 聊天纠正通过 `MODIFY_REQUIREMENT` 新版本完成，不再依赖右侧纠正表单。
- **修复对话完整展示**：
  - 前端改为无限查询/循环跟随 `next_cursor`，加载全部分页；首屏后滚到底部。
  - SSE `agent.message.completed` 后刷新最后一页或 append 事件内容；后续消息不再因 50 条首屏上限消失。
  - 不改变 `GET /sessions/{id}/messages` 的游标分页契约。
- **文档同步**：PRD/技术方案把三栏 Web 降级为本地验证工具；`docs/api.md` 删除三个分析端点；README/frontend README 更新本地验证说明。
- **不删除核心能力**：字段抽取、需求台账、冲突、问题计划、报告、DLP、审计、确认/撤回/制度核验 API 均保留。

## Scope rationale

本 change 的三部分属于同一个“本地验证台及其 API 表面”的收尾工作：删除分析面板必须同时删除其唯一消费者 API；字段展示要求随之下沉到需求详情；25 轮分页是本地验证台展示正确性的缺陷。它不是把独立功能与重构混在一起，也不改变生产 HTTP 服务的核心行为。因此保留为一个 change，避免分析面板删除后留下半套 API/半套前端。

## Capabilities

### New Capabilities

- `conversation-history`: 本地验证台完整展示会话历史（含首屏之后的消息）与实时增量消息。

### Modified Capabilities

- `intent-analysis-panel`: 该能力整体移除（右侧意图理解面板、历史固定/回到最新、会话切换重置）。
- `field-extraction`: 抽取结果的展示范围从“右侧面板 + 需求详情”收敛为“需求详情”；字段抽取与证据行为不变。

## Traceability

- 用户决策（2026-12-04）：生产无 Web；删除分析展示 API/面板；保留 HTTP 服务。
- PRD：
  - WEB-007 / 6.6 右侧本轮意图理解面板：从生产交付范围移除，降级为历史/本地验证能力；delta 中标注为 REMOVED。
  - SC-005 “Web 三栏核心流程完成率”：从生产验收移除；本地验证台只保留对话、需求、冲突、报告。
- 基线 `specs/001-requirement-collection-mvp/spec.md`：
  - **移除** FR-009（右侧面板展示意图/字段/风险/下一步）作为生产要求；字段抽取与证据仍由后端保留。
  - FR-017 字段纠正：由聊天 `MODIFY_REQUIREMENT` + 版本/审计替代，不再要求 Web 纠正表单。
- 技术方案 7.4 右侧意图理解：移除生产展示；内部 `message_analyses` 保留。

## Impact

- API：删除 3 个分析展示/反馈/纠正端点；消息分页、需求、报告、控制、确认/撤回/核验 API 不变。
- 应用/基础设施：删除 3 个 UI-only service 与 DTO/router/wiring；保留分析与字段模型、仓库读取方法（供内部使用）。
- 前端：删除 analysis feature、理解 tab、需求详情操作按钮；新增全量分页加载与 SSE 增量刷新。
- 数据库：无结构变更；feedback/correction 表保留但停止写入。
- 测试：删除分析面板/纠正/反馈用例；新增 50+ 消息分页、SSE 增量、只读需求详情用例。
- 文档：PRD/技术方案/architecture/api/README。
- 规格：`field-extraction` 的展示范围随 delta spec 收敛到需求详情。

## Dependencies

- 必须先归档 change 2、3、4：本 change 删除的分析读模型在 change 2 中仍被提及，change 4 的 ReplyRouter 依赖分析/回复语义稳定。
- 本 change 删除的分析 API 与前端面板不再被后续 change 复用；若未来需要外部分析展示，另起 change。

## Non-goals

- 不删除 `message_analyses` / `extracted_fields` / `analysis_feedback` / `analysis_corrections` 表，不做破坏性迁移。
- 不改变 REST 消息分页契约（仍为 `cursor + limit + next_cursor`）。
- 不删除冲突、问题计划、报告、控制、确认/撤回/制度核验 API。
- 不改变内部意图分析/字段抽取/自动确认/回复路由行为；只调整 `field-extraction` 的展示范围。
- 归档后若 `intent-analysis-panel` 主 spec 变成 0 需求空壳，需按 OpenSpec 支持的方式退役或标注，不在本 change 的代码范围。
- 不实现流式 token 输出；只修复完整历史展示与增量消息刷新。
- 不改变生产 HTTP 服务的认证、RLS、审计或 DLP。
