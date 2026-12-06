# Proposal

## Why

宪章目前位于 `.specify/memory/constitution.md`，但 OpenSpec 已成为唯一变更入口，且本次自动确认例外必须修订宪章；`openspec/config.yaml` 又把 `.specify/` 标为只读历史基线，导致“修订宪章”与“只读”冲突。把宪章迁入 OpenSpec 管理，确立唯一事实源与修订流程，后续行为变更才能合规落地。

## What Changes

- 新建 `openspec/constitution.md`，版本 `2.0.0`，收录现行宪章并加入自动确认例外：用户本人直接陈述的 `PAIN_POINT` / `GOAL`，在来源可定位、无歧义、非差异更新时，可由服务端以 `USER_STATEMENT` 方式确认；该确认不代表制度核验。
- 在 `openspec/constitution.md` 中声明其取代 `.specify/memory/constitution.md`；旧文件保持原样，作为历史基线。
- 更新 `README.md` 的宪章链接与 `openspec/config.yaml` 的 context，统一指向新宪章。
- 明确后续宪章修订通过 OpenSpec change（proposal → design → review）进行，不再使用 `/speckit-constitution`。
- 本 change 不改变运行时行为；自动确认的代码、迁移与测试由后续 change `add-auto-confirm-and-discrepancy` 负责。

## Capabilities

### New Capabilities

- 无。本 change 只迁移/修订治理文档，不改产品能力；`.openspec.yaml` 设置 `skip_specs: true`。

### Modified Capabilities

- 无。

## Traceability

- 宪章迁移属于治理流程，不直接映射 `specs/001-requirement-collection-mvp/spec.md` 或 PRD 条款。
- 自动确认例外为**新增**治理规则，对应后续 change `add-auto-confirm-and-discrepancy`；该 change 的 delta spec 将把行为映射到基线 FR/SC 条款。

## Impact

- 文档：新增 `openspec/constitution.md`；修改 `README.md`、`openspec/config.yaml`。
- 流程：宪章修订改走 OpenSpec change；`.specify/` 保持只读历史。
- 不涉及代码、API、数据库、依赖或运行时行为。

## Non-goals

- 不在本 change 实现自动确认、意图重路由、回复路由、Prompt 瘦身或前端删减。
- 不删除 `.specify/` 目录，不迁移或删除 speckit skills；只新增 OpenSpec 宪章并更新引用。
- 不修改现行宪章中与本次自动确认例外无关的原则。
- 不做数据库迁移或 API/SSE 契约变更。
