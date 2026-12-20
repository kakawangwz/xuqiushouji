# Tasks

## 1. 产品知识模型与审核

- [ ] 1.1 定义 ProductStatement 版本和审核状态 DTO；验证 `uv run pytest tests/v21_knowledge/test_models.py`
- [ ] 1.2 新增知识条目表、版本约束和迁移；验证 `uv run alembic upgrade head` 与 `uv run pytest tests/v21_knowledge/test_schema.py`
- [ ] 1.3 增加租户/角色权限和审计记录；验证 `uv run pytest tests/v21_knowledge/test_authorization.py`
- [ ] 1.4 实现发布、失效和新版本流程；验证 `uv run pytest tests/v21_knowledge/test_lifecycle.py`

## 2. 检索与回答引用

- [ ] 2.1 实现按关键词、标签和适用条件检索；验证 `uv run pytest tests/v21_knowledge/test_retrieval.py`
- [ ] 2.2 将有效知识及引用注入模型上下文；验证 `uv run pytest tests/v21_knowledge/test_prompt_context.py`
- [ ] 2.3 校验回答引用确实来自检索结果；验证 `uv run pytest tests/v21_knowledge/test_citation_validation.py`
- [ ] 2.4 将无依据问题转为待核实 FollowUp；验证 `uv run pytest tests/v21_knowledge/test_unknown_fallback.py`
- [ ] 2.5 建立高频产品能力回答冻结评测；验证 `uv run pytest tests/v21_knowledge/test_eval_cases.py`
