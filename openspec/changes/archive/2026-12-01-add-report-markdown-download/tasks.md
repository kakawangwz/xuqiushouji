# Tasks

> 以下为待批准后的实施清单；本轮只创建 OpenSpec 工件，不执行实现。每项 ≤2 小时，验证命令写在任务内。

## 1. 文件名与下载工具

- [x] 1.1 新增 `frontend/src/features/reports/reportFilename.ts`，实现标题/类型/版本/时间戳文件名、非法字符过滤、长度上限与空标题回退；验证：`npm --prefix frontend run test:unit -- --run src/features/reports/__tests__/reportFilename.test.ts`（≤1h）
- [x] 1.2 新增 `frontend/src/features/reports/download.ts`，用 Blob + object URL + anchor 触发 UTF-8 `.md` 下载并在 finally 释放 URL；验证：`npm --prefix frontend run test:unit -- --run src/features/reports/__tests__/download.test.ts`（≤1h）

## 2. 报告预览下载动作

- [x] 2.1 在 `ReportPanel` 预览 Modal footer 增加“下载 Markdown”按钮；点击时直接调用 `api.getReportMarkdown(reportId)`（不复用缓存查询），成功后用 1.2 的工具下载；验证：`npm --prefix frontend run test:unit -- --run src/features/reports/__tests__/ReportPanel.test.tsx`（≤2h）
- [x] 2.2 下载期间禁用按钮并显示 loading，避免双击重复请求/重复审计；失败显示错误且不触发下载；补组件测试；验证：`npm --prefix frontend run test:unit -- --run src/features/reports/__tests__/ReportPanel.test.tsx`（≤1h）
- [x] 2.3 为下载按钮补 `aria-label`（含报告类型/版本）并验证键盘可操作；验证：`npm --prefix frontend run test:unit -- --run src/features/reports/__tests__/ReportPanel.test.tsx`（≤0.5h）

## 3. E2E 与文档

- [x] 3.1 新增 Playwright `frontend/tests/e2e/test_us6_report_download.spec.ts`：生成 STAGE 报告 → 预览 → 下载 → 断言 `download` 事件、文件名以 `.md` 结尾、内容含报告标识；验证：`npm --prefix frontend run test:e2e -- test_us6_report_download.spec.ts`（≤2h）
- [x] 3.2 在 `docs/api.md` 补充“UI 下载使用现有 markdown 端点并计入 `report.exported` 审计”；验证：`grep -q "下载 Markdown" docs/api.md`（≤0.5h）
- [x] 3.3 运行前端门禁：`npm --prefix frontend run typecheck`、`npm --prefix frontend run lint`、`npm --prefix frontend run build`（≤1h）

## 4. 最终检查

- [x] 4.1 运行 `openspec validate --strict`（实际使用 `openspec validate "add-report-markdown-download" --strict` 或 `--changes --strict`），确认退出码 0（≤0.5h）

## Workflow follow-up

- 等你批准后再进入实现；实现完成后按项目评审要求归档 change。
- 归档前复核 `openspec validate --strict` 与前端门禁。
