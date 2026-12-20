# Tasks

## 1. SOP 基线与模板

- [ ] 1.1 建立排班试点角色、范围和术语基线；验证交付物 `docs/interview/v21-roster-baseline.md`
- [ ] 1.2 由排班专家标注首批访谈样例与预期事实；验证 `uv run pytest tests/v21_interview/test_annotated_cases.py`
- [ ] 1.3 定义六阶段和维度适用性模板 schema；验证 `uv run pytest tests/v21_interview/test_template_schema.py`
- [ ] 1.4 校验模板关键槽位和不适用配置；验证 `uv run pytest tests/v21_interview/test_template_coverage.py`

## 2. 编排行为

- [ ] 2.1 扩展分析 DTO 表达歧义、范围和冲突候选；验证 `uv run pytest tests/v21_interview/test_analysis_dto.py`
- [ ] 2.2 实现维度状态和跨维度主题切换；验证 `uv run pytest tests/v21_interview/test_dimension_flow.py`
- [ ] 2.3 实现单主问题选择及中性澄清策略；验证 `uv run pytest tests/v21_interview/test_question_selection.py`
- [ ] 2.4 实现明确事实复述和未确认继续推进；验证 `uv run pytest tests/v21_interview/test_natural_recap.py`
- [ ] 2.5 实现问询去重、预算和拒答处理；验证 `uv run pytest tests/v21_interview/test_question_budget.py`
- [ ] 2.6 接入敏感信息保护并引导脱敏场景；验证 `uv run pytest tests/v21_interview/test_privacy_redirect.py`
- [ ] 2.7 建立核心追问/覆盖评测并输出指标；验证 `uv run pytest tests/v21_interview/test_evals.py`
