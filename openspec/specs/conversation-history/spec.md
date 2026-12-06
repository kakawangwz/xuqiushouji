# conversation-history Specification

## Purpose

定义本地验证台对会话历史的完整展示与增量刷新行为，确保首屏之后的消息不会因分页上限而永久缺失。

## Requirements

### Requirement: Complete conversation history is displayed

本地验证台 SHALL 展示会话的全部消息，而不只是第一页。首屏可以按页加载，但客户端 MUST 继续跟随 `next_cursor` 直到取完，或提供可发现的方式加载更早消息；超过 50 条消息时 MUST 不再截断后续对话。

#### Scenario: Messages after the first page are shown

- **GIVEN** 会话已有 80 条消息且接口每页最多返回 50 条
- **WHEN** 用户打开会话
- **THEN** 客户端加载后续分页
- **AND** 第 51–80 条消息可见
- **AND** 不出现“只显示前 25 轮”的截断

#### Scenario: Long history remains navigable

- **GIVEN** 会话消息超过 100 条
- **WHEN** 用户滚动或加载更早消息
- **THEN** 客户端按游标继续加载
- **AND** 不重复、不丢失消息

### Requirement: New messages appear incrementally

本地验证台 SHALL 在收到 `agent.message.completed`、`message.accepted` 或 `requirement.*` 等 SSE 事件后刷新对应消息页或追加事件内容，使新消息在无需手动刷新页面的情况下出现。

#### Scenario: New assistant message appears

- **GIVEN** 用户发送一条消息并保持页面打开
- **WHEN** Worker 完成解析并持久化 assistant 消息
- **THEN** 客户端收到 `agent.message.completed`
- **AND** 新消息出现在对话区底部

#### Scenario: New message does not reload earlier pages incorrectly

- **GIVEN** 客户端已加载全部历史
- **WHEN** 收到新消息事件
- **THEN** 刷新消息查询或追加新消息
- **AND** 已加载的更早消息不被清空或不重复

### Requirement: Message pagination contract remains cursor-based

消息列表 REST 接口 SHALL 保持 `cursor` + `limit` + `next_cursor` 的游标分页契约。本变更 MUST NOT 改变消息顺序或分页语义；完整展示由客户端跟随游标实现。

#### Scenario: API contract is unchanged

- **GIVEN** 客户端请求 `GET /sessions/{id}/messages?limit=50`
- **WHEN** 服务端返回
- **THEN** 响应仍包含 `items` 与 `next_cursor`
- **AND** 消息按 `message_order` 顺序返回

#### Scenario: Client follows the cursor

- **GIVEN** 响应返回非空 `next_cursor`
- **WHEN** 客户端请求下一页
- **THEN** 服务端返回游标之后的消息
- **AND** 客户端合并结果且不重复
