# Proposal

## Why

现有系统以需求收集、逐项确认、问题计划和异步报告为中心，与 V2.1 定义的售前访谈体验、事实语义和最终交付物不一致。以 V2.1 作为开发与上线基线，才能形成可追溯的访谈记录、阶段意见以及可供产品经理审核的完整材料。

## What Changes

- **BREAKING** 将产品主流程调整为六阶段、可动态切题的售前访谈。明确陈述记录为客户事实并自然复述，不要求逐维度按钮确认。
- 新增维度与事实生命周期，表达事实类型、适用范围、约束强度、来源、确定性、证据和追加修订历史。
- 新增受审核的产品知识检索与引用记录，区分产品信息、客户事实、建议和模型推断。
- **BREAKING** 将消息处理与 API 形态调整为单 FastAPI 服务的幂等、会话串行处理及 SSE 流式响应，按 V2.1 上线基线移除 MVP 对独立 Worker、Redis 和前端工作台的依赖。
- 新增 PRD、一页纸纪要、现状泳道图和分层需求清单的版本化生成、预览、下载及来源追溯。
- 新增 C1–C7 阶段确认意见记录，确认由项目人员或外部回执登记，未回应不视为认可。
- 保留并复用现有租户授权、RLS、DLP、审计、证据定位、模型结构化校验及报告快照能力，按新 Fact 和 Deliverable 模型适配。

## Capabilities

### New Capabilities

- `interview-flow`: 六阶段动态访谈、维度状态、访谈控制及下一动作裁决。
- `fact-ledger`: 事实语义、证据、来源区分、版本与待跟进事项。
- `product-knowledge`: 审核版产品知识检索、引用及无法确认时的处理。
- `interview-deliverables`: 四类访谈交付物的生成、版本、追溯、预览和下载。
- `solution-confirmations`: C1–C7 方案阶段材料与客户意见留痕。
- `streaming-interviews`: 幂等消息、会话串行处理、SSE 响应与断线恢复。

### Modified Capabilities

None. V2.1 behavior is specified as new capabilities. Existing interview-script, requirement-source-evidence, and report-generation behavior remains available for legacy sessions during the migration window.

## Impact

- 影响 `src/roster_agent/domain`、`application/services`、`infrastructure/db`、`apps/api`、`apps/worker`、`migrations/versions`、`templates`、`tests`、`deploy/compose` 及部署说明。
- 新增/调整会话、维度、事实、事实修订、待跟进、产品知识、交付物及确认意见的数据模型和租户 RLS 迁移。
- 新增 SSE 消息响应及交付物、确认意见 API。属于明确的 REST/SSE 契约变更，需同步契约测试和 API 文档。
- 不新增运行时依赖；沿用 FastAPI、PostgreSQL、SQLAlchemy、Alembic 和现有模型适配器。V2.1 的 PostgreSQL 16/Python 3.12 基线需与仓库锁定依赖和运行环境核对后实施。
- 本次不实现自动排班、生产医院系统读写、自动法规判定、原型生成或无人审核的客户正式 PRD 发布。
