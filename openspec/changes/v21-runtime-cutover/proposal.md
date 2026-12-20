# Proposal

## Why

当前部署和依赖仍包含 Celery、Redis、独立 Worker 以及本地前端，与 V2.1 单 FastAPI + PostgreSQL 的最终上线形态不一致。只有在新访谈、事实和材料闭环通过后，才能安全退役旧运行路径。

## What Changes

- 切换默认新会话到 V2.1 Interview API 和持久化 SSE 流程。
- 移除生产部署对旧 Worker、Redis 和本地前端的依赖。
- 保留历史会话只读访问和经批准的兼容迁移策略。
- 更新生产部署、健康检查、备份恢复和回滚文档。

## Capabilities

### New Capabilities

- `v21-runtime-deployment`: V2.1 单应用运行边界、健康检查和历史兼容行为。

### Modified Capabilities

None.

## Impact

依赖其余 V2.1 changes 均验收通过。影响 Docker 配置、依赖清单、API 默认路由、旧路由访问、运维文档和集成测试。此 change 是最后执行的切换，不提前删除旧运行路径。
