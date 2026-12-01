# assistant-replies Specification

## Purpose

定义助手最终回复的生成行为：在保持单主问题、安全话术与确定性兜底的前提下，用 LLM 生成更自然的回复，并让每次生成可重试、可回退、可审计。

## Requirements

### Requirement: LLM-generated substantive replies

系统 SHALL 对需要生成文本的 substantive 助手回复调用已配置的 LLM，而不是只使用确定性模板。回复必须基于本轮分析结果、会话上下文和计划中的下一问，先确认理解，再给出本轮唯一主问题或下一步建议。

#### Scenario: Substantive turn uses LLM reply

- **GIVEN** 用户发送一条 ADD/ANSWER/MODIFY 等 substantive 消息且会话不在 LISTENING/PAUSED
- **WHEN** Worker 完成本轮解析并需要生成助手回复
- **THEN** 系统调用 LLM 生成助手最终文本，并将其作为 assistant message 持久化
- **AND** 回复内容与本轮分析结果、台账上下文和计划中的下一问一致

#### Scenario: No next question remains

- **GIVEN** 本轮解析完成且问题计划没有可用的下一问
- **WHEN** 系统生成助手回复
- **THEN** 回复总结已记录的需求进度，并提示可生成阶段报告或继续补充
- **AND** 回复不得声称需求已确认或制度已核验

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

### Requirement: No automatic follow-up in LISTENING or PAUSED

系统 SHALL 在会话处于 LISTENING 或 PAUSED 时不生成自动追问。LISTENING 仍可解析并记录用户主动发送的内容；PAUSED 只接受恢复/结束等控制命令。

#### Scenario: LISTENING suppresses assistant question

- **GIVEN** 会话状态为 LISTENING
- **WHEN** 用户发送一条业务消息
- **THEN** 系统完成解析和记录，但不生成自动追问
- **AND** 不创建 assistant 追问消息

#### Scenario: PAUSED suppresses assistant question

- **GIVEN** 会话状态为 PAUSED
- **WHEN** 用户发送消息
- **THEN** 系统按现有暂停策略处理，不生成自动追问

### Requirement: Deterministic safety replies remain unchanged

系统 SHALL 继续使用现有确定性策略生成跑题、越界和隐私安全回复。这些回复 MUST NOT 改由 LLM 生成，也不得因本变更改变其触发条件或文案含义。

#### Scenario: Off-topic reply stays deterministic

- **GIVEN** 本轮意图包含 OFF_TOPIC
- **WHEN** 系统生成助手回复
- **THEN** 返回现有跑题固定回复，不调用 LLM 生成该文本

#### Scenario: Scope and privacy replies stay deterministic

- **GIVEN** 本轮意图包含 OUT_OF_SCOPE 或 SENSITIVE_PRIVACY
- **WHEN** 系统生成助手回复
- **THEN** 返回现有越界或隐私固定回复，不调用 LLM 生成该文本

### Requirement: Retry and template fallback

系统 SHALL 为每次 LLM 回复生成设置 10 秒超时；超时或瞬时失败时 SHALL 重试一次。两次尝试均失败时，系统 MUST 回退到现有确定性模板，并且 MUST NOT 阻塞或失败消息处理。

#### Scenario: Retry once after timeout

- **GIVEN** 第一次 LLM 回复调用于 10 秒内未成功
- **WHEN** 系统进入重试
- **THEN** 系统发起第二次 LLM 回复调用
- **AND** 第二次成功时使用其回复文本

#### Scenario: Fallback after both attempts fail

- **GIVEN** 两次 LLM 回复调用均超时或失败
- **WHEN** 系统继续处理本轮消息
- **THEN** 系统使用现有 `ResponseComposer` 模板生成回复并持久化
- **AND** 消息状态仍为 COMPLETED，会话不被阻塞

#### Scenario: Fallback has no reply

- **GIVEN** 两次 LLM 调用失败且现有模板在该会话状态下不产生回复
- **WHEN** 系统完成本轮处理
- **THEN** 不创建 assistant 消息
- **AND** 消息处理正常完成

### Requirement: DLP scan of final reply text

系统 SHALL 在持久化和发送最终助手回复前，使用当前 DLP 规则集扫描最终文本。命中禁止采集类别时，系统 MUST 丢弃 LLM 文本并回退到安全模板；命中可脱敏类别时，系统 MUST 只保存脱敏后的文本并标注内容状态。

#### Scenario: Prohibited content falls back

- **GIVEN** LLM 生成的回复包含禁止采集的患者敏感信息
- **WHEN** 系统在持久化前执行 DLP
- **THEN** 系统丢弃该 LLM 文本并使用确定性安全模板
- **AND** 禁止内容不进入消息表、事件或普通日志

#### Scenario: Redactable content is redacted

- **GIVEN** LLM 回复包含可脱敏类别的信息
- **WHEN** 系统执行 DLP
- **THEN** 系统只保存脱敏后的回复文本
- **AND** 消息内容状态标记为已脱敏

#### Scenario: Safe reply is persisted as safe

- **GIVEN** LLM 回复未命中任何 DLP 类别
- **WHEN** 系统执行 DLP
- **THEN** 回复按安全内容持久化

### Requirement: Grounded references only

系统 SHALL 只允许 LLM 回复引用本轮分析、需求台账和问题计划中真实存在的值、需求编号和问题编号。回复引用未知值时，系统 MUST 拒绝该回复并回退模板，避免编造数值或需求。

#### Scenario: Unknown value causes fallback

- **GIVEN** LLM 回复引用了分析结果或台账中不存在的数值、需求编号或问题编号
- **WHEN** 服务端校验回复引用
- **THEN** 系统拒绝该回复并改用模板回复

#### Scenario: Known values may be referenced

- **GIVEN** LLM 回复只引用本轮分析或台账中真实存在的值、需求编号和问题编号
- **WHEN** 服务端校验回复引用
- **THEN** 回复可以正常持久化并发送

### Requirement: Auditable reply LLM calls

系统 SHALL 记录每次回复 LLM 调用的 provider、model、prompt 版本、prompt hash、schema 版本、tokens、latency、状态与回退结果。记录 MUST NOT 包含消息正文、prompt 全文、令牌或密钥。

#### Scenario: Successful call is recorded

- **GIVEN** 一次回复 LLM 调用成功
- **WHEN** 系统写入操作记录
- **THEN** 记录包含 provider、model、prompt 版本/hash、tokens、latency 与 SUCCESS 状态
- **AND** 记录不包含消息正文或 prompt 全文

#### Scenario: Failed call and fallback are recorded

- **GIVEN** 两次回复 LLM 调用均失败并触发模板回退
- **WHEN** 系统写入操作记录
- **THEN** 记录包含失败状态、尝试次数与 fallback 结果
- **AND** 记录不包含消息正文或 prompt 全文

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

### Requirement: Missing-field follow-up replies

当问题计划为本轮提供非空 `missing_fields` 时，助手回复 SHALL 只追问排序第一的缺失字段，不得重复完整主问题或一次追问多个字段。`used_question_id` MUST 等于当前主问题 id；回复 MUST 只包含一个问号，确认句 MUST 为陈述句。LLM 失败回退时，确定性模板 SHALL 同样针对第一个缺失字段提问。

#### Scenario: LLM asks the first missing field

- **GIVEN** 本轮主问题为 Q-GOAL，`missing_fields` 为 `[effective_period, success_criteria]`
- **WHEN** LLM 生成回复并通过校验
- **THEN** 回复只询问 `effective_period`
- **AND** `used_question_id` 为 `Q-GOAL`
- **AND** 回复只包含一个问号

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

- **GIVEN** LLM 的 follow-up 回复包含多个问号或追问多个缺失字段
- **WHEN** 服务端校验回复
- **THEN** 系统拒绝该回复并回退确定性模板
- **AND** 消息处理仍正常完成
