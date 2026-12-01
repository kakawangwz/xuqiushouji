# Design

## Context

见 `proposal.md` 的 Why。当前实现：

- `WorkspacePage` 计算 `analysisMessageId = selectedMessageId ?? latestUserMessage?.message_id`。`frontend/src/features/workspace/WorkspacePage.tsx:94-95`
- 点击用户消息时 `setSelectedMessage(messageId)`；store 中 `selectedMessageId` 是全局 Zustand 状态。`frontend/src/features/conversation/ConversationPanel.tsx:94-99`、`frontend/src/shared/state/workspaceStore.ts:10,26,32`
- 没有任何生产代码清空 `selectedMessageId`；`reset()` 仅测试使用。`frontend/src/shared/state/__tests__/workspaceStore.test.ts:6,14`
- `AnalysisPanel` 按 messageId 查询解析；SSE 只 invalidate 查询，不改变选中。`frontend/src/features/analysis/AnalysisPanel.tsx:30-34`、`WorkspacePage.tsx:56-58`

## Goals / Non-Goals

**Goals:**

- 默认跟随最新用户消息解析。
- 点击历史消息可固定查看；不强行跳走。
- 发送新消息、切换会话时回到最新/清空残留。
- 保留历史回看能力。

**Non-Goals:**

- 不改后端分析接口、解析内容或 LLM。
- 不改左侧需求卡与右侧解析的既有联动规则。
- 不做 URL 深链、协同或消息分享。
- 不改面板布局与字段展示。

## Decisions

### D1. 用现有 `selectedMessageId` 表达两种模式

- `selectedMessageId == null`：跟随最新用户消息。
- `selectedMessageId != null`：固定查看该历史消息。
- 为什么新增状态：不需要；现有计算已经表达“选中优先，否则最新”，问题只是缺少清空与提示。新增 `followLatest` 布尔会产生两种可冲突状态。
- 备选：新增 `pinnedMessageId` 与 `followLatest`（更显式但冗余）；URL query `?message=`（可分享，但改动更大，本 change 不做）。

### D2. 只信任当前会话内的选中消息

- `WorkspacePage` 计算 `selectedInSession = messages.some(m => m.message_id === selectedMessageId) ? selectedMessageId : null`。
- `analysisMessageId = selectedInSession ?? latestUserMessage?.message_id ?? null`。
- 为什么：即使 store 残留了上一个会话的 id，也不会请求/展示跨会话解析；这是比单纯 `useEffect` 更稳的防线。
- 风险：如果消息列表分页且选中的历史消息不在当前页，会被当作 null；当前 `listMessages` 返回会话消息列表，暂未分页，可接受；若未来分页，需要按 id 拉取或保留选中。
- 备选：只在 `sessionId` 变化时 `setSelectedMessage(null)`（仍可能有一帧旧数据）；采用 D2 + effect 双保险。

### D3. 会话切换重置

- `WorkspacePage` 在 `sessionId` 变化时调用 `setSelectedMessage(null)`；不清空草稿、需求选择或面板 tab。
- 为什么不用 store `reset()`：`reset()` 会清空草稿、需求选择和 tab，超出本 change 范围。
- 备选：把 store 按 sessionId 分片（更彻底，但改动大）。

### D4. 发送消息清空固定

- `ConversationPanel` 的 `sendMutation.onSuccess` 调用 `setSelectedMessage(null)`。
- 为什么：用户刚发送消息，最关心的是自己新消息的解析；清空 pin 后 `analysisMessageId` 自然落到最新用户消息。
- 失败发送不清空（`onError` 不处理），避免用户还在看历史时因失败被跳走。
- 备选：保留 pin，仅显示“有新消息”徽标；可行但不如直接回到最新符合直觉。

### D5. 历史固定提示与“有新解析”入口

- `WorkspacePage` 计算：
  - `isPinned = analysisMessageId === selectedMessageId && selectedMessageId != null`
  - `hasNewer = isPinned && latestUserMessage?.message_id !== selectedMessageId`
- 传给 `AnalysisPanel` 的 props：`isPinned`、`hasNewer`、`onReturnLatest`。
- `AnalysisPanel` 在顶部显示：
  - 固定历史时：“正在查看历史解析”+“回到最新”按钮。
  - 有更新解析时：非阻塞“有新解析，回到最新”按钮。
- 点击“回到最新”调用 `setSelectedMessage(null)`；不切换 tab、不滚动对话区（除非产品后续要求）。
- 为什么非阻塞：用户可能正在核对历史解析，自动跳走会打断；PRD 只要求默认最新与历史回看，不要求强制跳转。

### D6. 测试策略

- store 单元测试：设置/清空选中、reset 语义不变。
- `WorkspacePage`/`AnalysisPanel` 组件测试（如现有测试栈支持）：null 时传最新；固定时传历史；hasNewer 提示；回到最新回调。
- E2E：发送 A、B → 点击 A → 断言右侧 A → 发送 C → 断言右侧仍是 A 且出现“有新解析” → 点击“回到最新” → 断言右侧 C；切换会话验证不显示 A。
- 无后端测试变更。

## Risks / Trade-offs

- [用户正在看历史] 新解析到达时自动跳走会打断 → D5 使用提示而非自动跳转。
- [消息列表不完整] 选中消息不在当前 `messages` 列表时会退回最新 → D2 的 `selectedInSession` 防御；若未来分页，需要调整。
- [SSE 时序] 新消息已发送但解析未完成 → 面板显示最新消息但 `AnalysisPanel` 显示“尚无解析结果”，解析完成后自动刷新；可接受。
- [会话切换一帧闪烁] effect 在渲染后执行 → D2 的 `selectedInSession` 已避免展示旧会话内容。
- [需求选择残留] `selectedRequirementId` 仍可能跨会话保留 → 本 change 不处理，避免扩大范围；如需处理另起 change。

## Migration Plan

- 纯前端变更，无数据/API 迁移。
- 发布：合并前端代码与测试。
- 回滚：回退前端提交；历史解析与后端数据不受影响。

## Open Questions

- 无阻塞性开放问题。若未来需要“深链到某条解析”或“需求卡带动右侧切换”，另起 change。
