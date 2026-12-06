# Spec Delta

## ADDED Requirements

### Requirement: Chat skip and defer control question nodes

系统 SHALL 将聊天意图 `SKIP` 与 `DEFER` 应用到问题计划：`SKIP` 将当前选中问题或目标维度节点置为 `SKIPPED`；`DEFER` 将其置为 `DEFERRED`。两种动作 MUST 写入问题计划修订、原因与审计，且不得立即重复追问同一节点。

#### Scenario: Skip marks the current question skipped

- **GIVEN** 问题计划为本轮选中主问题 Q
- **WHEN** 用户说“这个问题跳过”
- **THEN** Q 的状态变为 `SKIPPED`
- **AND** 后续选择不再自动提出 Q

#### Scenario: Defer marks the target dimension deferred

- **GIVEN** 用户说“报表先放后面”
- **WHEN** 系统解析到 `DEFER` 并确定 `REPORTS_METRICS` 维度
- **THEN** 该维度的可提问节点变为 `DEFERRED`
- **AND** 系统继续其他维度

#### Scenario: Defer without a resolvable dimension asks for clarification

- **GIVEN** 用户说“这个以后再说”但无法确定目标维度
- **WHEN** 系统生成路由
- **THEN** 系统不擅自延后任意节点
- **AND** 回复澄清要延后哪一部分

### Requirement: Reorder is not a chat intent

系统 MUST NOT 从聊天消息中识别或执行问题重排。`REORDER` 仅保留在问题计划 API 中，由显式客户端操作触发；分析输出 schema MUST NOT 包含 `REORDER` 意图。

#### Scenario: Chat cannot reorder questions

- **GIVEN** 用户说“先问报表再问人员”
- **WHEN** 系统识别意图
- **THEN** 系统不会生成 `REORDER` 或直接改变问题顺序
- **AND** 可按 `DEFER`/`SKIP` 处理可识别的控制意图，或回复澄清

#### Scenario: Question plan API still supports reorder

- **GIVEN** 有权限的客户端调用问题计划 API
- **WHEN** 提交 `REORDER` 动作
- **THEN** 问题顺序按请求更新
- **AND** 写入问题计划修订、原因与审计
