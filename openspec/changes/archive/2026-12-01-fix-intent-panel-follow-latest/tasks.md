# Tasks

> 以下为待批准后的实施清单；本轮只创建 OpenSpec 工件，不执行实现。每项 ≤2 小时，验证命令写在任务内。

## 1. Store 语义

- [x] 1.1 在 `workspaceStore` 明确 `selectedMessageId=null` 表示跟随最新，并提供清空选中消息的 action（或复用 `setSelectedMessage(null)`）；补 store 单测；验证：`npm --prefix frontend run test:unit -- --run src/shared/state/__tests__/workspaceStore.test.ts`（≤1h）
- [x] 1.2 在 `WorkspacePage` 增加 `selectedInSession` 派生：只有当前会话消息列表中的 id 才作为选中，否则回退最新；补组件/纯函数测试；验证：`npm --prefix frontend run test:unit -- --run src/features/workspace/__tests__/WorkspacePage.test.tsx`（≤2h）

## 2. 发送与会话切换

- [x] 2.1 `ConversationPanel.sendMutation.onSuccess` 清空历史固定选择，使新消息解析成为当前视图；补组件测试；验证：`npm --prefix frontend run test:unit -- --run src/features/conversation/__tests__/ConversationPanel.test.tsx`（≤1h）
- [x] 2.2 `WorkspacePage` 在 `sessionId` 变化时清空选中消息（不清草稿/需求选择/tab）；补组件测试；验证：`npm --prefix frontend run test:unit -- --run src/features/workspace/__tests__/WorkspacePage.test.tsx`（≤1h）

## 3. 历史提示与回到最新

- [x] 3.1 `AnalysisPanel` 增加 `isPinned`、`hasNewer`、`onReturnLatest` props，渲染“正在查看历史解析”与“有新解析，回到最新”；补组件测试；验证：`npm --prefix frontend run test:unit -- --run src/features/analysis/__tests__/AnalysisPanel.test.tsx`（≤2h）
- [x] 3.2 `WorkspacePage` 计算 `isPinned`/`hasNewer` 并接线“回到最新”到 `setSelectedMessage(null)`；补组件测试；验证：`npm --prefix frontend run test:unit -- --run src/features/workspace/__tests__/WorkspacePage.test.tsx`（≤1h）

## 4. E2E 与门禁

- [x] 4.1 新增 Playwright `frontend/tests/e2e/test_intent_panel_follow_latest.spec.ts`：发送 A/B → 点 A → 断言右侧 A → 发 C → 断言右侧切换到 C（发送清 pin）→ 再点 A → 点“回到最新” → 断言右侧 C；再切会话验证不显示 A；“有新解析”提示由 AnalysisPanel/WorkspacePage 组件测试覆盖，不放进本 E2E；验证：`npm --prefix frontend run test:e2e -- test_intent_panel_follow_latest.spec.ts`（≤2h）
- [x] 4.2 运行前端门禁：`npm --prefix frontend run typecheck`、`npm --prefix frontend run lint`、`npm --prefix frontend run build`（≤1h）
- [x] 4.3 运行 `openspec validate "fix-intent-panel-follow-latest" --strict`，确认退出码 0（≤0.5h）

## Workflow follow-up

- 等你批准后再进入实现；实现完成后按项目评审要求归档 change。
- 归档前复核 `openspec validate --strict` 与前端门禁。
