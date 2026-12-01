# Tasks

## 1. Template 1.0.1 and required fields

- [x] 1.1 Create `templates/question_templates/hospital_roster_general/1.0.1.json` from 1.0.0, adding `required_fields` to every question. Q-GOAL required=`[goal_summary, scope_org_unit]`; align Q-ROLES and Q-CYCLE with their question text; keep `expected_fields` unchanged. Verify with `uv run python -c "import json; d=json.load(open('templates/question_templates/hospital_roster_general/1.0.1.json', encoding='utf-8')); print(len(d['dimensions']))"`.
- [x] 1.2 Add `tests/unit/test_question_template.py` asserting every question has non-empty `required_fields`, `required_fields ⊆ expected_fields`, and Q-GOAL's required set is exactly the two asked fields. Verify with `uv run pytest tests/unit/test_question_template.py -q`.

## 2. Latest published template selection

- [x] 2.1 Update `ReferenceRepository.latest_template` to filter `status == 'PUBLISHED'`; update `SessionService.create` to prefer the latest published template, then fall back to `1.0.0`, then raise. Add an integration/unit test that a new session uses `1.0.1` while an existing `1.0.0` session stays unchanged. Verify with `uv run pytest tests/unit/test_session_service.py tests/integration/test_session_template_version.py -q` (create the integration test if absent).
- [x] 2.2 Seed template 1.0.1 locally with `uv run python -m roster_agent.config.seed --tenant-code pilot-hospital --template-code hospital_roster_general --template-version 1.0.1 --with-demo-users` and verify `SELECT version, status FROM question_template_versions WHERE template_code='hospital_roster_general' ORDER BY published_at` shows both 1.0.0 and 1.0.1 PUBLISHED.
- [x] 2.3 Update the README quick-start seed command and template references to 1.0.1, and verify the documented command runs as written.

## 3. Required/expected coverage and follow-up state

- [x] 3.1 Extend `QuestionPlanService.materialize` and `update_coverage` to persist/use `required_fields`, `missing_fields`, `follow_up_asks`, `partial`; fall back to `expected_fields` when old nodes lack required. Extend `QuestionNodeView`/`QuestionSelection` and `_view` with these fields. Verify with `uv run pytest tests/unit/test_question_planner.py tests/integration/test_us4_dialogue_control.py -q`.
- [x] 3.2 Update `QuestionPlanner.select_next` so ASKED nodes return ordered `missing_fields` and `is_follow_up`; add a service-level finalize for nodes that reached the 2-follow-up cap. Verify with `uv run pytest tests/unit/test_question_planner.py -q` and add cases for required-first ordering, follow-up selection, and cap finalize.
- [x] 3.3 Update `QuestionPlanService.mark_asked` to increment `follow_up_asks` only on ASKED re-asks, skip related nodes on follow-ups, and set `ENOUGH_INFO` + `partial` after the second follow-up. Wire `AgentOrchestrator._compose_and_send` to pass follow-up selections. Verify with unit tests covering first ask, 1st/2nd follow-up, cap, later completion clearing partial, and skip/defer.
- [x] 3.4 Update `tests/integration/test_us4_dialogue_control.py` to answer only required fields, assert a follow-up selection, and assert the plan advances after the cap. Verify with `uv run pytest tests/integration/test_us4_dialogue_control.py -q`.

## 4. Missing-field reply generation

- [x] 4.1 Add `missing_fields` to `AssistantReplyGenerationRequest`; build it in the orchestrator from `selection.missing_fields` with Field Catalog Chinese labels; render a “待补充字段（只问第一个）” block in `reply_context.py`. Verify with `uv run pytest tests/unit/test_assistant_reply_service.py -q`.
- [x] 4.2 Add `templates/prompts/assistant_reply/v1.2.0/` with the follow-up rules (ask only the first missing field, do not repeat the full question, one question mark, `used_question_id` unchanged). Update version assertions from v1.1.0 to v1.2.0 in prompt/reply tests and contract/integration tests. Verify with `uv run pytest tests/unit/test_assistant_reply_prompt.py tests/unit/test_reply_generator.py tests/contract/test_reply_audit.py tests/integration/test_reply_composition.py -q`.
- [x] 4.3 Update `ResponseComposer` so fallback replies target the first missing field instead of repeating the full question; add a focused unit test. Verify with `uv run pytest tests/unit/test_response_composer.py -q`.
- [x] 4.4 Add `reply_v1` eval cases for a targeted follow-up (LLM accepted) and a multi-question follow-up (fallback); update eval prompt version to v1.2.0. Verify with `uv run pytest tests/evals/test_reply_eval.py -q`.

## 5. Question plan API and UI

- [x] 5.1 Add `missing_fields` (code + Chinese label), `partial`, and `follow_up_asks` to `QuestionNodeDto` and the presenter; update frontend `QuestionNode` types and `QuestionPlanPanel` to show “待补充” and “部分收集”. Verify with `npm --prefix frontend run typecheck`, `npm --prefix frontend run lint`, and `npm --prefix frontend run test:unit`.
- [x] 5.2 Update the question-plan section in `docs/architecture.md` to document required/expected fields, follow-up cap, partial state, and latest-published template selection. Verify by reading the updated section against the delta specs.

## 6. Integration verification

- [x] 6.1 Run `uv run pytest tests/unit tests/evals -q`, then `uv run pytest tests/integration tests/contract -q` with PostgreSQL/Redis running; confirm no regressions.
- [x] 6.2 Restart API and workers; create a new 1.0.1 session and answer only Q-GOAL required fields. Confirm the first follow-up asks `effective_period`, the second asks `success_criteria`, then the node becomes `ENOUGH_INFO` with `partial=true` and the plan moves on. Confirm an old 1.0.0 session still loads and continues.
- [x] 6.3 Run `openspec validate question-plan-coverage --strict` and confirm it passes.

## Workflow follow-up

- Before applying: archive or sync `fix-reply-fallback` so `assistant-replies` includes the v1.1.0 behavior this change builds on.
- Archive this change after review and verification.
