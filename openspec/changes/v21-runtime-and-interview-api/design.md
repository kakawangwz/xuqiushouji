# Design

## Context

当前消息接口将输入写入队列后返回 202，由 Celery Worker 串行处理。V2.1 的上线基线规定单 FastAPI 应用和 SSE。当前开发 Compose 使用 PostgreSQL 18.7，而 V2.1 列出 PostgreSQL 16。

## Goals / Non-Goals

**Goals:**

- 建立新旧会话边界清晰的 V2.1 API 和消息处理入口。
- 先解决 POST SSE 与独立 GET events 两种文档描述之间的契约冲突。
- 明确数据库版本兼容策略及同步模型调用的运行边界。

**Non-Goals:**

- 本 change 不删除现有 Session API、Worker、Redis 或本地前端。
- 不执行现有 PostgreSQL 数据目录的降级或破坏性迁移。
- 不实现 Fact、访谈阶段策略或交付物业务。

## Decisions

### 消息接口使用 POST SSE

采用 V2.1 第 18.3 节的 `POST /v1/interviews/{id}/messages` 直接返回 SSE，事件包含 message/status/done/error。第 14 节的独立 events 端点不作为消息主响应路径。访谈 GET 接口负责断线恢复和读取已保存回复。理由是消息请求已有 request_id，能将一次提交和流式响应关联。

### 先完整生成并持久化，再分块发送

遵循第 18.4 节，服务先生成完整回复并在事务内保存，再将保存的文本分块发送。这样可保证重试读取的最终回复与 SSE 内容一致。模型调用期间通过数据库会话版本/锁保证访谈串行，连接断开不取消已接受消息。

### 数据库采用双版本兼容验证

新增 DDL 以 PostgreSQL 16 可用特性为基线，并继续在当前 PostgreSQL 18 开发环境运行。上线数据库版本在部署评审中确认，不对现有数据目录做 18 到 16 的原地降级。若 16 是硬性目标，使用新实例迁移/恢复数据。

### 同步请求能力设为验收门槛

单 FastAPI 运行方式下验证 LLM 超时、并发上限、锁等待和 SSE 长连接。若目标负载下同步处理无法通过门槛，暂停切换并重新评审，不在本 change 静默保留队列为隐藏依赖。

## Risks / Trade-offs

- [模型延迟占用 API worker] → 限制并发和总超时，并进行目标负载测试。
- [PostgreSQL 16/18 行为差异] → 在两个版本运行迁移与集成测试，避免使用仅 18 支持的语法。
- [旧 API 与新 API 同期存在] → 仅由新 Interview 路由处理 V2.1 会话，按类型/版本明确查询边界。

## Migration Plan

先新增 schema 和 API，不改变旧路由。验证后由配置选择新访谈 API。回滚时关闭新建 V2.1 访谈入口，保留已保存数据和旧路由。
