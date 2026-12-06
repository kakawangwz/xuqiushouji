# question-planning Specification

## Purpose

定义问题计划的字段覆盖与推进规则：区分“问句要求回答的字段”和“理想完整字段”，在部分覆盖时只追问缺失字段，并以有限追问次数避免对话死循环。

## Requirements

### Requirement: Required and expected fields are distinct

每个模板问题 SHALL 同时定义 `required_fields` 和 `expected_fields`。`required_fields` MUST 非空且为 `expected_fields` 的子集，并定义原始问句最低限度要回答的字段。问题节点 MUST 保存两者；缺失字段按 required 优先排序，节点在 expected 全部覆盖或达到追问上限前 MUST 保持 `ASKED`。

#### Scenario: Template required fields are valid

- **GIVEN** 一个包含问题的模板版本
- **WHEN** 模板被加载或校验
- **THEN** 每个问题的 `required_fields` 非空且为 `expected_fields` 的子集
- **AND** 不满足该条件时模板被拒绝

#### Scenario: Required coverage permits follow-up

- **GIVEN** 用户回答覆盖了某个问题的全部 `required_fields`，但仍有 `expected_fields` 未覆盖
- **WHEN** 系统更新该节点的覆盖状态
- **THEN** 节点保持 `ASKED`，不会被立即视为完成
- **AND** 未覆盖字段记录为 `missing_fields`，供后续定向追问

#### Scenario: Expected coverage completes the question

- **GIVEN** 用户回答覆盖了某个问题的全部 `expected_fields`
- **WHEN** 系统更新该节点的覆盖状态
- **THEN** 节点状态变为 `ENOUGH_INFO`
- **AND** `missing_fields` 清空且 `partial` 为 `false`

#### Scenario: Missing required coverage keeps the question active

- **GIVEN** 用户回答未覆盖某个问题的全部 `required_fields`
- **WHEN** 系统更新该节点的覆盖状态
- **THEN** 节点保持当前提问状态
- **AND** 缺失的 required 字段排在 `missing_fields` 前面

### Requirement: Missing fields drive targeted follow-up

当节点为 `ASKED` 且仍有缺失字段时，系统 SHALL 返回按“required 优先、expected 其次”排序的 `missing_fields`。本轮回复 SHALL 只追问排序第一的缺失字段，不得重复完整主问题；同一轮 MUST NOT 追问多个缺失字段。

#### Scenario: Partial answer gets a focused follow-up

- **GIVEN** Q-GOAL 的 required 字段已覆盖，但 `effective_period` 与 `success_criteria` 未覆盖
- **WHEN** 系统选择下一问
- **THEN** 选择结果包含 `missing_fields=[effective_period, success_criteria]` 且标记为 follow-up
- **AND** 助手回复只追问 `effective_period`

#### Scenario: Missing required field is asked first

- **GIVEN** 节点的 required 字段只覆盖了一部分
- **WHEN** 系统选择下一问
- **THEN** `missing_fields` 的第一个元素是仍未覆盖的 required 字段
- **AND** 助手回复只追问该字段

#### Scenario: Complete coverage moves on

- **GIVEN** 节点全部 `expected_fields` 都已覆盖
- **WHEN** 系统选择下一问
- **THEN** 该节点不再产生缺失字段
- **AND** 问题计划选择下一个可回答问题

### Requirement: Follow-up cap and partial advancement

系统 SHALL 对同一问题节点最多连续追问 2 次。第二次追问后仍有缺失字段时，系统 MUST 将该节点置为 `ENOUGH_INFO`，记录 `partial=true` 与剩余 `missing_fields`，并允许问题计划前进，避免无限重复同一问题。

#### Scenario: Second follow-up reaches the cap

- **GIVEN** 一个节点已经过首次提问和 1 次缺失字段追问，仍有字段未覆盖
- **WHEN** 系统生成第 2 次缺失字段追问
- **THEN** 该追问正常持久化
- **AND** 节点随后变为 `ENOUGH_INFO`，`partial=true`，剩余缺失字段被保留

#### Scenario: Later answer clears partial state

- **GIVEN** 一个节点处于 `partial=true` 且仍有缺失字段
- **WHEN** 用户后续回答覆盖了全部 `expected_fields`
- **THEN** `missing_fields` 清空
- **AND** `partial` 变为 `false`

#### Scenario: Cap prevents repeated full questions

- **GIVEN** 一个节点已达到 2 次追问上限
- **WHEN** 问题计划继续选择下一问
- **THEN** 系统不再自动追问该节点
- **AND** 选择其他可回答问题或结束提问

### Requirement: Partial coverage is visible

问题计划 API SHALL 为每个节点返回缺失字段的 code 与中文标签，以及 `partial` 标记。问题计划界面 SHALL 展示“待补充”字段和“部分收集”状态，不得静默丢弃缺失字段。

#### Scenario: API exposes missing fields and partial

- **GIVEN** 节点存在未覆盖字段或处于部分收集
- **WHEN** 客户端读取问题计划
- **THEN** 响应包含每个缺失字段的 code 与中文标签
- **AND** 响应包含 `partial` 标记

#### Scenario: UI shows pending fields

- **GIVEN** 问题计划节点存在 `missing_fields`
- **WHEN** 用户查看问题计划面板
- **THEN** 面板展示“待补充”字段
- **AND** 部分收集节点有明确的状态标识

### Requirement: New sessions use the latest published template

创建新会话时，系统 SHALL 优先选择同一 `template_code` 下最新 `PUBLISHED` 版本的模板；不得硬编码固定版本。已有会话 MUST 继续使用创建时的 `template_version`。

#### Scenario: Latest published template is selected

- **GIVEN** 同一 `template_code` 存在 `1.0.0` 和 `1.0.1` 两个 `PUBLISHED` 版本
- **WHEN** 用户创建新会话
- **THEN** 会话使用 `1.0.1`
- **AND** 问题节点按 `1.0.1` 的 required/expected 字段物化

#### Scenario: Existing sessions keep their template version

- **GIVEN** 一个会话创建于模板 `1.0.0`
- **WHEN** 模板 `1.0.1` 发布后继续该会话
- **THEN** 会话仍使用 `1.0.0` 的节点与字段定义
- **AND** 不会自动迁移到 `1.0.1`

### Requirement: Chat skip and defer control question nodes

系统 SHALL 将聊天意图 `SKIP` 与 `DEFER` 应用到问题计划：`SKIP` 将当前选中问题或目标维度节点置为 `SKIPPED`；`DEFER` 将其置为 `DEFERRED`。两种动作 MUST 写入问题计划修订、原因与审计，且不得立即重复追问同一节点。

#### Scenario: Skip marks the current question skipped

- **GIVEN** 问题计划为本轮选中主问题 Q
- **WHEN** 用户说“这个问题跳过”
- **THEN** Q 的状态变为 `SKIPPED`
- **AND** 后续选择不再自动提出 Q

#### Scenario: Defer marks the target dimension deferred

- **GIVEN** 用户说“报表先放后面”
- **WHEN** 系统解析到 `DEFER` 并确定 `REPORTS_METRICS` 维度
- **THEN** 该维度的可提问节点变为 `DEFERRED`
- **AND** 系统继续其他维度

#### Scenario: Defer without a resolvable dimension asks for clarification

- **GIVEN** 用户说“这个以后再说”但无法确定目标维度
- **WHEN** 系统生成路由
- **THEN** 系统不擅自延后任意节点
- **AND** 回复澄清要延后哪一部分

### Requirement: Reorder is not a chat intent

系统 MUST NOT 从聊天消息中识别或执行问题重排。`REORDER` 仅保留在问题计划 API 中，由显式客户端操作触发；分析输出 schema MUST NOT 包含 `REORDER` 意图。

#### Scenario: Chat cannot reorder questions

- **GIVEN** 用户说“先问报表再问人员”
- **WHEN** 系统识别意图
- **THEN** 系统不会生成 `REORDER` 或直接改变问题顺序
- **AND** 可按 `DEFER`/`SKIP` 处理可识别的控制意图，或回复澄清

#### Scenario: Question plan API still supports reorder

- **GIVEN** 有权限的客户端调用问题计划 API
- **WHEN** 提交 `REORDER` 动作
- **THEN** 问题顺序按请求更新
- **AND** 写入问题计划修订、原因与审计
