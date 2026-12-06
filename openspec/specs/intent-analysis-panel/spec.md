# intent-analysis-panel Specification

## Purpose

定义右侧“本轮理解”面板的读取与选择行为：展示最新用户消息的解析结果，支持固定历史解析、回到最新，并在会话切换时清空固定状态；面板只读，不修改解析或需求。

## Requirements

### Requirement: Default to the latest user message analysis

用户未固定历史消息时，右侧面板 SHALL 展示最近一条用户消息的解析结果。出现新的用户消息且解析完成后，面板 MUST 跟随到该消息，而不是停留在旧消息。

#### Scenario: Panel opens on the latest message

- **GIVEN** 会话中已有用户消息 A 和 B，且用户未固定任何历史消息
- **WHEN** 用户打开会话并查看右侧“本轮理解”面板
- **THEN** 面板展示 B 的解析结果

#### Scenario: New message advances the panel

- **GIVEN** 面板正在展示最新消息 B 的解析
- **WHEN** 用户发送新消息 C 且 C 的解析完成
- **THEN** 面板切换到 C 的解析结果

### Requirement: Pin a historical message analysis

用户点击某条历史用户消息时，系统 SHALL 将面板固定到该消息的解析；固定期间更新消息的解析 MUST NOT 自动替换当前内容，面板 SHALL 标明正在查看历史解析。

#### Scenario: Historical message stays pinned

- **GIVEN** 用户点击历史消息 A
- **WHEN** 面板加载 A 的解析
- **THEN** 面板展示 A 的解析并标明历史解析
- **AND** 后续新消息的解析不会自动替换 A

#### Scenario: Newer analysis is offered without yanking

- **GIVEN** 用户正在固定查看历史消息 A
- **WHEN** 更新的消息 C 完成解析
- **THEN** 面板仍展示 A
- **AND** 提供一个非阻塞的“有新解析，回到最新”入口

### Requirement: Return to latest analysis

系统 SHALL 提供“回到最新”操作。用户发送新消息时，系统 MUST 清除历史固定状态并跟随该新消息的解析。

#### Scenario: Explicit return to latest

- **GIVEN** 用户正在固定查看历史消息 A
- **WHEN** 用户点击“回到最新”
- **THEN** 面板展示最近一条用户消息的解析

#### Scenario: Sending a message clears the pin

- **GIVEN** 用户正在固定查看历史消息 A
- **WHEN** 用户发送新消息 D
- **THEN** 历史固定状态被清除
- **AND** 面板展示 D 的解析或等待 D 的解析完成

### Requirement: Reset pinned selection on session change

用户切换到另一会话时，系统 SHALL 清除上一会话固定选择；新会话面板 MUST NOT 展示上一会话的解析。

#### Scenario: No cross-session stale analysis

- **GIVEN** 用户在会话 1 固定了消息 A
- **WHEN** 用户打开会话 2
- **THEN** 会话 2 的面板不展示消息 A 的解析
- **AND** 面板展示会话 2 的最新解析或空状态

### Requirement: Read-only intent and field display

面板 SHALL 展示当前解析的主意图、附加意图、涉及维度、抽取字段、歧义、风险标记与模型/prompt 版本。每个字段 MUST 展示中文标签、展示值、置信度、字段状态和来源区间。面板 MUST NOT 修改解析、字段、需求或问题计划状态。

#### Scenario: Intent and fields are visible

- **GIVEN** 某用户消息解析成功并抽取出字段
- **WHEN** 用户查看该消息的“本轮理解”面板
- **THEN** 面板展示主/附加意图、涉及维度、字段列表与模型/prompt 信息
- **AND** 字段列表包含标签、展示值、置信度、字段状态与来源区间

#### Scenario: Panel is read-only

- **GIVEN** 用户查看解析结果
- **WHEN** 用户与面板交互
- **THEN** 系统不修改解析、需求或问题计划
- **AND** 不提供字段纠正、确认或反馈写操作

### Requirement: Pending and failed analysis states

解析仍在排队/处理中时，面板 SHALL 展示等待状态；无解析或解析失败时 MUST 展示明确空状态或错误信息，不得展示其他消息的解析作为替代。

#### Scenario: Pending analysis

- **GIVEN** 用户消息已发送但解析尚未完成
- **WHEN** 用户查看该消息
- **THEN** 面板展示“解析中/排队中”状态
- **AND** 不展示上一条消息的解析冒充当前结果

#### Scenario: Failed analysis

- **GIVEN** 某消息解析失败
- **WHEN** 用户查看该消息
- **THEN** 面板展示失败状态与错误码
- **AND** 不展示伪造的字段或意图

### Requirement: Read authorization

系统 SHALL 仅允许当前租户、且对该会话有读取权限的用户查看消息解析。无权限或消息不属于当前会话时 MUST 返回不可见/未找到，不得泄露其他会话解析。

#### Scenario: Cross-tenant message is not visible

- **GIVEN** 用户属于租户 A，消息属于租户 B
- **WHEN** 用户请求该消息解析
- **THEN** 系统返回未找到或拒绝
- **AND** 不返回意图或字段内容
