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

系统 SHALL 对 `SENSITIVE_PRIVACY` 继续使用现有确定性策略，MUST NOT 改由 LLM 生成。`OFF_TOPIC`、`OUT_OF_SCOPE` 与 `ASK_QUESTION` 的回复由 `reply-routing` capability 处理，并 MUST 在 LLM 失败、校验失败或 DLP 阻断时回退到本要求中的确定性话术。当会话处于 LISTENING 或 PAUSED 时，本要求 MUST NOT 产生任何 assistant 消息；静默抑制优先于安全话术。

#### Scenario: Off-topic reply stays deterministic

- **GIVEN** 本轮意图包含 OFF_TOPIC，redirect LLM 失败、校验不通过或 DLP 阻断
- **WHEN** 系统生成助手回复
- **THEN** 返回现有跑题固定回复，不重试 LLM
- **AND** 回复仍包含拉回问题（可含备选问法）

#### Scenario: Scope and privacy replies stay deterministic

- **GIVEN** 本轮意图包含 OUT_OF_SCOPE 或 SENSITIVE_PRIVACY
- **WHEN** redirect LLM 失败、校验不通过，或意图为 SENSITIVE_PRIVACY
- **THEN** OUT_OF_SCOPE 返回现有越界固定回复并保留拉回问题
- **AND** SENSITIVE_PRIVACY 返回现有隐私固定回复，不调用回复 LLM

#### Scenario: Listening suppresses safety replies

- **GIVEN** 会话处于 LISTENING 且本轮意图包含 OFF_TOPIC、OUT_OF_SCOPE、SENSITIVE_PRIVACY 或 ASK_QUESTION
- **WHEN** 系统完成本轮解析
- **THEN** 系统不创建 assistant 消息
- **AND** 分析结果、风险标记与审计仍被记录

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

系统 SHALL 只允许 LLM 回复引用本轮分析、需求台账和问题计划中真实存在的值、需求编号和问题编号。引用值 MUST 来自允许集合；引用未知值时系统 MUST 拒绝该回复并回退模板。系统 MUST NOT 要求引用值在用户可见回复文本中逐字出现；对已知值的自然改写 SHALL 允许。

#### Scenario: Unknown value causes fallback

- **GIVEN** LLM 回复引用了分析结果或台账中不存在的数值、需求编号或问题编号
- **WHEN** 服务端校验回复引用
- **THEN** 系统拒绝该回复并改用模板回复

#### Scenario: Known values may be referenced

- **GIVEN** LLM 回复只引用本轮分析或台账中真实存在的值、需求编号和问题编号
- **WHEN** 服务端校验回复引用
- **THEN** 回复可以正常持久化并发送

#### Scenario: Known value may be paraphrased

- **GIVEN** LLM 在 `referenced_values` 中引用 allowed_values 中的真实值
- **WHEN** 回复正文使用自然改写而非该值的逐字字符串
- **THEN** 系统接受该回复
- **AND** 不因正文未逐字包含引用值而回退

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

### Requirement: Discrepancy question replaces the planned question

当本轮存在差异更新时，系统 SHALL 不选择问题计划主问题，而是围绕差异问题提问：“之前 X，现在 Y，按最新 Y 更新吗？”。回复可以包含同一差异问题的多个问句/备选；`used_question_id` MUST 为空；问题计划节点 MUST NOT 被标记为 `ASKED`。该差异问题不得与计划主问题同时出现。

#### Scenario: Discrepancy question is the only question

- **GIVEN** 本轮检测到同一需求同字段的新旧值不同
- **WHEN** 系统生成回复
- **THEN** 回复围绕是否按最新值更新
- **AND** 所有问句都属于同一差异问题
- **AND** 不提出问题计划主问题

#### Scenario: Planned question is not marked asked

- **GIVEN** 本轮存在差异且问题计划选中主问题 Q
- **WHEN** 回复持久化
- **THEN** `used_question_id` 为空
- **AND** Q 保持本轮开始前的状态

#### Scenario: Confirm or reject moves the next turn

- **GIVEN** 上一轮提出了差异问题
- **WHEN** 用户下一轮回复“按最新”或“不，按之前的”
- **THEN** 系统分别执行确认或回退
- **AND** 本轮回复可以恢复正常的问题计划主问题

### Requirement: Grounded state claims

系统 SHALL 只允许助手回复在本轮真实执行了对应动作时使用“已确认”“已撤回”“已关闭”等状态词。动作结果 MUST 通过 `performed_actions` 传入回复上下文；未执行对应动作时，助手 MUST NOT 声称该状态。

#### Scenario: Confirmed state is allowed after execution

- **GIVEN** 本轮系统真实执行了需求确认
- **WHEN** 系统生成回复
- **THEN** `performed_actions` 包含确认动作
- **AND** 回复可以使用“已确认”描述本次结果

#### Scenario: Unperformed state claim is rejected

- **GIVEN** 本轮没有执行任何确认或撤回动作
- **WHEN** LLM 回复声称“已确认”或“已撤回”
- **THEN** 服务端拒绝该回复并回退模板
- **AND** 模板不使用未执行的状态词

#### Scenario: Withdrawn state requires performed withdrawal

- **GIVEN** 本轮真实执行了需求撤回
- **WHEN** 系统生成回复
- **THEN** `performed_actions` 包含撤回动作
- **AND** 回复可以使用“已撤回”描述本次结果

### Requirement: Bounded reply context

系统 SHALL 只向回复模型提供本轮相关、可引用的上下文：本轮字段（含精确值）、第一个缺失字段、计划或差异问题、最多 5 条相关台账、用户消息。系统 MUST NOT 发送全量台账、无关需求标题、重复的 allowed-values 块或 related 小问题。

#### Scenario: Only relevant ledger items are sent

- **GIVEN** 会话有 40 条已确认需求和 30 条待处理需求
- **WHEN** 系统生成回复上下文
- **THEN** 只包含与本轮维度/目标需求相关的至多 5 条台账
- **AND** 不包含无关需求标题

#### Scenario: Duplicate values are omitted

- **GIVEN** 本轮抽取了 `minimum_staff=3`
- **WHEN** 系统生成回复上下文
- **THEN** 该值只出现一次，并带有可用于逐字引用的精确字符串
- **AND** 不存在单独的重复 allowed-values 列表

#### Scenario: Related questions are not sent

- **GIVEN** 问题计划存在同维度候选小问题
- **WHEN** 系统生成回复上下文
- **THEN** 上下文不包含 related 小问题文本
- **AND** 模型只能看到本轮主问题或差异问题

### Requirement: Structured missing-field declaration

当本轮问题为 `PLANNED` 且存在非空 `missing_fields` 时，助手回复提案 SHALL 结构化声明本轮追问的缺失字段 code，且该 code MUST 等于排序第一的缺失字段。系统 MUST 以该结构化声明判断追问目标，不得要求用户可见文本逐字包含“目标摘要”等内部字段标签。声明缺失或指向错误字段时，系统 MUST 回退确定性模板。

#### Scenario: Natural paraphrase with correct declaration passes

- **GIVEN** 本轮主问题为 Q-GOAL，第一缺失字段为 `effective_period`
- **WHEN** LLM 用自然语言追问该字段，并声明追问字段为 `effective_period`
- **THEN** 回复通过校验并持久化
- **AND** 不要求回复文本出现“有效期”或“目标摘要”等固定标签

#### Scenario: Missing declaration falls back

- **GIVEN** 本轮存在非空 `missing_fields`
- **WHEN** LLM 回复没有声明追问字段
- **THEN** 系统拒绝该回复并回退确定性模板
- **AND** 消息处理仍正常完成

#### Scenario: Wrong field declaration falls back

- **GIVEN** 第一缺失字段为 `effective_period`
- **WHEN** LLM 声明追问的是另一个字段
- **THEN** 系统拒绝该回复并回退确定性模板

### Requirement: Natural deterministic fallback wording

确定性 fallback 回复 MUST NOT 暴露内部维度计数（如“已记录 N 个维度信息”）或原始字段 code；SHALL 使用面向用户的自然中文。计划问题 fallback MUST NOT 使用“我先确认一个问题”等机械元话语前缀，SHALL 直接使用问题文本或自然过渡。fallback 仍 MUST 保持单问题/单缺失字段聚焦，并遵守 DLP 与状态断言限制。

#### Scenario: Missing-field fallback hides internal labels

- **GIVEN** LLM 失败且本轮存在缺失字段
- **WHEN** 系统生成确定性 fallback
- **THEN** 回复不包含“维度信息”或原始 `field_code`
- **AND** 回复只追问一个缺失字段或一个计划问题

#### Scenario: Planned-question fallback has no meta prefix

- **GIVEN** LLM 失败且本轮有问题计划主问题
- **WHEN** 系统生成确定性 fallback
- **THEN** 回复直接使用问题文本或自然过渡
- **AND** 回复不包含“我先确认一个问题”

#### Scenario: Fallback remains safe and deterministic

- **GIVEN** LLM 失败且本轮为安全或产品帮助场景
- **WHEN** 系统生成 fallback
- **THEN** 回复仍使用对应确定性话术
- **AND** 不声称未执行的状态变更
