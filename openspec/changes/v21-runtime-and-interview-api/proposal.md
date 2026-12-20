# Proposal

## Why

V2.1 要求以单 FastAPI 服务提供持久化访谈和 SSE 对话，而现有 API 以 202 入队并依赖 Worker 完成回复。需要先统一接口与运行边界，建立可恢复、可幂等的最小访谈消息闭环，作为后续事实和访谈能力的基础。

## What Changes

- 新增 V2.1 Interview 创建、读取及消息接口，消息提交使用 request_id 幂等并按访谈顺序处理。
- 新消息接口返回 SSE 事件，消息先持久化，客户端断线后可通过访谈查询恢复结果。
- 在不移除旧 Session/Worker API 的前提下，为 V2.1 新会话提供兼容迁移窗口。
- 确认 Python 3.12 与 PostgreSQL 16 部署兼容性，同时保留当前开发环境 PostgreSQL 18 的可运行性。

## Capabilities

### New Capabilities

- `interview-api`: V2.1 访谈创建、读取、幂等消息和流式恢复契约。

### Modified Capabilities

None. Existing session/message APIs remain available for legacy sessions during migration.

## Impact

- 影响 `apps/api`、`src/roster_agent/application`、数据库模型与 Alembic 迁移、API 文档、部署配置及测试。
- 不在此 change 删除旧 Worker、Redis 或旧 API。
- 运行环境版本差异通过兼容性验证和部署决策记录处理，不在未验证前降级现有数据库。
