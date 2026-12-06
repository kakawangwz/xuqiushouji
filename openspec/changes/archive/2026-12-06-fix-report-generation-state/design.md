# Design

## Context

见 `proposal.md` 的 Why。关键事实：

- `ReportService.generate` 在成功写入快照后，对 `COLLECTING / REVIEWING / CLARIFYING / LISTENING` 调用 `resolve_transition(current, REPORT_GENERATED)`。
- `domain/session/policies.py` 的 `TRANSITIONS` 只有 `COLLECTING`、`REVIEWING` 的 `REPORT_GENERATED`，缺少 `CLARIFYING`、`LISTENING`。
- 异常发生在快照写入之后、事务提交之前，导致快照回滚；`report_requests` 记录 `FAILED | InvalidStateTransition`。
- 前端 `ReportPanel` 轮询到 `FAILED` 后 `break`，只刷新列表，没有提示；用户看到空列表。
- 已有 `REPORT_READY` 会话的报告列表与 Markdown 预览验证为 200，下载链路不需要改动。

## Goals / Non-Goals

**Goals:**

- 允许从 `CLARIFYING` / `LISTENING` 生成报告，并迁移到 `REPORT_READY`。
- 报告请求失败时把 `error_code` 暴露给前端并显示。
- 轮询超时给出“仍在生成”提示，不伪造成功/失败。
- 用状态机单测、报告集成测试和前端组件测试固定行为。

**Non-Goals:**

- 不修改报告内容、快照 JSON、Markdown 模板、下载实现。
- 不改变 `COLLECTING` / `REVIEWING` 的报告语义。
- 不新增报告类型、审批或数据库迁移。
- 不恢复分析纠错/反馈。

## Decisions

### 1. 补齐两个状态迁移

**选择**：在 `TRANSITIONS` 增加：

```python
(SessionStatus.CLARIFYING, SessionEvent.REPORT_GENERATED): frozenset({SessionStatus.REPORT_READY})
(SessionStatus.LISTENING, SessionEvent.REPORT_GENERATED): frozenset({SessionStatus.REPORT_READY})
```

**理由**：报告服务已经把这两个状态纳入“可生成报告”集合；报告快照会单列未决澄清/冲突，因此不需要先强制进入 REVIEWING。补齐迁移是对齐既有意图，不是放宽报告内容约束。

**替代方案**：先迁移到 `REVIEWING` 再生成（拒绝：多一次状态跳转，且报告服务没有要求）；只允许 `COLLECTING`/`REVIEWING`（拒绝：与报告服务当前集合冲突）。

### 2. `ReportRequestResponse` 暴露 `error_code`

**选择**：DTO 增加可选 `error_code`，`_request_response` 从 `ReportRequest.error_code` 读取；前端类型同步。轮询到 `FAILED` 时显示错误码。

**理由**：当前失败请求在 API 里只有 `status=FAILED`，用户无法知道原因；错误码是已有持久化字段，无需 schema 迁移。

**替代方案**：新增错误详情端点（拒绝：过度设计）；只显示通用失败（拒绝：不利于定位状态机/权限问题）。

### 3. 前端轮询的三种结果

**选择**：`ReportPanel` 轮询：

- `SUCCEEDED`：提示成功并刷新列表
- `FAILED`：展示错误码并刷新列表
- 达到等待上限：提示“报告仍在生成，请稍后刷新”，不显示成功/失败

报告卡片增加“刷新”按钮，触发 reports query refetch，避免用户只能刷新整页。

**理由**：报告生成是异步的，前端不能把“没轮询到”当成失败；失败必须有可见反馈。

### 4. 测试覆盖

- `tests/unit/test_session_policies.py`：参数化断言 4 个活跃状态都能 `REPORT_GENERATED -> REPORT_READY`。
- `tests/integration/test_us6_reports.py`：新增从 `CLARIFYING` 生成报告的用例，断言请求 `SUCCEEDED`、快照存在、会话 `REPORT_READY`。
- `frontend` `ReportPanel` 测试：轮询到 `FAILED` 显示错误码；超时提示仍在生成。

## Risks / Trade-offs

- **[从 LISTENING 生成报告会退出静默]** → 报告是用户显式动作；生成后进入 `REPORT_READY` 符合现有报告语义；测试覆盖。
- **[error_code 可能为空]** → 前端回退显示通用“报告生成失败”；不暴露内部堆栈。
- **[轮询窗口过短]** → 保留“仍在生成”提示和刷新按钮，不把未完成当失败。
- **[报告与未决澄清并存]** → 报告快照已有 unresolved 单列；不改变内容策略。

## Migration Plan

1. 修改状态机、Report DTO/service、前端面板与类型。
2. 增加单测/集成/前端测试。
3. 重启 API 与 reports Worker（Worker 执行状态迁移）；前端 Vite 热更新。
4. 无数据库迁移。
5. 回滚：恢复状态机与 DTO 字段；无数据影响。

## Open Questions

无。
