# Tasks

## 1. 事实领域与校验

- [ ] 1.1 定义 Fact 类型、来源、确定性和处理状态枚举；验证 `uv run pytest tests/v21_fact/test_enums.py`
- [ ] 1.2 定义范围及规则强度 DTO 校验；验证 `uv run pytest tests/v21_fact/test_scope.py`
- [ ] 1.3 实现来源类别映射并覆盖客户陈述与推断；验证 `uv run pytest tests/v21_fact/test_provenance.py`
- [ ] 1.4 实现证据跨度校验并复用脱敏消息规则；验证 `uv run pytest tests/v21_fact/test_evidence.py`

## 2. 持久化和应用服务

- [ ] 2.1 新增 Fact/Revision/Evidence/FollowUp 模型及迁移；验证 `uv run alembic upgrade head` 与 `uv run pytest tests/v21_fact/test_schema.py`
- [ ] 2.2 为新增表加组合外键和 RLS；验证 `uv run pytest tests/v21_fact/test_rls.py`
- [ ] 2.3 实现事实创建及追加式修订服务；验证 `uv run pytest tests/v21_fact/test_revision_service.py`
- [ ] 2.4 实现待跟进创建、分派和完成状态；验证 `uv run pytest tests/v21_fact/test_followup_service.py`
- [ ] 2.5 实现 Fact、Evidence 和 FollowUp 读取接口；验证 `uv run pytest tests/v21_fact/test_api.py`
- [ ] 2.6 为旧 Requirement 提供只读兼容查询测试；验证 `uv run pytest tests/v21_fact/test_legacy_mapping.py`
