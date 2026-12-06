# Spec Delta

## ADDED Requirements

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
