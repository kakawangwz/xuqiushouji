# Design

## Context

见 `proposal.md` 的 Why。当前事实：

- `message_analyses`、`extracted_fields` 表仍在，`AnalysisRepository` 仍提供 `latest_for_message`、`history_for_message`、`fields_for`。
- `apps/api/routers/analyses.py`、`analysis_dto.py`、`analysis_query_service.py`、`frontend/src/features/analysis/AnalysisPanel.tsx` 已在工作区删除；当前 API router 没有 analyses，前端右栏只有“冲突/跟进”和“报告”。
- `WorkspacePage` 已保留 `selectedMessageId` 与 `clearSelectedMessage`，`ConversationPanel` 点击用户消息会 `setSelectedMessage`；发送消息时会 `clearSelectedMessage`。
- `queryKeys.analysis(messageId)` 已存在。
- 旧 `AnalysisPanel` 依赖的纠正/反馈服务已删除，本 change 不恢复写操作。
- 当前分析提案为 v1.3.0；读取层只展示持久化的 `primary_intent`、`secondary_intents_json`、`proposal_json` 与字段表，不重新推理。

## Goals / Non-Goals

**Goals:**

- 恢复右侧“本轮理解”只读面板与读取 API。
- 默认跟随最新用户消息；点击历史消息固定；可回到最新；切换会话清空。
- 展示意图、维度、字段（标签/值/置信度/状态/来源区间）、歧义、风险、模型/prompt 与分析状态。
- 无权限/无解析/失败时有明确状态。

**Non-Goals:**

- 不恢复字段纠正、确认、反馈按钮或 `analysis_feedback` 写操作。
- 不改变分析、回复、问题计划、需求台账或报告。
- 不新增全局解析查询或跨会话视图。
- 无数据库迁移。

## Decisions

### 1. 恢复只读 `GET /messages/{message_id}/analysis`

**选择**：新增只读 router，路由为 `GET /messages/{message_id}/analysis`；返回 `current`（最新成功尝试，若全部失败则最新失败尝试）与 `history`。DTO 包含：

- `message_id`、`analysis_status`、`attempt_no`、`schema_version`
- 主/附加意图、`dimensions`
- `fields[]`：`field_code`、`label_zh`、`dimension_label`、`raw_text`、`display_value`、`confidence_level`、`field_status`、`source_start_utf16`、`source_end_utf16`
- `ambiguities[]`、`risk_flags[]`
- `model_provider`、`model_name`、`prompt_version`、`created_at`

不返回 corrections；不提供写端点。

**替代方案**：复用旧 `AnalysisResponse`（拒绝：包含已删除的 corrections/feedback 概念）；新增 session 级聚合接口（拒绝：当前需求是单消息面板）。

### 2. 读取服务只做授权 + 组装

**选择**：`IntentInspectionService.get(principal, message_id)`：

1. `messages.get` 取消息；不存在 → `ResourceNotFound`
2. `sessions.get` 取会话；`authz.ensure_can_read`
3. `analyses.history_for_message` + `fields_for`
4. 选 `current`：最后一条 `SUCCEEDED`，否则最后一条尝试
5. 字段标签从 Field Catalog 取，展示值用 `format_field_value`

不写数据库、不调用 LLM。

**理由**：复用现有表和授权；避免把旧 corrections 逻辑带回来。

### 3. 前端面板只读，独立于纠错表单

**选择**：新增 `IntentPanel`（或从旧 `AnalysisPanel` 裁剪）：

- `messageId` 由 `selectedMessageId ?? latestUserMessageId` 决定
- 固定历史时显示“正在查看历史解析”与“回到最新”
- 新解析到达时，如果固定历史，显示非阻塞“有新解析，回到最新”
- 面板展示意图、维度、字段表格、歧义、风险、模型/prompt；无解析/排队/失败时显示状态
- 不渲染纠错/反馈按钮

**理由**：用户当前需要“看见理解结果”，写操作涉及已删除的纠错服务，单独 change 再做。

### 4. 右栏增加“理解”Tab 并默认打开

**选择**：`WorkspacePage` 右栏 tabs 增加 `analysis`（“本轮理解”），默认 `rightTab="analysis"`；现有“冲突/跟进”“报告”保留。点击用户消息继续设置 `selectedMessageId`；发送消息已有 `clearSelectedMessage`，面板自动回最新。

**理由**：保持现有三栏布局；不新增大页面。

### 5. 状态优先级

**选择**：面板状态顺序：

1. 无 messageId → 空状态“选择用户消息”
2. query loading → 加载中
3. 消息处理中且无 analysis → “解析中/排队中”
4. API 404/无解析 → “尚无解析结果”
5. 有 analysis → 展示

不把上一条消息的解析作为当前消息的替代展示。

## Risks / Trade-offs

- **[旧 DTO 依赖已删除的 corrections 服务]** → 新 DTO 只含只读字段；不恢复 corrections。
- **[当前分析 proposal 字段与旧面板不一致]** → 只展示持久化字段和已知 proposal 键；缺失的 `operation_types`/`next_action` 不展示，不推断。
- **[固定历史后新解析到达]** → 非阻塞提示 + “回到最新”；不自动跳转。
- **[无权限信息泄露]** → 通过 message→session→authz 校验；跨租户返回 404/拒绝。
- **[SSE 未触发 invalidate]** → 继续使用现有 `agent.message.completed` / `analysis.completed` 事件 invalidate messages；面板 query key 随 messageId 变化；必要时在 `analysis.completed` 事件里 invalidate `analysis`。

## Migration Plan

1. 后端新增只读 DTO/service/router，注册 container 与 API。
2. 前端新增 API/type/panel，右栏加 Tab。
3. 重启 API；前端 Vite 热更新；Worker 不需要重启（读取持久化数据）。
4. 无数据库迁移。
5. 回滚：移除 router/panel/tab；无数据影响。

## Open Questions

无。字段纠正/反馈是否恢复留待后续 change。
