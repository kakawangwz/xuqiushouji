# intent-analysis-panel Specification

## Purpose

定义右侧意图理解面板的解析选择行为：默认跟随最新用户消息，历史消息可固定查看，并可随时回到最新。

## Requirements

### Requirement: Default to the latest user message analysis

系统 SHALL 在用户未固定查看历史消息时，展示最近一条用户消息的解析结果。出现新的用户消息后，面板 MUST 跟随到该消息的解析，而不是停留在旧消息。

#### Scenario: Panel opens on the latest message

- **GIVEN** 会话中已有用户消息 A 和 B，且用户未固定任何历史消息
- **WHEN** 用户打开会话并查看右侧面板
- **THEN** 面板展示 B 的解析结果

#### Scenario: New message advances the panel

- **GIVEN** 面板正在展示最新消息 B 的解析
- **WHEN** 用户发送新消息 C 且 C 的解析完成
- **THEN** 面板切换到 C 的解析结果

### Requirement: Pin a historical message analysis

系统 SHALL 允许用户点击某条历史用户消息，将其解析固定展示。固定期间，更新消息的解析 MUST NOT 自动替换当前内容；面板 SHALL 明确提示正在查看历史解析。

#### Scenario: Historical message stays pinned

- **GIVEN** 用户点击历史消息 A
- **WHEN** 面板加载 A 的解析
- **THEN** 面板展示 A 的解析并标记为历史解析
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

系统 SHALL 在用户切换到另一会话时清除上一条会话固定的消息选择。新会话的面板 MUST NOT 展示上一会话的消息解析。

#### Scenario: No cross-session stale analysis

- **GIVEN** 用户在会话 1 固定了消息 A
- **WHEN** 用户打开会话 2
- **THEN** 会话 2 的面板不展示消息 A 的解析
- **AND** 面板展示会话 2 的最新解析或空状态
