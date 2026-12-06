# Proposal

## Why

报告生成在 `CLARIFYING` / `LISTENING` 会话下必然失败：`ReportService.generate` 允许从这些状态生成报告，但 `SessionEvent.REPORT_GENERATED` 的状态迁移表缺少 `CLARIFYING` 和 `LISTENING` 两个入口，导致 `InvalidStateTransition`，事务回滚，报告请求变为 `FAILED`，前端列表无报告，用户无法预览或下载。

实测会话 `f4661f9f...` 为 `CLARIFYING`，STAGE/FINAL 报告请求均为 `FAILED | InvalidStateTransition`；而 `REPORT_READY` 会话的已有报告列表和 Markdown 预览均正常。另有一个 UX 缺口：前端轮询到 `FAILED` 后静默结束，用户只看到“暂无报告”，不知道失败原因。

## What Changes

- 补齐会话状态迁移：`CLARIFYING --REPORT_GENERATED--> REPORT_READY`、`LISTENING --REPORT_GENERATED--> REPORT_READY`，与 `ReportService` 已允许的状态集合对齐。
- 增加状态机单测和“从 CLARIFYING 生成报告”的集成测试，覆盖报告请求成功、快照可读取。
- `ReportRequestResponse` 增加可选 `error_code`；前端报告轮询在 `FAILED` 时展示错误码，不再静默结束。
- 轮询超时仍未完成时提示“报告仍在生成，请稍后刷新”，保留报告列表刷新。
- 报告列表、Markdown 预览和下载逻辑保持现状；已有报告继续可查看/下载。

## Non-goals

- 不修改报告内容、快照结构、Markdown 模板或下载实现。
- 不改变 `COLLECTING` / `REVIEWING` 的现有报告行为。
- 不新增报告类型、审批流或数据库 schema。
- 不恢复已删除的分析纠错/反馈端点。

## Capabilities

### New Capabilities

- `report-generation`: 定义从哪些会话状态允许生成报告、生成后的状态迁移，以及报告请求失败/进行中的可见状态。

### Modified Capabilities

- 无

## Impact

- `src/roster_agent/domain/session/policies.py`
- `src/roster_agent/application/dto/api_models.py`、`report_service.py`
- `frontend/src/features/reports/ReportPanel.tsx`、`frontend/src/shared/api/types.ts`
- `tests/unit/test_session_policies.py`、`tests/integration/test_us6_reports.py`、`tests/contract/test_reports.py`
- 无数据库迁移；报告快照和下载链路不变
