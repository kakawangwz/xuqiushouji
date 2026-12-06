# question-planning Specification

## Purpose

定义问题计划的字段覆盖与推进规则：区分“问句要求回答的字段”和“理想完整字段”，在部分覆盖时只追问缺失字段，并以有限追问次数避免对话死循环。

## Requirements

### Requirement: Required and expected fields are distinct

每个模板问题 SHALL 声明 `completion_mode`（`FIELDS` 或 `ANSWER`，缺省 `FIELDS`），并定义 `required_fields` 与 `expected_fields`。对于 `FIELDS`，`required_fields` MUST 非空且为 `expected_fields` 的子集，节点在 expected 全部覆盖或达到追问上限前 MUST 保持 `ASKED`；对于 `ANSWER`，required/expected 仅作为记录提示，节点在用户实质回答后完成。问题节点 MUST 保存两者与 `completion_mode`；缺失字段仍按 required 优先排序。

#### Scenario: Template required fields are valid

- **GIVEN** 一个包含 `FIELDS` 问题的模板版本
- **WHEN** 模板被加载或校验
- **THEN** 每个 `FIELDS` 问题的 `required_fields` 非空且为 `expected_fields` 的子集
- **AND** 不满足该条件时模板被拒绝

#### Scenario: Required coverage permits follow-up

- **GIVEN** 一个 `FIELDS` 问题的全部 `required_fields` 已覆盖，但仍有 `expected_fields` 未覆盖
- **WHEN** 系统更新该节点的覆盖状态
- **THEN** 节点保持 `ASKED`，不会被立即视为完成
- **AND** 未覆盖字段记录为 `missing_fields`，供后续定向追问

#### Scenario: Expected coverage completes the question

- **GIVEN** 一个 `FIELDS` 问题的全部 `expected_fields` 已覆盖
- **WHEN** 系统更新该节点的覆盖状态
- **THEN** 节点状态变为 `ENOUGH_INFO`
- **AND** `missing_fields` 清空且 `partial` 为 `false`

#### Scenario: Missing required coverage keeps the question active

- **GIVEN** 一个 `FIELDS` 问题的 `required_fields` 未全部覆盖
- **WHEN** 系统更新该节点的覆盖状态
- **THEN** 节点保持当前提问状态
- **AND** 缺失的 required 字段排在 `missing_fields` 前面

#### Scenario: ANSWER hints do not gate completion

- **GIVEN** 一个 `ANSWER` 问题的 `expected_fields` 未被覆盖
- **WHEN** 用户对该问题给出实质回答
- **THEN** 节点仍可变为 `ENOUGH_INFO`
- **AND** 未覆盖字段作为部分信息保留

### Requirement: Missing fields drive targeted follow-up

当 `FIELDS` 节点为 `ASKED` 且仍有缺失字段时，系统 SHALL 返回按“required 优先、expected 其次”排序的 `missing_fields`。本轮回复 SHALL 只追问排序第一的缺失字段，不得重复完整主问题；同一轮 MUST NOT 追问多个缺失字段。`ANSWER` 节点 MUST NOT 按缺失字段追问；它应重新提出主问题或由用户继续回答。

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

#### Scenario: ANSWER question re-asks the main question

- **GIVEN** 一个 `ANSWER` 节点为 `ASKED`，用户本轮没有给出实质回答
- **WHEN** 系统选择下一问
- **THEN** 选择结果仍指向该节点，但不产生字段级 `missing_fields`
- **AND** 助手回复重新提出主问题而不是某个字段

### Requirement: Follow-up cap and partial advancement

系统 SHALL 对同一问题节点最多连续追问 2 次。第二次追问后仍有缺失字段时，系统 MUST 将该节点置为 `ENOUGH_INFO`，记录 `partial=true` 与剩余 `missing_fields`，并允许问题计划前进，避免无限重复同一问题。该上限同时适用于 `FIELDS` 与 `ANSWER` 节点；`ANSWER` 节点的重复提问是主问题重提，不是字段追问。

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

#### Scenario: ANSWER node reaches the cap

- **GIVEN** 一个 `ANSWER` 节点已连续两次被重新提问，用户仍未给出实质回答
- **WHEN** 系统再次选择下一问
- **THEN** 该节点变为 `ENOUGH_INFO`，`partial=true`
- **AND** 问题计划前进到下一题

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

### Requirement: Answer-driven completion for ANSWER questions

当 `ANSWER` 节点处于 `ASKED` 且用户本轮意图包含 `ADD_REQUIREMENT` 或 `MODIFY_REQUIREMENT`，且不包含 `SKIP`、`DEFER`、`LISTEN`、`OFF_TOPIC`、`OUT_OF_SCOPE`、`SENSITIVE_PRIVACY`、`ASK_QUESTION`、`REPORT`、`CLOSE_SESSION` 时，系统 SHALL 在选下一问前将该节点置为 `ENOUGH_INFO`，并把未覆盖字段记录为部分信息。

#### Scenario: Substantive answer advances

- **WHEN** 用户回答当前 `ANSWER` 问题
- **THEN** 该节点变为 `ENOUGH_INFO`
- **AND** 下一轮回复提出脚本中的下一题

#### Scenario: Clarifying question does not advance

- **WHEN** 用户对当前 `ANSWER` 问题反问“这个字段是什么意思”
- **THEN** 当前节点保持 `ASKED`
- **AND** 系统先回答澄清，再重新提出主问题

#### Scenario: Off-topic or control message does not advance

- **WHEN** 用户发送跑题、跳过、延后、隐私或关闭会话的消息
- **THEN** 当前 `ANSWER` 节点不因本轮消息完成
- **AND** 由对应控制意图处理节点状态

#### Scenario: Answer without catalog fields still advances

- **WHEN** 用户对 `ANSWER` 问题的回答没有产生任何 Field Catalog 字段
- **THEN** 该节点仍变为 `ENOUGH_INFO`
- **AND** 回答文本保留在消息记录中

### Requirement: Field coverage does not auto-complete ANSWER nodes

字段覆盖更新 SHALL 只更新 `ANSWER` 节点的 covered/missing/partial 元数据，MUST NOT 仅因 `expected_fields` 已覆盖而把 `ANSWER` 节点置为 `ENOUGH_INFO`。该规则防止靠后的脚本问题因前文偶然覆盖字段而被跳过。

#### Scenario: Earlier answer covers later ANSWER hints

- **GIVEN** 脚本中靠后的 `ANSWER` 问题带有 `expected_fields`
- **WHEN** 用户在前一个问题中已经提供了这些字段
- **THEN** 靠后的 `ANSWER` 节点仍保持可提问状态
- **AND** 它按脚本顺序被提出，而不是被自动跳过

### Requirement: Script-order advancement

问题计划 SHALL 在可提问节点中优先选择 `priority` 最高者；脚本 MUST 为问题分配按文件顺序严格递减的优先级。`SKIPPED` 或 `DEFERRED` 的问题 MUST NOT 阻断其他问题的选择；脚本 MUST NOT 仅为排序建立长依赖链。

#### Scenario: Next script question follows the current one

- **GIVEN** 当前问题已完成，脚本中下一题具有次高优先级
- **WHEN** 系统选择下一问
- **THEN** 选中脚本中的下一题
- **AND** 不会因覆盖度差异跳到更靠后的题

#### Scenario: Skipped question does not block the rest

- **GIVEN** 脚本中的下一题被用户跳过
- **WHEN** 系统选择下一问
- **THEN** 选中再下一题
- **AND** 后续问题不因被跳过题的依赖而阻塞

#### Scenario: Already-answered FIELDS question is skipped

- **GIVEN** 脚本中靠后的 `FIELDS` 问题的 `expected_fields` 已被前文回答完全覆盖
- **WHEN** 问题计划推进到该题
- **THEN** 该题直接为 `ENOUGH_INFO`
- **AND** 系统选择后面第一个仍需提问的节点
