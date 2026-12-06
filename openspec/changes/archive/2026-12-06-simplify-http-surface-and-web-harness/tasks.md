# Tasks

## 1. 后端分析展示 API 删除

- [x] 1.1 删除 `apps/api/routers/analyses.py`、`apps/api/main.py` 的 include、`container.py`/`dependencies.py` 的 `analysis_query`/`analysis_correction`/`analysis_feedback` wiring；验证：`uv run pytest tests/contract -q` 中三个端点返回 404/405，其余 API 测试通过。
- [x] 1.2 删除 `AnalysisQueryService`、`AnalysisCorrectionService`、`AnalysisFeedbackService`、`analysis_dto.py` 及相关测试；保留 `message_analyses`/`extracted_fields`/`analysis_feedback`/`analysis_corrections` 模型与表；验证：`uv run python -m roster_agent.config.migration_check` 无漂移。
- [x] 1.3 删除 `AnalysisRepository.corrections_for`/`add_correction`/`add_feedback` 与 `analysis.corrected` 事件写入；保留分析与字段读取；验证：新增/更新 `tests/unit/test_analysis_repository.py`，`uv run pytest tests/unit/test_analysis_repository.py -q` 通过。
- [x] 1.4 更新 `docs/api.md` 删除 `GET /messages/{id}/analysis`、`POST /analyses/{id}/corrections`、`POST /analyses/{id}/feedback`；验证：`grep -n "analyses/" docs/api.md` 无命中（历史归档除外）。

## 2. 前端理解面板与操作删除

- [x] 2.1 删除 `frontend/src/features/analysis/`（`AnalysisPanel`、`FieldCorrectionForm`、测试）与对应 e2e；验证：`npm run typecheck` 无引用错误。
- [x] 2.2 `WorkspacePage` 删除“理解”tab 与 `analysisSelection`，右侧保留冲突/报告并默认冲突；保留消息高亮/来源定位；验证：`npm run test:unit -- --run` 相关用例通过。
- [x] 2.3 `RequirementDetail` 改为只读：删除确认/编辑/状态/撤回/制度核验按钮与 `ActionModal` 及 mutations；保留字段/证据/版本/状态历史/制度核验展示；验证：`npm run test:unit -- --run` 需求详情用例更新并通过。
- [x] 2.4 前端测试与 e2e 清理：删除分析面板/纠正/反馈用例；保留需求来源定位与报告用例；验证：`npm run test:e2e` 在本地起服务后通过。

## 3. 完整历史与增量

- [x] 3.1 将 `WorkspacePage` 的 `messagesQuery` 改为 `useInfiniteQuery`，`getNextPageParam` 读取 `next_cursor`，首次自动加载所有页并按 `message_order` 去重排序；验证：新增前端单测构造 80 条消息，断言第 51–80 条可见。
- [x] 3.2 SSE `agent.message.completed`/`message.accepted`/`requirement.*` 后失效消息查询并重新取所有页；验证：新增 SSE 单测断言新消息在列表中且早前消息不丢失。
- [x] 3.3 保持 `GET /sessions/{id}/messages` 契约不变；验证：`uv run pytest tests/contract -q` 消息分页用例不变且通过。
- [x] 3.4 更新 `README.md`/`frontend/README.md` 本地验证说明；验证：文档说明生产 HTTP-only、Web 仅本地验证、完整历史加载方式。

## 4. 文档与验收

- [x] 4.1 更新 PRD：三栏 Web 降为本地验证；WEB-007/6.6 标注本地验证；移除生产验收中的 Web 三栏完成率；验证：PRD 不再把 Web 面板列为生产 P0。
- [x] 4.2 更新技术方案 7.4 与 `docs/architecture.md`：生产 HTTP-only、分析展示删除、分页/本地验证台；验证：文档不再描述生产右侧意图面板。
- [x] 4.3 新增 `specs/field-extraction/spec.md` delta：两条展示要求收敛到需求详情；验证：`openspec validate simplify-http-surface-and-web-harness --strict` 通过，且 delta 保留原 scenario 名称。
- [x] 4.4 更新 `openspec/specs/intent-analysis-panel` 的归档说明与 README 链接；验证：`openspec list --specs` 不再把该能力作为当前能力（归档后）。
- [x] 4.5 归档后检查 `openspec/specs/intent-analysis-panel/spec.md` 是否为 0 需求空壳；若是，按 OpenSpec 支持的退役方式删除或标注 deprecated，并在 README 说明。

## 5. 门禁

- [x] 5.1 跑后端门禁：`uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest -q`；验证：全部通过。
- [x] 5.2 跑前端门禁：`npm run lint && npm run typecheck && npm run test:unit -- --run && npm run build`；验证：全部通过。
- [x] 5.3 运行 `openspec validate simplify-http-surface-and-web-harness --strict`；验证：通过。

## Workflow follow-up

- 归档顺序：本 change 必须在 change 2、3、4 之后归档。
- 项目评审通过后归档本 change；确认 `intent-analysis-panel` 从主 specs 移除；若留空壳，按 OpenSpec 支持的方式退役或标注。
- 归档后更新 `openspec/specs/field-extraction/spec.md` 的 Purpose，删除“右侧面板”表述（delta 不能改 Purpose）。
- 若未来需要外部分析展示，另起 change 设计只读端点，不复用已删除的反馈/纠正 API。
