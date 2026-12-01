# Tasks

> 以下为待批准后的实施清单；本轮只创建 OpenSpec 工件，不执行实现。每项 ≤2 小时，验证命令写在任务内。

## 1. Prompt v1.1

- [x] 1.1 新增 `templates/prompts/analysis_proposal/v1.1.0/system.md` 与 `output_schema.json`：加入完整 Field Catalog 字段码、pain_point/goal_summary/current_process_step 规则、非数字痛点示例、排除规则与 normalized_value 要求；验证：`uv run pytest tests/unit/test_extraction_prompt_v11.py -q`（≤2h）
- [x] 1.2 补 prompt 单测：所有 Field Catalog 字段码出现在 prompt、schema 仍为严格 JSON、痛点和排除指令存在；验证：`uv run pytest tests/unit/test_extraction_prompt_v11.py -q`（≤1h）
- [x] 1.3 验证 `PromptManager` 默认加载 v1.1.0 并记录版本/hash；补测试；验证：`uv run pytest tests/unit/test_prompt_manager.py -q`（≤1h）

## 2. 服务端可读值

- [x] 2.1 实现 `format_field_value`：normalized → raw_value → raw_text 回退，RANGE/ARRAY/OBJECT/BOOLEAN 格式化；补单测；验证：`uv run pytest tests/unit/test_field_display.py -q`（≤2h）
- [x] 2.2 在 `AnalysisFieldDto`/`RequirementFieldDto` 增加 `display_value`，由 presenter 计算；更新前端类型；补 DTO 测试；验证：`uv run pytest tests/unit/test_field_display.py -q`（≤1.5h）
- [x] 2.3 需求标题/描述改用同一格式化函数，避免 `[object Object]`；补测试；验证：`uv run pytest tests/unit/test_requirement_display.py -q`（≤1h）

## 3. 前端展示

- [x] 3.1 `AnalysisPanel` 值列使用 `display_value` 兜底并增加“范围”展示（scope 为空显示“未指定”）；补组件测试；验证：`npm --prefix frontend run test:unit -- --run src/features/analysis/__tests__/AnalysisPanel.test.tsx`（≤2h）
- [x] 3.2 `RequirementDetail` 字段行展示 `display_value` 与 scope；补组件测试；验证：`npm --prefix frontend run test:unit -- --run src/features/requirements/__tests__/RequirementDetail.test.tsx`（≤1.5h）

## 4. Mock 与评测

- [x] 4.1 Mock Provider 增加窄规则：消息含“手工排班”且含“费时间/难度大”时输出整句 `pain_point`，置信度 MEDIUM；补单测并确认 frozen v1 用例不受影响；验证：`uv run pytest tests/unit/test_mock_pain_point.py tests/evals/test_frozen_eval.py -q`（≤1.5h）
- [x] 4.2 新增 `tests/evals/extraction_v2/cases.json` 与测试，覆盖非数字痛点/目标、数字+实体、问候/跑题不抽取、低置信歧义；验证：`uv run pytest tests/evals/test_extraction_v2.py -q`（≤2h）
- [x] 4.3 运行 frozen v1 与全量 eval，确认无回归；验证：`uv run pytest tests/evals -q`（≤1h）

## 5. 最终检查

- [x] 5.1 运行 `uv run ruff check .`、`uv run pyright`、`uv run pytest -q`（≤1.5h）
- [x] 5.2 运行 `openspec validate "improve-field-extraction-coverage" --strict`，确认退出码 0（≤0.5h）

## Workflow follow-up

- 等你批准后再进入实现；实现完成后按项目评审要求归档 change。
- 归档前复核 frozen v1/v2、全量测试与 `openspec validate --strict`。
