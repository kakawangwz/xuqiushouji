# report-export Specification

## Purpose

定义报告导出行为：用户可以把已生成的固定快照 Markdown 报告下载为文件，并获得可追溯的导出审计。

## Requirements

### Requirement: Download a generated report as Markdown

系统 SHALL 允许有报告查看权限的用户从报告预览下载已生成的 Markdown 报告。下载内容 MUST 等于服务端固定快照的 `content_md`，不得由前端重新渲染或改写。

#### Scenario: Download matches server snapshot

- **GIVEN** 一份已生成的报告，服务端 Markdown 内容为 `content_md`
- **WHEN** 用户点击“下载 Markdown”
- **THEN** 浏览器下载一个 `.md` 文件
- **AND** 文件内容与 `content_md` 完全一致，包含中文时按 UTF-8 可读

#### Scenario: Download failure does not create a file

- **GIVEN** 服务端 Markdown 获取失败或返回错误
- **WHEN** 用户点击“下载 Markdown”
- **THEN** 系统展示错误提示
- **AND** 不生成或保存任何下载文件

### Requirement: Safe and descriptive download filename

系统 SHALL 为下载文件生成包含会话标题、报告类型、版本和时间戳的文件名。文件名 MUST 过滤路径分隔符、控制字符和常见非法字符；标题为空或过滤后为空时 MUST 回退到报告 ID。

#### Scenario: Filename is sanitized

- **GIVEN** 会话标题包含 `/`、`\`、`:` 或其他非法字符
- **WHEN** 用户下载报告
- **THEN** 下载文件名移除或替换这些字符
- **AND** 文件名以 `.md` 结尾且包含报告类型与版本

#### Scenario: Empty title falls back to report id

- **GIVEN** 会话标题为空或过滤后为空
- **WHEN** 用户下载报告
- **THEN** 文件名使用报告 ID 作为标题部分
- **AND** 文件名仍包含报告类型、版本和时间戳

### Requirement: Download uses server export path and audit

系统 SHALL 通过现有服务端 Markdown 端点获取下载内容，并在每次下载时产生 `report.exported` 审计记录。即使用户已经预览过同一报告，下载 MUST 重新向服务端请求 Markdown，不得只使用前端缓存。

#### Scenario: Cached preview still triggers export audit

- **GIVEN** 用户已经预览过某份报告的 Markdown
- **WHEN** 用户随后点击“下载 Markdown”
- **THEN** 前端向服务端重新请求该报告的 Markdown
- **AND** 服务端记录一次 `report.exported` 审计

#### Scenario: Download respects report read authorization

- **GIVEN** 用户没有该报告的查看权限或权限已被撤销
- **WHEN** 用户尝试下载报告
- **THEN** 服务端拒绝请求
- **AND** 前端展示错误且不泄露报告内容
