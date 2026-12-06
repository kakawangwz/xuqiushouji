# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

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
