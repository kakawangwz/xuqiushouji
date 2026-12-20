# Tasks

## 1. 快照和交付物基础

- [ ] 1.1 定义 Deliverable、版本和状态 DTO；验证 `uv run pytest tests/v21_deliverables/test_models.py`
- [ ] 1.2 新增交付物表与租户 RLS 迁移；验证 `uv run alembic upgrade head` 与 `uv run pytest tests/v21_deliverables/test_schema.py`
- [ ] 1.3 实现一致的事实 source_version 快照；验证 `uv run pytest tests/v21_deliverables/test_source_snapshot.py`
- [ ] 1.4 实现交付物版本读取和权限校验；验证 `uv run pytest tests/v21_deliverables/test_access.py`

## 2. 四类材料编译

- [ ] 2.1 实现 PRD 结构化编译及完整性检查；验证 `uv run pytest tests/v21_deliverables/test_prd.py`
- [ ] 2.2 实现一页纸纪要模板；验证 `uv run pytest tests/v21_deliverables/test_brief.py`
- [ ] 2.3 实现现状泳道图和节点证据引用；验证 `uv run pytest tests/v21_deliverables/test_swimlane.py`
- [ ] 2.4 实现三级需求清单和稳定 ID；验证 `uv run pytest tests/v21_deliverables/test_requirement_layers.py`
- [ ] 2.5 实现材料级状态、失败记录和独立重试；验证 `uv run pytest tests/v21_deliverables/test_retry.py`

## 3. 审阅接口和版本治理

- [ ] 3.1 实现交付物清单、指定版本预览和下载 API；验证 `uv run pytest tests/v21_deliverables/test_api.py`
- [ ] 3.2 实现 PRD 草稿编辑及差异版本记录；验证 `uv run pytest tests/v21_deliverables/test_edit_history.py`
- [ ] 3.3 实现编辑权限、审核状态和来源完整性审计；验证 `uv run pytest tests/v21_deliverables/test_review_audit.py`
- [ ] 3.4 增加访谈结束生成四类草稿的集成测试；验证 `uv run pytest tests/v21_deliverables/test_completion_flow.py`
