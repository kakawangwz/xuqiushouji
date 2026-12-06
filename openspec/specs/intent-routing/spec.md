# intent-routing Specification

## Purpose

定义用户消息意图的语义边界、确定性路由动作与聊天控制行为，确保每个意图都有可观察的系统效果，而不是只停留在标签或无人执行的建议命令。

## Requirements

### Requirement: Fourteen route intents

系统 SHALL 使用 14 个路由意图：`ADD_REQUIREMENT`、`MODIFY_REQUIREMENT`、`WITHDRAW_REQUIREMENT`、`CONFIRM_REQUIREMENT`、`DEFER`、`SKIP`、`LISTEN`、`RESUME`、`REPORT`、`CLOSE_SESSION`、`ASK_QUESTION`、`OFF_TOPIC`、`OUT_OF_SCOPE`、`SENSITIVE_PRIVACY`。分析输出 schema MUST 只允许这 14 个值；服务端 MUST 拒绝模型返回的旧值。旧值 `ANSWER`、`ASK_CLARIFICATION`、`PRODUCT_HELP`、`PAUSE_LISTEN`、`REORDER` 仅供历史记录读取与展示。

#### Scenario: Prompt schema exposes only route intents

- **WHEN** 模型生成 `AnalysisProposal`
- **THEN** `primary_intent` 与 `secondary_intents` 只能取 14 个路由意图之一
- **AND** 旧意图值不出现在 schema 枚举中

#### Scenario: Off-topic, out-of-scope and product question are distinguishable

- **GIVEN** 用户说“今天天气不错”
- **WHEN** 系统识别意图
- **THEN** 主意图为 `OFF_TOPIC`
- **AND** 用户说“帮我直接发布下个月班表”时为 `OUT_OF_SCOPE`
- **AND** 用户问“最低人数和目标人数有什么区别”时为 `ASK_QUESTION`

#### Scenario: Legacy intent values remain readable

- **GIVEN** 历史分析记录中的 `primary_intent` 为 `ANSWER`、`PAUSE_LISTEN` 或 `PRODUCT_HELP`
- **WHEN** 系统读取该历史记录
- **THEN** 记录可正常展示，不因枚举收敛而报错
- **AND** 路由层将旧值归一化为对应的新意图

#### Scenario: Deprecated values are rejected in new proposals

- **GIVEN** 模型在结构化输出中返回 `ANSWER`、`PAUSE_LISTEN` 或 `PRODUCT_HELP`
- **WHEN** 服务端校验 `AnalysisProposal`
- **THEN** 该提案被拒绝
- **AND** 不进入抽取或路由

### Requirement: Deterministic routing for substantive intents

系统 SHALL 将 `ADD_REQUIREMENT` 与 `MODIFY_REQUIREMENT` 路由为字段抽取与需求写入。`MODIFY_REQUIREMENT` MUST 解析目标需求；无法唯一解析时 MUST 创建新候选或发起澄清，不得猜测覆盖。每条路由命令 MUST 由 Worker 执行，不得产生无人消费的建议命令。

#### Scenario: Add requirement creates or appends a requirement

- **GIVEN** 用户提供新的排班信息
- **WHEN** 本轮分析完成
- **THEN** 系统创建需求或向同维度同范围需求追加版本
- **AND** 字段证据与来源区间被持久化

#### Scenario: Modify requirement resolves the target

- **GIVEN** 用户说“刚才的夜班人数从 2 个改成 3 个”
- **WHEN** 系统解析到 `MODIFY_REQUIREMENT`
- **THEN** 系统解析唯一目标需求并追加新版本
- **AND** 目标不唯一时不静默覆盖，改为新建候选或澄清

#### Scenario: No dead suggestion commands

- **GIVEN** 本轮意图包含 `REPORT`、`WITHDRAW_REQUIREMENT` 或 `CONFIRM_REQUIREMENT`
- **WHEN** 系统生成路由命令
- **THEN** 命令由 Worker 执行或显式转为待确认动作
- **AND** 不产生无人处理的 `SUGGEST_*` 或 `NO_REQUIREMENT` 命令

### Requirement: No capture for pure non-substantive intents

系统 MUST NOT 为纯 `OFF_TOPIC`、`OUT_OF_SCOPE` 或 `ASK_QUESTION` 消息创建需求或字段。`SENSITIVE_PRIVACY` MUST 始终抑制抽取。`LISTEN`、`DEFER`、`SKIP` 等控制意图 MUST NOT 抑制抽取：只要消息不含上述纯非实体意图且存在可验证字段，系统 SHALL 记录业务字段。

#### Scenario: Pure off-topic message creates no requirement

- **GIVEN** 用户只发送与排班无关的闲聊
- **WHEN** 本轮意图只包含 `OFF_TOPIC`
- **THEN** 系统不创建需求、不写入字段
- **AND** 分析记录仍保留意图与风险信息

#### Scenario: Out-of-scope message is not recorded

- **GIVEN** 用户要求系统直接发布班表
- **WHEN** 本轮意图只包含 `OUT_OF_SCOPE`
- **THEN** 系统不创建需求、不承诺执行
- **AND** 不产生 `CAPTURE_FIELDS`

#### Scenario: Multi-intent message keeps business fields

- **GIVEN** 用户说“报表先放后面，另外夜班至少 3 个护士”
- **WHEN** 本轮意图同时包含 `DEFER`/`OFF_TOPIC` 与 `ADD_REQUIREMENT`
- **THEN** 系统仍记录夜班人数需求
- **AND** 同时执行控制动作

#### Scenario: Listening message still records business fields

- **GIVEN** 用户说“先别问了，我想想。普通病区夜班至少 3 个护士。”
- **WHEN** 本轮意图包含 `LISTEN`，且抽取到 `minimum_staff`
- **THEN** 系统记录该业务字段
- **AND** 会话进入 LISTENING
- **AND** 本轮不创建 assistant 消息

### Requirement: Chat control intents are executed

系统 SHALL 执行 `SKIP`、`DEFER`、`LISTEN`、`RESUME`、`REPORT` 与 `CLOSE_SESSION` 的路由动作：`SKIP`/`DEFER` 更新问题节点；`LISTEN` 进入 LISTENING；`RESUME` 退出 LISTENING；`REPORT` 触发阶段报告；`CLOSE_SESSION` 关闭会话。

#### Scenario: Skip and defer update question nodes

- **GIVEN** 问题计划当前选中问题 Q
- **WHEN** 用户说“这个问题跳过”或“这个以后再说”
- **THEN** Q 分别变为 `SKIPPED` 或 `DEFERRED`
- **AND** 系统不会立即重复追问该问题

#### Scenario: Listen enters silent listening

- **GIVEN** 会话处于 COLLECTING、CLARIFYING、REVIEWING 或 REPORT_READY
- **WHEN** 用户说“先别问了，我想想”
- **THEN** 会话进入 LISTENING
- **AND** 本轮不创建 assistant 消息

#### Scenario: Resume leaves silent listening

- **GIVEN** 会话处于 LISTENING
- **WHEN** 用户说“好了，继续”
- **THEN** 会话退出 LISTENING
- **AND** 系统恢复问题计划并产生回复

#### Scenario: Report triggers a report request

- **GIVEN** 会话不在 CLOSED
- **WHEN** 用户说“总结一下目前的内容”
- **THEN** 若会话此前已处于 LISTENING（非本轮 LISTEN 意图），系统先退出静默
- **AND** 创建阶段报告请求
- **AND** 回复说明报告已开始生成，不声称已经生成完成

#### Scenario: Close session closes the conversation

- **GIVEN** 会话处于可关闭状态
- **WHEN** 用户说“就到这里，结束吧”
- **THEN** 会话状态变为 CLOSED
- **AND** 后续普通消息被拒绝，报告与台账仍可查询
- **AND** 本轮不创建 assistant 消息

### Requirement: Confirmation and withdrawal are two-step

系统 SHALL 将 `WITHDRAW_REQUIREMENT` 与 `CONFIRM_REQUIREMENT` 处理为两步动作：先解析目标并询问，用户下一轮以 `CONFIRM_REQUIREMENT` 的 `confirmation_decision=CONFIRM` 或 `confirmation_decision=REJECT` 回应后才执行或取消。目标不唯一或无法解析时 MUST 发起澄清。

#### Scenario: Withdraw asks before acting

- **GIVEN** 用户说“刚才那条不用了”且能解析到唯一需求
- **WHEN** 系统生成回复
- **THEN** 回复询问是否确认撤回该需求
- **AND** 本轮不改变需求状态

#### Scenario: Confirmation decision executes

- **GIVEN** 上一轮存在待确认的撤回或确认动作
- **WHEN** 用户回复“是/确认”
- **THEN** 系统执行对应动作并写入确认/撤回证据与审计
- **AND** 清空待确认动作

#### Scenario: Rejection cancels the pending action

- **GIVEN** 上一轮存在待确认的撤回或确认动作
- **WHEN** 用户回复“不/先不用”
- **THEN** 系统取消待确认动作
- **AND** 需求状态保持不变

### Requirement: Confirmation decision is explicit

系统 SHALL 在确认/撤回的两步流程中读取显式的 `confirmation_decision`（`CONFIRM` / `REJECT` / `UNCLEAR`），不得从自由文本猜测。分析输出 schema SHALL 包含该可选字段；仅在确认/撤回复用轮次要求模型输出。

#### Scenario: Confirmation decision is recorded

- **GIVEN** 上一轮存在待确认动作
- **WHEN** 用户回复“按最新”或“不，按之前的”
- **THEN** 分析提案包含 `confirmation_decision=CONFIRM` 或 `REJECT`
- **AND** 系统按该决定执行或取消

#### Scenario: Unclear decision does not act

- **GIVEN** 上一轮存在待确认动作
- **WHEN** `confirmation_decision` 缺失或为 `UNCLEAR`
- **THEN** 系统不改变需求状态
- **AND** pending action 保持，回复请求用户明确确认

### Requirement: Paused state is HTTP-control only

系统 SHALL 将聊天中的“暂停/先别问”映射为 `LISTEN`，不映射为 `PAUSED`。`PAUSED` 只由 HTTP 控制 API 管理；处于 `PAUSED` 的会话拒绝普通消息。

#### Scenario: Chat pause means silent listening

- **GIVEN** 会话处于 COLLECTING
- **WHEN** 用户说“暂停一下”
- **THEN** 会话进入 LISTENING
- **AND** 用户可以继续发送消息

#### Scenario: Paused session rejects messages

- **GIVEN** 会话已通过控制 API 进入 PAUSED
- **WHEN** 用户发送普通消息
- **THEN** 系统拒绝该消息
- **AND** 提示只能通过控制 API 恢复或关闭
