# Design

## Context

当前报告由 Requirement/Conflict/FollowUp 快照生成。V2.1 需从 Fact 快照生成多类材料，并允许 PRD 草稿编辑和审核。历史报告保持原样。

## Goals / Non-Goals

**Goals:** 共享一致的 source_version，材料分别版本化，支持编辑差异及材料级重试。

**Non-Goals:** 不自动发送材料给客户，不生成页面原型，不把草稿标为客户认可。

## Decisions

- Deliverable 以 interview_id/type/revision 为稳定标识，记录内容、source_version、template_version、status 和审计元数据。
- 一次 complete 请求冻结同一事实快照，四种材料独立编译，部分成功可见。
- PRD 人工编辑创建新 revision，差异以可审计 JSON/patch 保存，不能覆盖生成快照。
- 初期以 PostgreSQL 保存 Markdown/结构化内容。泳道图保存 Mermaid 源和节点证据引用，便于下载及审阅。
- 分层需求有稳定 ID，并明确客户原始事实与产品推导之间的关联。

## Risks / Trade-offs

- [长 PRD 内容增加数据库负载] → 限制文档大小并使用版本索引，后续按实测考虑对象存储。
- [人工编辑打断来源追踪] → 每条结构化需求保存 fact/evidence references，纯编辑段落标为编辑来源。
- [四类材料同源但生成失败不同步] → 固定 source_version，逐类型状态和独立重试。

## Migration Plan

新增 Deliverable 表和 API，保留旧 ReportSnapshot。先部署预览/生成，后开放编辑权限。回滚时只关闭新写入口，历史材料继续可读。
