# Tasks

## 1. 运行与契约基线

- [ ] 1.1 补建 V2.1 API 测试目录和数据库测试 fixture；验证 `uv run pytest tests/v21_api/test_health.py`
- [ ] 1.2 固定 POST SSE 事件 schema 并记录 OpenAPI 契约；验证 `uv run pytest tests/v21_api/test_contract.py`
- [ ] 1.3 在 PostgreSQL 16 与 18 上跑最小迁移兼容测试；验证 `uv run pytest tests/v21_api/test_postgres_compat.py`
- [ ] 1.4 为同步模型处理设定超时和并发基线并跑负载样例；验证 `uv run pytest tests/v21_api/test_request_limits.py`

## 2. 访谈基础持久化

- [ ] 2.1 定义 Interview 和消息状态 DTO/领域类型；验证 `uv run pytest tests/v21_api/test_interview_models.py`
- [ ] 2.2 新增 Interview、消息 request_id 和处理状态迁移；验证 `uv run alembic upgrade head` 与 `uv run pytest tests/v21_api/test_schema.py`
- [ ] 2.3 为新表配置租户约束与 RLS；验证 `uv run pytest tests/v21_api/test_rls.py`
- [ ] 2.4 实现 Interview 创建和读取服务；验证 `uv run pytest tests/v21_api/test_interview_service.py`

## 3. 消息处理和 SSE

- [ ] 3.1 实现 request_id 幂等写入；验证 `uv run pytest tests/v21_api/test_idempotency.py`
- [ ] 3.2 实现会话版本锁和顺序消费；验证 `uv run pytest tests/v21_api/test_message_order.py`
- [ ] 3.3 实现模型失败记录和可恢复处理状态；验证 `uv run pytest tests/v21_api/test_recovery.py`
- [ ] 3.4 实现完整回复事务持久化；验证 `uv run pytest tests/v21_api/test_reply_persistence.py`
- [ ] 3.5 实现 SSE message/status/done/error 响应；验证 `uv run pytest tests/v21_api/test_sse.py`
- [ ] 3.6 完成鉴权、DLP 和断连恢复契约测试；验证 `uv run pytest tests/v21_api/test_security_reconnect.py`
- [ ] 3.7 更新 API 使用文档并运行文档示例；验证 `uv run pytest tests/v21_api/test_contract.py`
