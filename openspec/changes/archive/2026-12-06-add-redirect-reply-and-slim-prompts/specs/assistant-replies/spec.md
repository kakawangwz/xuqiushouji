# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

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
