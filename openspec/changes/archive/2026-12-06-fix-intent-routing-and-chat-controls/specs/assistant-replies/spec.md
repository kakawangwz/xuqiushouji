# Spec Delta

## MODIFIED Requirements

### Requirement: One main question per reply

系统 SHALL 保证每条助手回复围绕本轮问题计划选中的主问题（或差异问题）展开。回复可以包含同一主问题的多个问句、备选问法或子问句（例如“您希望按 A 处理？还是 B？”），系统 MUST NOT 限制问号字符数量。用于确认理解的句子 MUST 为陈述句。系统 MUST NOT 在回复中追加 related 小问题或任何计划外的新问题。

#### Scenario: Reply keeps one main question

- **GIVEN** 问题计划为本轮选中一个主问题 Q
- **WHEN** LLM 生成回复并通过服务端校验
- **THEN** 回复围绕 Q 或其自然改写展开
- **AND** 回复不得追加计划外的新问题

#### Scenario: Multiple question marks within the main question are allowed

- **GIVEN** 本轮主问题 Q 可以用备选方式表达
- **WHEN** LLM 回复“您希望按 A 处理？还是 B？”
- **THEN** 服务端接受该回复
- **AND** `used_question_id` 仍等于 Q

#### Scenario: Selected question with multiple interrogatives is compressed

- **GIVEN** 本轮主问题文本本身包含多个问句（例如同时询问问题与范围）
- **WHEN** LLM 生成回复并通过服务端校验
- **THEN** 回复可以保留同一主问题的多个问句/备选，也可以压缩为一个问句
- **AND** `used_question_id` 仍等于该主问题 id

#### Scenario: Confirmation statement has no question mark

- **GIVEN** LLM 需要在提问前确认本轮理解到的内容
- **WHEN** 服务端校验回复
- **THEN** 确认句为陈述句，不包含问号
- **AND** 问句只用于主问题或其备选表达

#### Scenario: Related small questions are not produced

- **GIVEN** 问题计划存在同维度的候选小问题
- **WHEN** 系统生成回复
- **THEN** 回复只围绕主问题，不附带任何“补充”小问题

#### Scenario: Invalid question shape falls back

- **GIVEN** LLM 回复的 `used_question_id` 与选中主问题不一致，或没有主问题时非空
- **WHEN** 服务端校验回复
- **THEN** 系统拒绝该回复并改用确定性模板回复
- **AND** 消息处理仍正常完成

### Requirement: Deterministic safety replies remain unchanged

系统 SHALL 继续使用现有确定性策略生成跑题、越界和隐私安全回复。这些回复 MUST NOT 改由 LLM 生成，也不得因本变更改变其触发条件或文案含义。当会话处于 LISTENING 或 PAUSED 时，本要求 MUST NOT 产生任何 assistant 消息；静默抑制优先于安全话术。

#### Scenario: Off-topic reply stays deterministic

- **GIVEN** 本轮意图包含 OFF_TOPIC 且会话不在 LISTENING/PAUSED
- **WHEN** 系统生成助手回复
- **THEN** 返回现有跑题固定回复，不调用 LLM 生成该文本

#### Scenario: Scope and privacy replies stay deterministic

- **GIVEN** 本轮意图包含 OUT_OF_SCOPE 或 SENSITIVE_PRIVACY 且会话不在 LISTENING/PAUSED
- **WHEN** 系统生成助手回复
- **THEN** 返回现有越界或隐私固定回复，不调用 LLM 生成该文本

#### Scenario: Listening suppresses safety replies

- **GIVEN** 会话处于 LISTENING 且本轮意图包含 OFF_TOPIC、OUT_OF_SCOPE、SENSITIVE_PRIVACY 或 ASK_QUESTION
- **WHEN** 系统完成本轮解析
- **THEN** 系统不创建 assistant 消息
- **AND** 分析结果、风险标记与审计仍被记录

### Requirement: Missing-field follow-up replies

当问题计划为本轮提供非空 `missing_fields` 时，助手回复 SHALL 只追问排序第一的缺失字段，不得重复完整主问题或一次追问多个字段。`used_question_id` MUST 等于当前主问题 id；确认句 MUST 为陈述句。回复可以包含同一缺失字段的多个问句/备选，不限制问号数量。LLM 失败回退时，确定性模板 SHALL 同样针对第一个缺失字段提问。

#### Scenario: LLM asks the first missing field

- **GIVEN** 本轮主问题为 Q-GOAL，`missing_fields` 为 `[effective_period, success_criteria]`
- **WHEN** LLM 生成回复并通过校验
- **THEN** 回复只询问 `effective_period`
- **AND** `used_question_id` 为 `Q-GOAL`

#### Scenario: Fallback asks the first missing field

- **GIVEN** 本轮存在缺失字段且 LLM 两次尝试均失败
- **WHEN** 系统回退到确定性模板
- **THEN** 模板回复询问第一个缺失字段
- **AND** 模板回复不重复完整主问题

#### Scenario: No missing fields uses the planned question

- **GIVEN** 本轮没有 `missing_fields`
- **WHEN** 系统生成回复
- **THEN** 回复按现有规则询问本轮主问题
- **AND** 现有的安全、grounding、DLP 与回退约束保持不变

#### Scenario: Multi-question follow-up is rejected

- **GIVEN** LLM 的 follow-up 回复未追问排序第一的缺失字段
- **WHEN** 服务端校验回复
- **THEN** 系统拒绝该回复并回退确定性模板
- **AND** 消息处理仍正常完成

## ADDED Requirements

### Requirement: No assistant reply in LISTENING or PAUSED

系统 SHALL 在会话处于 LISTENING 或 PAUSED，或本轮意图包含 `LISTEN` 时，不创建任何 assistant 消息。该抑制 MUST 在安全话术、产品帮助与模板回退之前生效；系统仍 MUST 解析、抽取并记录用户主动发送的内容。`REPORT`、`RESUME` 等显式退出静默的控制动作不受此限：先退出 LISTENING，再按正常回复规则处理。

#### Scenario: Listening suppresses all replies

- **GIVEN** 会话处于 LISTENING
- **WHEN** 用户发送一条业务消息或任意安全/帮助消息
- **THEN** 系统完成解析与记录
- **AND** 不创建 assistant 消息

#### Scenario: Listen intent suppresses the current turn

- **GIVEN** 会话处于 COLLECTING
- **WHEN** 用户发送“先别问了，我想想”并同时补充业务信息
- **THEN** 会话进入 LISTENING
- **AND** 本轮补充的业务信息仍被记录
- **AND** 本轮不创建 assistant 消息

#### Scenario: Paused suppresses all replies

- **GIVEN** 会话处于 PAUSED
- **WHEN** 系统处理任何消息
- **THEN** 不创建 assistant 消息
- **AND** 只有 HTTP 控制 API 可以恢复或关闭会话
