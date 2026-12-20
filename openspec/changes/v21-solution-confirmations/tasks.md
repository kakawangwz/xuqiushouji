# Tasks

## 1. 确认事件模型

- [ ] 1.1 定义 C1–C7、意见类型及处理状态；验证 `uv run pytest tests/v21_confirmations/test_enums.py`
- [ ] 1.2 建立 ConfirmationEvent 与材料版本外键；验证 `uv run alembic upgrade head` 与 `uv run pytest tests/v21_confirmations/test_schema.py`
- [ ] 1.3 为事件表配置租户 RLS 和组合外键；验证 `uv run pytest tests/v21_confirmations/test_rls.py`

## 2. 意见登记和审计

- [ ] 2.1 实现带角色校验的意见登记服务；验证 `uv run pytest tests/v21_confirmations/test_service.py`
- [ ] 2.2 实现意见处理状态、责任人和期限更新；验证 `uv run pytest tests/v21_confirmations/test_followup.py`
- [ ] 2.3 实现确认意见 API 和材料版本校验；验证 `uv run pytest tests/v21_confirmations/test_api.py`
- [ ] 2.4 验证沉默、未参会和模型摘要不产生认可事件；验证 `uv run pytest tests/v21_confirmations/test_no_implicit_approval.py`
- [ ] 2.5 补齐权限及审计集成用例；验证 `uv run pytest tests/v21_confirmations/test_authorization_audit.py`
