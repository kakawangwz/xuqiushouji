# requirement-source-evidence Specification

## Purpose

定义需求清单如何暴露可定位的用户原话摘要，并支持从需求卡回到来源消息。

## Requirements

### Requirement: Requirement list exposes a redacted source quote

系统 SHALL 在需求列表项中返回脱敏原话摘要和来源消息标识。摘要 MUST 优先取当前需求版本绑定的 `USER_MESSAGE` 证据；没有当前版本证据时，可回退到最近一条 `USER_MESSAGE` 证据；完全没有用户消息证据时 MUST 返回空值。

#### Scenario: Requirement with evidence exposes quote

- **GIVEN** 一条需求存在 `USER_MESSAGE` 证据，证据原文为“夜班至少 3 个护士”
- **WHEN** 客户端请求需求列表
- **THEN** 该项包含 `source_quote=“夜班至少 3 个护士”`
- **AND** 包含对应的 `source_message_id`

#### Scenario: Requirement without evidence has no quote

- **GIVEN** 一条需求没有 `USER_MESSAGE` 证据
- **WHEN** 客户端请求需求列表
- **THEN** 该项的 `source_quote` 与 `source_message_id` 为空
- **AND** 列表仍正常返回该需求

### Requirement: Requirement card displays a bounded quote excerpt

系统 SHALL 在需求卡标题下展示脱敏原话摘要。摘要 MUST 有长度上限（默认 120 字符），超出时截断并加省略号；完整原文保留在需求详情/证据链中。

#### Scenario: Long quote is truncated in the card

- **GIVEN** 一条证据原文超过 120 字符
- **WHEN** 需求卡渲染
- **THEN** 卡片显示前 120 字符并加省略号
- **AND** 需求详情仍可查看完整证据原文

#### Scenario: Short quote is shown in full

- **GIVEN** 一条证据原文不超过 120 字符
- **WHEN** 需求卡渲染
- **THEN** 卡片完整展示该脱敏原文

### Requirement: Locate source message from the requirement card

系统 SHALL 提供从需求卡定位来源消息的操作。定位 MUST 选中对应消息并展示其解析，且 MUST NOT 改变需求状态或版本。

#### Scenario: Clicking locate selects the source message

- **GIVEN** 需求卡包含 `source_message_id`
- **WHEN** 用户点击“查看原话”
- **THEN** 对话区选中该来源消息
- **AND** 右侧展示该消息的解析
- **AND** 需求状态与版本保持不变

### Requirement: Quote exposure respects redaction and authorization

系统 SHALL 只暴露已脱敏的原文片段，并继续按会话读取权限校验租户与用户范围。未授权请求 MUST 被拒绝，且不得通过错误信息泄露原文。

#### Scenario: Redacted placeholder is returned as stored

- **GIVEN** 证据原文中包含 `[患者姓名]` 等脱敏占位符
- **WHEN** 客户端读取需求列表
- **THEN** 返回的摘要保留脱敏占位符
- **AND** 不返回脱敏前的原文

#### Scenario: Unauthorized user cannot read quote

- **GIVEN** 用户无权访问该需求所属会话
- **WHEN** 用户请求需求列表或需求详情
- **THEN** 服务端返回 403 或 404
- **AND** 响应不包含任何原话摘要
