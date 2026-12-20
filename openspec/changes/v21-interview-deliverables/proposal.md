# Proposal

## Why

现有 ReportSnapshot 面向单一需求报告，不能满足 V2.1 对 PRD、一页纸纪要、现状泳道图和分层需求清单的分别生成与追溯要求。产品经理还需要能编辑 PRD 草稿并保留修改来源。

## What Changes

- 新增四类 Deliverable 的独立生成状态、版本、来源快照、预览和下载。
- 需求清单支持稳定 ID 和业务/用户/功能三级追溯。
- PRD 编辑保留编辑者、版本差异、审核状态和来源事实，不覆盖原始生成快照。
- 任一材料失败可单独重试，成功材料不被覆盖。

## Capabilities

### New Capabilities

- `interview-deliverables`: 四类访谈材料、版本、编辑审阅和证据追溯。

### Modified Capabilities

None.

## Impact

依赖 `v21-fact-ledger`。影响交付物/PRD 领域模型、模板、Markdown 渲染、API、权限、审计和存储迁移。初期内容保存在 PostgreSQL，不依赖对象存储。
