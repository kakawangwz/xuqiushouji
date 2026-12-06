# requirement-confirmation Specification

## Purpose

定义用户直述痛点/目标的自动确认、同一需求前后不一致时的差异询问，以及确认/拒绝后的版本与状态恢复规则，确保自动确认可追溯、可回退且不越过制度核验边界。

## Requirements

### Requirement: Auto-confirm user-stated pain points and goals

系统 SHALL 将用户本人直述、来源可定位、无歧义、非差异更新的 `PAIN_POINT` / `GOAL` 需求确认为 `CONFIRMED`，确认方式为 `USER_STATEMENT`。该确认 MUST NOT 改变 `authority_status`；其他需求类型 MUST NOT 自动确认。

#### Scenario: Direct pain point is auto-confirmed

- **GIVEN** 用户发送“我们现在是手工排班，很费时间且难度大”
- **WHEN** 系统创建痛点需求且字段无歧义
- **THEN** 需求状态变为 `CONFIRMED`
- **AND** 确认方式为 `USER_STATEMENT`，确认人为消息发送者
- **AND** `authority_status` 保持 `NOT_REQUIRED`

#### Scenario: Direct goal is auto-confirmed

- **GIVEN** 用户发送“希望减少人工排班时间，同时让夜班更公平”
- **WHEN** 系统创建目标需求且字段无歧义
- **THEN** 需求状态变为 `CONFIRMED`
- **AND** 确认记录绑定当前版本与来源消息

#### Scenario: Non-pain-goal types are not auto-confirmed

- **GIVEN** 用户描述一条硬性排班规则
- **WHEN** 系统创建 `BUSINESS_RULE` 需求
- **THEN** 需求保持 `TO_CONFIRM`
- **AND** 不产生 `USER_STATEMENT` 确认记录

### Requirement: Automatic confirmation is auditable

系统 SHALL 为每次 `USER_STATEMENT` 自动确认写入确认记录、状态历史、用户消息证据、确认证据（`USER_CONFIRMATION`）与审计事件。状态历史原因码 MUST 为 `USER_STATED`；审计 MUST 记录需求、版本、确认人与来源消息。

#### Scenario: Auto-confirmation writes confirmation and history

- **GIVEN** 一条痛点需求被自动确认
- **WHEN** 事务提交
- **THEN** 存在绑定当前版本的确认记录、用户消息证据与 `USER_CONFIRMATION` 证据
- **AND** 状态历史记录 `USER_STATED`
- **AND** 审计包含 `requirement.auto_confirmed`

#### Scenario: Confirmation is idempotent

- **GIVEN** 同一消息重复处理或重试
- **WHEN** 系统再次尝试自动确认同一版本
- **THEN** 不产生重复确认记录
- **AND** 需求状态保持 `CONFIRMED`

### Requirement: Automatic confirmation yields to ambiguity and conflicts

系统 MUST NOT 自动确认处于 `TO_CLARIFY`、存在歧义、低置信度或被冲突检测移入 `CONFLICT` 的需求。差异更新 MUST NOT 自动确认。

#### Scenario: Ambiguous pain point stays unconfirmed

- **GIVEN** 痛点字段包含歧义或置信度为 LOW
- **WHEN** 系统创建需求
- **THEN** 需求保持 `TO_CLARIFY` 或 `TO_CONFIRM`
- **AND** 不产生自动确认

#### Scenario: Conflict prevents auto-confirmation

- **GIVEN** 新需求与另一需求形成高影响冲突
- **WHEN** 冲突检测完成
- **THEN** 需求状态为 `CONFLICT`
- **AND** 不产生 `USER_STATEMENT` 确认

#### Scenario: Discrepancy is not auto-confirmed

- **GIVEN** 同一需求同一字段的新值与当前值不同
- **WHEN** 系统追加新版本
- **THEN** 新版本保持 `TO_CONFIRM`
- **AND** 进入差异询问流程

### Requirement: Discrepancy updates require confirmation

同一需求、同一字段、同一 scope 的新值与当前值不同时，系统 SHALL 追加新版本并保持 `TO_CONFIRM`，写入 pending action，并在回复中围绕差异提问：“之前 X，现在 Y，按最新 Y 更新吗？”。回复可以包含同一差异问题的多个问句/备选；该问题 MUST NOT 替换或追加计划主问题，也 MUST NOT 把问题计划节点标记为 `ASKED`。

#### Scenario: Changed pain point triggers a discrepancy question

- **GIVEN** 已确认痛点“手工排班很费时间”
- **WHEN** 用户说“其实是夜班更费时间”
- **THEN** 系统追加新版本但保持 `TO_CONFIRM`
- **AND** 回复围绕是否按最新说法更新
- **AND** 不提出问题计划主问题

#### Scenario: Changed structured value triggers a discrepancy question

- **GIVEN** 同一 scope 的 `minimum_staff` 当前为 2
- **WHEN** 用户说“改成 3 个”
- **THEN** 追加版本 3 但保持 `TO_CONFIRM`
- **AND** 回复询问是否按 3 更新

#### Scenario: No planned question is asked

- **GIVEN** 本轮存在差异且问题计划选中主问题 Q
- **WHEN** 系统生成回复
- **THEN** 回复不提出 Q，`used_question_id` 为空
- **AND** Q 的节点状态不因本轮改变

### Requirement: Confirming or rejecting the latest value

系统 SHALL 根据用户下一轮的 `CONFIRM_REQUIREMENT` 决策处理差异：`confirmation_decision=CONFIRM` 将当前版本置为 `CONFIRMED`；`confirmation_decision=REJECT` 追加一个回退版本（旧值），恢复差异前状态（原为 `CONFIRMED` 则恢复 `CONFIRMED`），原因码 `USER_REJECTED_CHANGE`，确认方式 `EXPLICIT_TEXT`。两种情况都 MUST 清空 pending action。

#### Scenario: Confirm accepts the latest value

- **GIVEN** 存在待确认的差异版本且用户回复“按最新”
- **WHEN** 系统处理 `confirmation_decision=CONFIRM`
- **THEN** 当前版本变为 `CONFIRMED`
- **AND** pending action 被清空
- **AND** 写入确认证据与审计

#### Scenario: Reject restores the previous value

- **GIVEN** 差异前需求为 `CONFIRMED`，旧值为 2，新值为 3
- **WHEN** 用户回复“不，还是按之前的 2 人”
- **THEN** 系统追加一个值为 2 的回退版本
- **AND** 需求状态恢复 `CONFIRMED`
- **AND** 状态历史记录 `USER_REJECTED_CHANGE`
- **AND** pending action 被清空

#### Scenario: Reject with non-confirmed previous status

- **GIVEN** 差异前需求为 `TO_CONFIRM`
- **WHEN** 用户拒绝最新值
- **THEN** 回退版本恢复为 `TO_CONFIRM`
- **AND** 不虚构确认记录

### Requirement: Pending action is session-scoped and cleared by unrelated messages

系统 SHALL 将差异/确认/撤回的 pending action 限定在当前 session，并在用户给出明确 `CONFIRM` / `REJECT` 或发送其他实质性消息之前保持。`confirmation_decision=UNCLEAR` 或缺失时 MUST 保持 pending 并请求明确确认；其他实质性意图或新业务消息 MUST 清空 pending action；跨 session MUST NOT 读取或复用 pending action。

#### Scenario: Unrelated message clears pending action

- **GIVEN** 存在待确认的差异
- **WHEN** 用户下一条消息是新的业务需求而非确认/拒绝
- **THEN** pending action 被清空
- **AND** 差异版本保持 `TO_CONFIRM`

#### Scenario: Pending action is not shared across sessions

- **GIVEN** 会话 A 存在 pending action
- **WHEN** 用户在同一租户的会话 B 发送“确认”
- **THEN** 会话 B 不受会话 A 的 pending action 影响
- **AND** 会话 A 的待确认状态保持不变
