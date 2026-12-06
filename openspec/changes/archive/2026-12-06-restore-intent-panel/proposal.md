# Proposal

## Why

当前重构删除了右侧“本轮意图理解”面板及其读取链路：`AnalysisPanel`、`analysis_dto.py`、`analysis_query_service.py`、`GET /messages/{id}/analysis` 和对应测试都在工作区被删除。用户现在只能看到需求清单和对话，无法查看每条用户输入被理解成什么意图、抽出了哪些字段、有哪些歧义或风险，需求形成过程不可追溯。

解析数据仍在 `message_analyses` 和 `extracted_fields` 中，不需要重新抽取或迁移；需要恢复一个**只读**的解析展示能力。

## What Changes

- 恢复只读解析读取模型：`GET /messages/{message_id}/analysis`，返回最新一次解析（current）与历史尝试，包含主/附加意图、涉及维度、抽取字段、歧义、风险标记、模型/prompt 版本与分析状态。
- 恢复右侧“本轮理解”面板：展示当前解析；默认跟随最新用户消息；点击历史用户消息可固定查看；提供“回到最新”；切换会话时清空固定状态。
- 面板显示字段标签、展示值、置信度、字段状态、来源区间；解析仍在排队或失败时展示明确空/错状态。
- 补契约/单元/前端测试，覆盖读取权限、无解析、历史固定、回到最新和会话切换。

## Non-goals

- 不恢复字段纠正、`标记正确/忽略/需要复核`、纠错表单或分析反馈服务；本 change 只读展示。
- 不修改分析 prompt、抽取 schema、路由意图或回复生成。
- 不修改问题模板、需求台账、报告快照或数据库 schema。
- 不新增跨会话或全局解析查询；只允许读取同租户、同会话消息。

## Capabilities

### New Capabilities

- `intent-analysis-panel`: 定义右侧本轮意图理解面板的读取、跟随最新、历史固定与回到最新行为。

### Modified Capabilities

- 无

## Impact

- 后端：新增只读 DTO / `IntentInspectionService` / `GET /messages/{id}/analysis`；注册 router 与 container。
- 前端：`getAnalysis` API、解析类型、`IntentPanel` 组件、`WorkspacePage` 右栏“理解”Tab、最新/固定/回到最新选择逻辑。
- 测试：contract（读取权限/404/无解析）、unit（read model）、frontend unit（面板状态）。
- 无数据库迁移；只读接口，不改现有 REST 契约的其他端点。
