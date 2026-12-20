# Tasks

## 1. 切换前门禁

- [ ] 1.1 核对 Interview、Fact、访谈、知识、交付物和确认 changes 均已验收；验证 `openspec list --json`
- [ ] 1.2 验证 PostgreSQL 目标版本迁移和恢复演练；验证 `uv run pytest tests/v21_cutover/test_database_restore.py`
- [ ] 1.3 验证单 FastAPI 负载、超时和 SSE 连接上限；验证 `uv run pytest tests/v21_cutover/test_load_limits.py`

## 2. 部署与默认路由

- [ ] 2.1 更新生产 Compose/容器配置为 API 与 PostgreSQL；验证 `docker compose -f deploy/compose/docker-compose.yml config`
- [ ] 2.2 移除生产启动对 Celery Worker/Beat 的调用；验证容器启动检查 `uv run pytest tests/v21_cutover/test_single_service_start.py`
- [ ] 2.3 将新建访谈默认路由切换到 V2.1 API；验证 `uv run pytest tests/v21_cutover/test_default_interview_route.py`
- [ ] 2.4 验证没有 Redis 时 V2.1 核心链路正常；验证 `uv run pytest tests/v21_cutover/test_without_redis.py`
- [ ] 2.5 验证旧会话只读兼容及导出；验证 `uv run pytest tests/v21_cutover/test_legacy_read.py`

## 3. 运维和回滚

- [ ] 3.1 更新部署、健康检查和备份恢复手册；验证文档中的命令在预发环境执行通过
- [ ] 3.2 演练关闭 V2.1 新建入口并回滚应用版本；验证 `uv run pytest tests/v21_cutover/test_rollback_switch.py`
- [ ] 3.3 完成预发无 Worker/Redis 核心功能验收并记录结果；验证交付物 `docs/runbooks/v21-cutover-checklist.md`
