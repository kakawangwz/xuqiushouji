# Spec Delta

## Purpose

定义售前访谈消息的持久化、幂等处理、会话内顺序及流式响应，确保断线和重试不会造成消息丢失或重复状态迁移。

## ADDED Requirements

### Requirement: Interview messages are idempotent
消息提交 SHALL 接受调用方请求标识；同一访谈重复提交相同标识 MUST 返回原处理结果而不创建重复消息。

#### Scenario: Client retries after timeout
- **WHEN** 客户端以相同请求标识重试已接受的消息
- **THEN** 系统返回该消息的现有处理状态或结果
- **AND** 不重复执行事实写入或访谈状态迁移

### Requirement: Messages are processed in interview order
同一访谈的消息与状态迁移 SHALL 按序处理；处理状态 SHALL 在 PostgreSQL 中持久化以支持进程重启恢复。

#### Scenario: Application restarts during processing
- **WHEN** 服务进程在消息处理期间重启
- **THEN** 已持久化用户消息仍可恢复处理
- **AND** 不提交不完整模型输出作为最终回复

### Requirement: Message response streams through SSE
消息接口 SHALL 以 SSE 返回助手回复片段，并发送完成或错误事件；最终保存的助手消息 MUST 与已发送内容一致。

#### Scenario: SSE connection disconnects
- **WHEN** 客户端在消息已持久化后断开 SSE 连接
- **THEN** 断开连接不取消已接受消息的处理
- **AND** 客户端可查询访谈状态恢复最终结果

### Requirement: Interview API exposes deliverable access
系统 SHALL 提供按访谈查询材料清单、预览材料和下载材料的接口，并提供登记阶段意见的接口。

#### Scenario: Unauthorized caller requests a deliverable
- **WHEN** 调用方无权访问目标访谈
- **THEN** 系统拒绝材料读取或意见登记
- **AND** 响应不泄露交付物正文或客户意见
