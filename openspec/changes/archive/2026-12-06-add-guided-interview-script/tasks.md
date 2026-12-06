# Tasks

## 1. Domain：完成模式与模板校验（测试先行）

- [x] 1.1 在 `tests/unit/test_question_planner.py` 增加失败测试：`QuestionNodeView` 带 `completion_mode`；`ASKED` 的 `ANSWER` 节点返回空 `missing_fields`、`is_follow_up=False`；`FIELDS` 节点行为不变；优先级顺序仍生效。验证：`uv run pytest tests/unit/test_question_planner.py -q`（预期先失败）。
- [x] 1.2 实现 `QuestionNodeView.completion_mode` 与 `QuestionPlanner.select_next()` 的 ANSWER 分支，使 1.1 通过。验证：`uv run pytest tests/unit/test_question_planner.py -q`。
- [x] 1.3 在 `tests/unit/test_template_validation.py` 增加失败测试：重复 `question_id`、空 `required_fields`、required 非 expected 子集、未知字段、跨维度字段、非法 `completion_mode`、未知 `depends_on` 均被拒绝。验证：`uv run pytest tests/unit/test_template_validation.py -q`（预期先失败）。
- [x] 1.4 实现 `src/roster_agent/domain/question_plan/template.py::validate_template_content()`，使用 `get_catalog()` 校验字段与维度，使 1.3 通过。验证：`uv run pytest tests/unit/test_template_validation.py -q`。

## 2. 2.0.0 访谈脚本模板

- [x] 2.1 新建 `templates/question_templates/hospital_roster_general/2.0.0.json`，按 `design.md` 的阶段 1–5 写入 Q-01-01 至 Q-05-06（28 题），使用既有 `dimensions[].questions[]` 结构与 `completion_mode`。验证：`uv run python -c "import json,pathlib; d=json.loads(pathlib.Path('templates/question_templates/hospital_roster_general/2.0.0.json').read_text(encoding='utf-8')); qs=[q for g in d['dimensions'] for q in g['questions']]; assert len(qs)==28 and len({q['question_id'] for q in qs})==28; print('ok')"`。
- [x] 2.2 追加阶段 6–11 的 Q-06-01 至 Q-11-09（32 题），总数为 60。验证：`uv run python -c "import json,pathlib; from roster_agent.domain.question_plan.template import validate_template_content; d=json.loads(pathlib.Path('templates/question_templates/hospital_roster_general/2.0.0.json').read_text(encoding='utf-8')); validate_template_content(d); qs=[q for g in d['dimensions'] for q in g['questions']]; assert len(qs)==60; print('ok')"`。
- [x] 2.3 新增 `tests/unit/test_question_template_v2.py`：版本 2.0.0、60 题、ID 唯一、required 非空且为 expected 子集、字段属于 Catalog 且维度匹配、completion_mode 合法、priority 按文件顺序严格递减、12 个 FIELDS / 48 个 ANSWER。验证：`uv run pytest tests/unit/test_question_template_v2.py -q`。
- [x] 2.4 更新 `README.md` 的种子示例为 `--template-version 2.0.0`，并在同一段落说明旧版本会话保持原版本。验证：`grep -n "template-version 2.0.0" README.md` 有输出，且命令与实际文件版本一致。

## 3. Application：服务与编排（测试先行）

- [x] 3.1 在 `tests/unit/test_question_plan_service.py` 增加失败测试：`materialize()` 保存 `completion_mode`；`update_coverage()` 对 `ANSWER` 节点不置 `ENOUGH_INFO`；缺省节点按 `FIELDS`；`mark_answered()` 只推进 `ASKED` 节点并记录 `partial` / `missing_fields`。验证：`uv run pytest tests/unit/test_question_plan_service.py -q`（预期先失败）。
- [x] 3.2 实现 `QuestionPlanService` 的 `completion_mode` 物化、`update_coverage` 分支、`mark_answered()`，并调用 `validate_template_content()`。验证：`uv run pytest tests/unit/test_question_plan_service.py -q`。
- [x] 3.3 在 `tests/unit/test_agent_orchestrator_reply.py` 增加失败测试：实质回答（ADD/MODIFY）推进 `ANSWER` 节点；`ASK_QUESTION`、`OFF_TOPIC`、`SKIP`、`DEFER`、隐私、`priority_question` 非空时不推进。验证：`uv run pytest tests/unit/test_agent_orchestrator_reply.py -q`（预期先失败）。
- [x] 3.4 在 `AgentOrchestrator.process_message()` 中实现实质回答判定，并在 `_compose_and_send()` 选下一问前调用 `mark_answered()`；使 3.3 通过。验证：`uv run pytest tests/unit/test_agent_orchestrator_reply.py -q`。

## 4. 集成、种子与 CI

- [x] 4.1 新增 `tests/integration/test_guided_interview_flow.py`：使用 2.0.0 创建会话；首条实质回答推进 Q-01-01 并在回复中提出 Q-01-02；FIELDS 题（如 Q-04-05）未覆盖时仍走定向追问。验证：`uv run pytest tests/integration/test_guided_interview_flow.py -q`。
- [x] 4.2 把 `tests/integration/test_session_template_version.py` 与 `tests/contract/test_sessions_messages.py` 中硬编码的 `1.0.1` 改为读取 `latest_template("hospital_roster_general")`（新会话应为 2.0.0），保留旧版本兼容场景。验证：`uv run pytest tests/integration/test_session_template_version.py tests/contract/test_sessions_messages.py -q`。
- [x] 4.3 更新 `.github/workflows/ci.yml`：先 seed `1.0.1`，再 seed `2.0.0`，确保新会话使用 2.0.0 且旧版本兼容测试有数据。验证：`grep -n "template-version 1.0.1\|template-version 2.0.0" .github/workflows/ci.yml` 两行均存在；本地按相同命令执行 seed 成功。
- [x] 4.4 更新 `templates/question_templates/hospital_roster_general/2.0.0.json` 的 `label_zh`/`description`，说明“医院排班需求访谈脚本（11 阶段 / 60 题，含 FIELDS/ANSWER）”。验证：`uv run python -c "import json,pathlib; d=json.loads(pathlib.Path('templates/question_templates/hospital_roster_general/2.0.0.json').read_text(encoding='utf-8')); assert '11 阶段' in d['label_zh']; print('ok')"`。
- [x] 4.5 在 `apps/api/routers/templates.py` 对 `dimensions` 按首次出现去重（保持顺序），并新增 `tests/unit/test_templates_router.py` 覆盖阶段分组重复维度代码的情况。验证：`uv run pytest tests/unit/test_templates_router.py -q`。

## 5. 集成验证（仅跨组检查）

- [x] 5.1 运行后端全量检查：`uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest -q`，确认无回归。
- [x] 5.2 校验 OpenSpec change：`openspec validate add-guided-interview-script --strict`，确认 change 有效且与实现一致。

## Workflow follow-up

- 完成评审与实现后归档 change，并验证归档结果。
