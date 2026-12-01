# Proposal

## Why

报告当前只能预览和复制 Markdown，用户无法把交付物保存为文件。后端 `GET /reports/{report_id}/markdown` 已返回固定快照的 Markdown 并写 `report.exported` 审计，缺的是前端下载动作；基线 FR-032 只要求预览/复制，Markdown 文件下载属于新增交付能力，不改变报告内容。

## What Changes

- 在报告预览 Modal 和报告卡片增加“下载 Markdown”动作。
- 点击下载时从现有 `GET /reports/{report_id}/markdown` 强制重新获取固定快照内容，确保产生 `report.exported` 审计；再用 UTF-8 Blob 触发浏览器下载。
- 文件名格式：`{会话标题}_{报告类型}_V{版本}_{YYYYMMDD-HHmm}.md`；过滤路径分隔符、控制字符和非法字符，空标题回退到报告 ID。
- 下载失败显示错误且不生成文件；按钮支持键盘与无障碍标签。
- 新增文件名、Blob 下载、强制刷新审计、错误处理的单元/E2E 测试。
- 不新增后端端点、不改报告渲染、不改报告快照与 `content_hash`。

## Capabilities

### New Capabilities

- `report-export`: 报告导出行为，包括 Markdown 文件下载、文件名规则、快照内容一致性与 `report.exported` 审计语义。

### Modified Capabilities

无。

## Non-goals

- 不支持 DOCX/PDF；这些仍不在本期范围。
- 不改报告内容、模板、快照生成或 `content_hash`。
- 不新增后端导出端点或 API 契约。
- 不改报告查看/导出权限模型。
- 不让前端重新渲染 Markdown（必须使用服务端快照内容）。
- 不新增运行时依赖。

## Impact

- 前端：`frontend/src/features/reports/ReportPanel.tsx`、报告文件名/下载工具、报告相关类型与测试。
- API：复用现有 `getReportMarkdown`，不改客户端请求契约。
- 后端/数据库/LLM：无变化。
- 文档：补充“下载使用现有 markdown 端点并计入导出审计”的说明（如需要）。
