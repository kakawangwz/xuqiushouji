# reply-routing Specification

## Purpose

定义助手回复的模式选择与跑题/越界/产品提问的拉回行为：在保持安全、单问题与确定性兜底的前提下，用有界 LLM 回复把用户带回当前排班任务。

## Requirements

### Requirement: Reply mode is selected deterministically

系统 SHALL 按会话状态与意图选择回复模式：本轮意图包含 `LISTEN` → `NONE`；会话处于 LISTENING/PAUSED 且本轮不含 `RESUME` / `REPORT` → `NONE`；`SENSITIVE_PRIVACY` → `SAFETY_FIXED`；`ASK_QUESTION` → `ASK_QUESTION_LLM`；`OFF_TOPIC` / `OUT_OF_SCOPE` → `REDIRECT_LLM`；其余 → `SUBSTANTIVE_LLM`。`REPORT` / `RESUME` 在 LISTENING 下 MUST 先退出静默再选择模式。模式选择 MUST 在生成任何 fallback 文本之前完成。

#### Scenario: Listening selects no reply

- **GIVEN** 会话处于 LISTENING 且本轮不含 RESUME/REPORT，或本轮意图包含 LISTEN
- **WHEN** 系统选择回复模式
- **THEN** 模式为 `NONE`
- **AND** 不计算或发送任何 fallback 文本

#### Scenario: Report from listening selects a reply mode

- **GIVEN** 会话处于 LISTENING，本轮意图包含 REPORT
- **WHEN** 系统选择回复模式
- **THEN** 系统先退出静默
- **AND** 模式不为 `NONE`，按正常报告回复处理

#### Scenario: Privacy selects deterministic safety

- **GIVEN** 本轮意图包含 SENSITIVE_PRIVACY
- **WHEN** 系统选择回复模式
- **THEN** 模式为 `SAFETY_FIXED`
- **AND** 不调用回复 LLM

#### Scenario: Off-topic selects redirect

- **GIVEN** 本轮只有 OFF_TOPIC 或 OUT_OF_SCOPE
- **WHEN** 系统选择回复模式
- **THEN** 模式为 `REDIRECT_LLM`
- **AND** 不进入 substantive 回复

### Requirement: Off-topic redirect pulls back to the current task

系统 SHALL 对 `OFF_TOPIC` 生成简短、自然的中文回复：不展开跑题内容，使用当前计划主问题或最近收集维度作为锚点，提出拉回当前排班任务的问题（可含同一问题的多个问句/备选）。回复 MUST 围绕一个拉回主题，不引入无关问题，并遵守 DLP 与禁止状态断言。

#### Scenario: Casual chat is redirected

- **GIVEN** 用户说“今天天气不错”
- **WHEN** 系统生成 OFF_TOPIC 回复
- **THEN** 回复简短回应且不延长闲聊
- **AND** 回复用拉回问题（可含备选问法）回到当前排班问题

#### Scenario: No planned question uses a topic anchor

- **GIVEN** 本轮没有计划主问题
- **WHEN** 系统生成 OFF_TOPIC 回复
- **THEN** 回复使用最近收集维度或会话目标作为锚点
- **AND** 邀请用户继续描述排班需求，不提出多个问题

### Requirement: Out-of-scope redirect states the boundary and pulls back

系统 SHALL 对 `OUT_OF_SCOPE` 先说明本期边界：不执行真实排班、审批发布或写入医院生产系统，不承诺记录为后续需求。随后 MUST 用拉回问题（可含同一问题的多个问句/备选）回到当前排班话题。纯 `OUT_OF_SCOPE` 轮次 MUST NOT 创建需求或字段；若同轮还包含 `ADD_REQUIREMENT` / `MODIFY_REQUIREMENT`，按多意图规则记录业务字段。

#### Scenario: Publishing request is bounded and redirected

- **GIVEN** 用户说“帮我直接发布下个月班表”
- **WHEN** 系统生成 OUT_OF_SCOPE 回复
- **THEN** 回复说明本期不执行发布
- **AND** 不承诺记录该诉求
- **AND** 用拉回问题（可含备选问法）回到排班需求收集

#### Scenario: Out-of-scope does not write the ledger

- **GIVEN** 本轮意图只有 OUT_OF_SCOPE
- **WHEN** 本轮处理完成
- **THEN** 不创建需求、字段或后续事项

### Requirement: Ask-question explains and returns to the current task

系统 SHALL 对 `ASK_QUESTION` 生成简短解释：概念问题解释概念；产品问题使用固定产品边界事实（需求收集与分析，不执行真实排班、审批发布或写生产系统）。解释后 MUST 用拉回问题（可含同一问题的多个问句/备选）回到当前排班任务。纯 `ASK_QUESTION` 轮次 MUST NOT 创建需求或字段；若同轮还包含 `ADD_REQUIREMENT` / `MODIFY_REQUIREMENT`，按多意图规则记录业务字段。

#### Scenario: Concept question is explained

- **GIVEN** 用户问“最低人数和目标人数有什么区别”
- **WHEN** 系统生成 ASK_QUESTION 回复
- **THEN** 回复简短解释两者区别
- **AND** 用拉回问题（可含备选问法）回到当前收集任务

#### Scenario: Product capability question uses fixed facts

- **GIVEN** 用户问“你能直接排班吗”
- **WHEN** 系统生成 ASK_QUESTION 回复
- **THEN** 回复说明本系统只做需求收集与分析
- **AND** 不承诺真实排班、审批发布或生产写入

### Requirement: Redirect and explain replies have deterministic fallback

系统 SHALL 为 `REDIRECT_LLM` 与 `ASK_QUESTION_LLM` 设置超时与失败回退：LLM 失败、校验失败或 DLP 阻断时，MUST 使用对应确定性话术，并以计划主问题作为拉回锚点（可含同一问题的多个问句/备选，若存在）。回退 MUST NOT 阻塞消息完成。

#### Scenario: Redirect failure falls back

- **GIVEN** REDIRECT_LLM 调用失败或校验不通过
- **WHEN** 系统生成回复
- **THEN** 使用确定性跑题/越界话术
- **AND** 话术仍包含拉回问题（可含备选问法）

#### Scenario: Explain failure falls back

- **GIVEN** ASK_QUESTION_LLM 调用失败或校验不通过
- **WHEN** 系统生成回复
- **THEN** 使用确定性产品帮助话术
- **AND** 消息处理仍完成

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

### Requirement: Redirect and explain replies do not cite business values

`REDIRECT_LLM` 与 `ASK_QUESTION_LLM` 回复 MUST NOT 引用业务字段值或需求编号；其 `referenced_values` 应保持为空。系统 MUST NOT 仅因这类回复的 `referenced_values` 为空、或未包含某个业务值而拒绝该回复。DLP、禁止状态断言、问题归属与安全边界检查 MUST 继续生效。

#### Scenario: Greeting redirect passes without business values

- **GIVEN** 用户发送“你好”，本轮模式为 `REDIRECT_LLM`
- **WHEN** LLM 生成简短回应并用计划主问题或最近主题拉回排班
- **THEN** 回复不引用任何业务字段值
- **AND** 系统不因缺少 grounding 值而拒绝该回复

#### Scenario: Unnecessary referenced values do not fail the redirect

- **GIVEN** redirect/explain 回复意外包含 `referenced_values`
- **WHEN** 系统校验该回复
- **THEN** 不因该字段的 grounding 精确匹配失败而拒绝回复
- **AND** 仍检查 DLP、禁止状态断言与问题归属

#### Scenario: Safety boundaries still apply

- **GIVEN** redirect/explain 回复包含敏感内容或声称未执行的状态变更
- **WHEN** 系统校验该回复
- **THEN** 系统拒绝回复并回退确定性模板
- **AND** 不因放松 grounding 而放行敏感或虚假状态文本
