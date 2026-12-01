# Tasks

> 以下为待批准后的实施清单；本轮只创建 OpenSpec 工件，不执行实现。每项 ≤2 小时，验证命令写在任务内。

## 1. 后端摘要

- [x] 1.1 新增 `quote_excerpt` 纯函数：空白折叠、120 字符截断、省略号、保留脱敏占位符；补单测；验证：`uv run pytest tests/unit/test_quote_excerpt.py -q`（≤1h）
- [x] 1.2 在 `RequirementSummaryDto` 增加 `source_quote`/`source_message_id`，在 `RequirementService.summaries` 复用证据列表并按“当前版本优先、最近 USER_MESSAGE 回退”选择；补单测；验证：`uv run pytest tests/unit/test_requirement_summary_quote.py -q`（≤2h）
- [x] 1.3 更新 `presenters.requirement_summary` 与 `_detail` 传递 quote；确保详情/列表字段一致；补测试；验证：`uv run pytest tests/unit/test_requirement_summary_quote.py -q`（≤1h）
- [x] 1.4 新增契约测试：列表/详情返回 quote 与 source_message_id；无证据为 null；跨租户/无权限 403/404；验证：`uv run pytest tests/contract/test_requirement_quote.py -q`（≤2h）

## 2. 前端需求卡

- [x] 2.1 `types.ts` 增加字段；`RequirementList` 在标题下渲染 quote 摘要，长文本省略，无 quote 不渲染；补组件测试；验证：`npm --prefix frontend run test:unit -- --run src/features/requirements/__tests__/RequirementList.test.tsx`（≤2h）
- [x] 2.2 增加“查看原话”按钮（`stopPropagation`），调用新 `onLocateSource(sourceMessageId)`；`WorkspacePage` 接线到 `setSelectedMessage`/对话 tab/解析 tab；补测试；验证：`npm --prefix frontend run test:unit -- --run src/features/workspace/__tests__/WorkspacePage.test.tsx`（≤1.5h）

## 3. E2E 与文档

- [x] 3.1 新增 Playwright `frontend/tests/e2e/test_requirement_source_quote.spec.ts`：发送带证据的消息 → 需求卡显示原话摘要 → 点击“查看原话” → 对话选中来源消息、右侧显示解析；验证：`npm --prefix frontend run test:e2e -- test_requirement_source_quote.spec.ts`（≤2h）
- [x] 3.2 在 `docs/api.md` 记录需求列表新增 `source_quote`/`source_message_id` 与只读、脱敏语义；验证：`grep -q "source_quote" docs/api.md`（≤0.5h）

## 4. 最终检查

- [x] 4.1 运行后端门禁：`uv run ruff check .`、`uv run pyright`、`uv run pytest -q`（≤1.5h）
- [x] 4.2 运行前端门禁：`npm --prefix frontend run typecheck`、`npm --prefix frontend run lint`、`npm --prefix frontend run build`（≤1h）
- [x] 4.3 运行 `openspec validate "capture-requirement-source-quotes" --strict`，确认退出码 0（≤0.5h）

## Workflow follow-up

- 等你批准后再进入实现；实现完成后按项目评审要求归档 change。
- 归档前复核契约测试、前后端门禁与 `openspec validate --strict`。
