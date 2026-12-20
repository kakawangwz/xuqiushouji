# Spec Delta

## Purpose

定义 V2.1 访谈会话和消息 HTTP 边界，确保请求可重试、消息有序，并能从断线中恢复。

## ADDED Requirements

### Requirement: Create and read an interview
系统 SHALL 支持创建访谈并读取其状态、当前阶段、当前维度及最近已持久化回复。

#### Scenario: Create an interview
- **WHEN** 有权限的调用方提交场景、范围和语言
- **THEN** 系统返回 interview_id 和访谈初始状态
- **AND** 后续读取返回同一访谈的持久化状态

### Requirement: Submit an idempotent interview message
访谈消息 SHALL 接受 request_id；同一访谈重复提交相同 request_id MUST 返回原消息处理状态或结果。

#### Scenario: Retry a previously accepted message
- **WHEN** 客户端使用相同 request_id 重试
- **THEN** 系统不创建重复消息或重复状态迁移
- **AND** 返回原消息的状态或已保存回复

### Requirement: Preserve interview message order
系统 SHALL 按访谈顺序处理已接受消息，并持久化输入、处理状态及最终回复以支持进程重启恢复。

#### Scenario: Process restarts after message acceptance
- **WHEN** 服务在消息处理过程中重启
- **THEN** 已保存消息保持可查询并可恢复处理
- **AND** 不完整模型输出不作为最终助手回复返回

### Requirement: Stream persisted assistant replies
消息接口 SHALL 以 SSE 返回 message、status、done 或 error 事件；发送给客户端的完整回复 MUST 与持久化回复一致。

#### Scenario: Client disconnects during streaming
- **WHEN** SSE 连接在回复传输期间断开
- **THEN** 已接受消息的处理不因连接断开而丢失
- **AND** 客户端可查询访谈并取得最终已保存回复

### Requirement: Protect interview API data
所有访谈 API SHALL 校验租户和资源权限，并在消息持久化前执行输入长度与隐私检查。

#### Scenario: Caller is outside the interview scope
- **WHEN** 调用方无权访问目标访谈
- **THEN** 系统拒绝请求且不泄露访谈内容
