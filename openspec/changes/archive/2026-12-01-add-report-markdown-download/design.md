# Design

## Context

见 `proposal.md` 的 Why。当前约束：

- 报告预览 Modal 只有“复制 Markdown”和“关闭”，没有下载。`frontend/src/features/reports/ReportPanel.tsx:114-150`
- 服务端 `GET /reports/{report_id}/markdown` 返回 `content_md`，并在每次读取时写 `report.exported` 审计。`apps/api/routers/reports.py:66-77`、`src/roster_agent/application/services/report_service.py:535-557`
- 报告基于固定快照，`content_hash` 不可变；前端不应重新渲染。`templates/reports/report.md.j2`、`src/roster_agent/infrastructure/report/renderer.py`
- 前端使用 Bearer token 请求 API；下载不能用未带认证的 `window.location`。

## Goals / Non-Goals

**Goals:**

- 在报告预览中提供 Markdown 文件下载。
- 下载内容严格来自服务端固定快照，并触发 `report.exported` 审计。
- 文件名安全、可读、包含类型/版本/时间。
- 失败有明确提示且不产出文件。

**Non-Goals:**

- 不做 DOCX/PDF。
- 不新增后端端点、不改报告模板/快照/`content_hash`。
- 不改权限模型；沿用现有报告读取授权。
- 不新增运行时依赖。

## Decisions

### D1. 前端 Blob 下载，复用现有 markdown 端点

- 在 `ReportPanel` 的预览 Modal footer 增加“下载 Markdown”按钮。
- 点击时直接调用 `api.getReportMarkdown(reportId)`，用返回的 `content_md` 构造 `Blob([content_md], {type: "text/markdown;charset=utf-8"})`，创建临时 `<a download>` 并触发点击，最后 `URL.revokeObjectURL`。
- 为什么不用 `window.location`：Bearer token 存在前端认证头中，直接跳转不会带上 Authorization；也不能把 token 放 URL。
- 为什么不在前端用 report detail 重新渲染：会复制服务端 Jinja 逻辑，可能破坏 `content_hash` 与快照一致性。
- 备选：新增后端 `Content-Disposition: attachment` 端点（更明确的下载语义，但需 API/契约/测试；本 change 不做）。

### D2. 每次下载强制重新请求，确保导出审计

- 预览 Modal 可能已经通过 TanStack Query 缓存了 Markdown；如果下载直接复用缓存，服务端不会产生新的 `report.exported`。
- 下载按钮的 click handler 直接调用 `api.getReportMarkdown(reportId)`（或 `queryClient.fetchQuery` 且 `staleTime: 0`），确保每次点击都有服务端 GET。
- 结果可选地写回 query cache 供预览复用；即使不写回也不影响内容正确性。
- 下载期间禁用按钮，避免双击产生重复审计与重复文件。
- 备选：接受“每次预览/复制/下载共用一次 GET 审计”（实现更简单，但不符合“每次下载可审计”的期望；不采用）。

### D3. 文件名规则

- 纯函数 `buildReportFilename({sessionTitle, reportType, reportVersion, generatedAt, reportId})`。
- 标题先做 Unicode 规范化与空白折叠，再把 `[\\/:*?"<>|\u0000-\u001F]` 替换为 `_`，去掉首尾空格与点；长度限制（例如 80 字符），空值回退 `report-{reportId}`。
- 报告类型使用现有中文标签（阶段报告/最终报告/变更报告），缺失时回退原始枚举。
- 时间戳使用本地时间 `YYYYMMDD-HHmm`；最终文件名 `{title}_{type}_V{version}_{timestamp}.md`。
- 为什么前端生成：文件名是展示层关注点，后端 `ReportMarkdownResponse` 不需要新增字段。

### D4. 错误与可访问性

- 获取失败、Blob 构造失败或下载触发失败：`message.error` 展示错误，不创建文件。
- 按钮使用 Ant Design `Button`，带 `loading` 与明确的 `aria-label`（包含报告类型/版本）。
- 下载完成后关闭 Modal 或保留，由现有交互决定；本 change 不改变 Modal 生命周期。
- 复制按钮保持现状。

### D5. 测试策略

- 纯函数测试：非法字符、空标题、长标题、时间戳格式、中文标题。
- 组件测试：mock `api.getReportMarkdown` 与 `URL.createObjectURL`，断言下载被触发、文件内容/类型正确、错误时不触发。
- E2E：生成 STAGE 报告 → 预览 → 点击下载 → 断言 Playwright `download` 事件、文件名后缀 `.md`、文件内容包含报告标题/版本；可选断言重复下载触发新的 GET（通过网络监听）。
- 无后端测试变更；现有 `report.exported` 审计由后端契约覆盖。

## Risks / Trade-offs

- [审计粒度] 预览和下载各产生一次 `report.exported` → 通过 D2 明确“下载即一次导出审计”；若产品要求单独 `report.downloaded` 事件，另起 change 增加后端端点/审计类型。
- [大报告内存] Blob 会把全文放入内存 → 报告规模受快照限制，通常较小；下载后 revoke；不做流式。
- [文件名兼容] 不同 OS/浏览器对中文与长度处理不同 → sanitize、长度上限、UTF-8、回退 ID。
- [权限失败] 用户可能仍看到已缓存的预览但下载请求被拒绝 → 展示错误且不生成文件；不泄露内容。
- [浏览器限制] 自动下载可能被拦截 → 下载由用户点击手势触发，使用 anchor click，不弹新窗口。
- [双击] 重复点击可能重复下载/审计 → 下载期间禁用按钮。

## Migration Plan

- 纯前端变更，无数据库/API 迁移。
- 发布：合并前端代码与测试；无需后端部署。
- 回滚：回退前端提交即可；报告数据与审计不受影响。

## Open Questions

- 无阻塞性开放问题。若后续需要 DOCX/PDF 或独立“下载”审计事件，另起 change。
