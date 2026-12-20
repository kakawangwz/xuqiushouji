# Spec Delta

## Purpose

定义访谈 Agent 最终上线运行和健康边界，确保 V2.1 会话依赖持久化数据库而不依赖进程内状态或旧任务队列。

## ADDED Requirements

### Requirement: V2.1 interview runs as one application service
V2.1 访谈处理 SHALL 由单一 FastAPI 应用运行单元提供，所有会话状态和待恢复消息 MUST 持久化到 PostgreSQL。

#### Scenario: Application process restarts
- **WHEN** FastAPI 进程重启
- **THEN** 已接受访谈和消息状态可从数据库恢复
- **AND** 恢复不依赖原进程内存

### Requirement: Readiness reports required dependencies
就绪检查 SHALL 验证 API 与数据库连接，并对模型配置状态提供可操作诊断，不泄露密钥。

#### Scenario: Database is unavailable
- **WHEN** 数据库连接不可用
- **THEN** readiness 返回未就绪状态
- **AND** 响应不包含凭据或客户对话内容

### Requirement: Legacy sessions have an explicit access path
运行切换 MUST 保留经批准的历史会话读取与数据导出路径，且新 V2.1 写入不得改变旧会话语义。

#### Scenario: Legacy session is opened after cutover
- **WHEN** 用户读取切换前创建的旧会话
- **THEN** 系统按其既有数据语义提供授权读取
- **AND** 不将旧 Requirement 状态自动解释为 Fact 确认状态

### Requirement: Removed runtime dependencies are not required
V2.1 核心访谈、消息、事实和材料接口 MUST 在没有 Celery Worker 或 Redis 服务时正常工作。

#### Scenario: Worker and Redis are unavailable
- **WHEN** V2.1 服务只连接 PostgreSQL 且 Worker/Redis 未运行
- **THEN** V2.1 核心访谈及材料接口仍可完成其规定操作
- **AND** 健康状态不因非必需 Redis 服务而失败
