# Spec Delta

## MODIFIED Requirements

### Requirement: Redirect and explain replies do not mutate the ledger

`REDIRECT_LLM` 与 `ASK_QUESTION_LLM` 的回复 MUST NOT 创建、确认、修改或撤回需求。回复 MAY 将本轮计划主问题标记为 `ASKED`，当且仅当 LLM 实际提出了该问题（`used_question_id` 等于该主问题 id）；只使用主题锚点、未提问或 `used_question_id` 为空时 MUST NOT 改变问题计划状态。

#### Scenario: Redirect does not mark a question asked

- **GIVEN** 本轮为 OFF_TOPIC，问题计划选中主问题 Q
- **WHEN** redirect 回复只使用最近主题/锚点提问或没有实际提问
- **THEN** Q 的状态保持不变
- **AND** 不创建需求

#### Scenario: Redirect that asks the planned question marks ASKED

- **GIVEN** 本轮为 OFF_TOPIC，问题计划选中主问题 Q
- **WHEN** redirect 回复通过校验且 `used_question_id` 等于 Q
- **THEN** Q 被标记为 `ASKED`
- **AND** 不创建需求

#### Scenario: Explain does not mark a question asked

- **GIVEN** 本轮为 ASK_QUESTION，问题计划选中主问题 Q
- **WHEN** explain 回复只使用最近主题/锚点提问或没有实际提问
- **THEN** Q 的状态保持不变
- **AND** 不创建需求

#### Scenario: Explain that asks the planned question marks ASKED

- **GIVEN** 本轮为 ASK_QUESTION，问题计划选中主问题 Q
- **WHEN** explain 回复通过校验且 `used_question_id` 等于 Q
- **THEN** Q 被标记为 `ASKED`
- **AND** 不创建需求
