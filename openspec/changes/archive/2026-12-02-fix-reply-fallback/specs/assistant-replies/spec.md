# Spec Delta

## MODIFIED Requirements

### Requirement: One main question per reply

系统 SHALL 保证每条 LLM 生成的助手回复最多包含一个主要问题，且该问题必须是本轮问题计划选中的主问题或同一问题的自然改写。系统 MUST NOT 在回复中追加计划外的新问题。回复文本 MUST 只包含一个问号字符（`？` 或 `?`）；当本轮存在主问题时，该问号 MUST 用于主问题；用于确认理解的句子 MUST 使用陈述句，不得使用问号。

#### Scenario: Reply keeps one main question

- **GIVEN** 问题计划为本轮选中一个主问题 Q
- **WHEN** LLM 生成回复并通过服务端校验
- **THEN** 回复只包含一个问号字符，且该问句对应 Q 或 Q 的自然改写
- **AND** 回复不得追加第二个计划外问题

#### Scenario: Selected question with multiple interrogatives is compressed

- **GIVEN** 本轮主问题文本本身包含多个问句（例如同时询问问题与范围）
- **WHEN** LLM 生成回复并通过服务端校验
- **THEN** 回复将主问题压缩为一个问句
- **AND** `used_question_id` 仍等于该主问题 id

#### Scenario: Confirmation statement has no question mark

- **GIVEN** LLM 需要在提问前确认本轮理解到的内容
- **WHEN** 服务端校验回复
- **THEN** 确认句为陈述句，不包含问号
- **AND** 只有主问题可以使用问号

#### Scenario: Invalid question shape falls back

- **GIVEN** LLM 回复包含多个问号或引入计划外问题
- **WHEN** 服务端校验回复
- **THEN** 系统拒绝该回复并改用确定性模板回复
- **AND** 消息处理仍正常完成

## ADDED Requirements

### Requirement: Ask-state matches actual reply

系统 SHALL 仅当持久化的助手回复实际提出了本轮选中的主问题时，才将对应问题节点标记为 `ASKED`。安全回复、产品帮助回复、无追问回复或回复为空时 MUST NOT 改变问题计划状态。

#### Scenario: Safety reply does not mark question asked

- **GIVEN** 本轮意图包含 `OFF_TOPIC`，且问题计划选中主问题 Q
- **WHEN** 系统返回确定性安全回复
- **THEN** Q 的状态保持该轮开始前的状态
- **AND** 不因安全回复把 Q 标记为 `ASKED`

#### Scenario: Product-help reply does not mark question asked

- **GIVEN** 本轮意图包含 `PRODUCT_HELP`，且问题计划选中主问题 Q
- **WHEN** 系统返回确定性产品帮助回复
- **THEN** Q 的状态保持该轮开始前的状态

#### Scenario: LLM reply marks the selected question asked

- **GIVEN** LLM 回复通过校验且 `used_question_id` 等于本轮主问题 Q
- **WHEN** 系统持久化该回复
- **THEN** Q 被标记为 `ASKED`

#### Scenario: Template fallback marks the selected question asked

- **GIVEN** LLM 回复失败并回退到包含主问题 Q 的模板回复
- **WHEN** 系统持久化该回复
- **THEN** Q 被标记为 `ASKED`

### Requirement: Deterministic product-help reply

当本轮意图包含 `PRODUCT_HELP` 时，系统 SHALL 返回确定性的产品能力介绍，说明本系统用于医院排班需求收集与分析，不执行真实排班、审批发布或写入医院生产系统，并引导用户继续描述排班需求。系统 MUST NOT 将 `PRODUCT_HELP` 当作需求内容写入需求台账，MUST NOT 在该轮自动提出问题计划中的主问题。

#### Scenario: Product help gets capability introduction

- **GIVEN** 用户发送“你是做什么的”或询问系统功能
- **WHEN** 本轮意图包含 `PRODUCT_HELP`
- **THEN** 系统返回产品能力介绍
- **AND** 不创建需求事项
- **AND** 不提出 Q-GOAL 或其他问题计划中的问题

#### Scenario: Product help does not change session state

- **GIVEN** 会话处于 `COLLECTING` 状态
- **WHEN** 用户发送产品帮助问题
- **THEN** 会话状态保持不变
- **AND** 下一条业务消息仍可继续正常的意图分析与问题计划
