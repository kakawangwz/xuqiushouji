# Tasks

## 1. Redirect asked-state tracking

- [x] 1.1 In `AssistantReplyService`, for `REDIRECT_LLM` / `ASK_QUESTION_LLM` LLM success, set `asked_question_id` when the validated payload's `used_question_id` equals the planned question id; otherwise leave it null. Add unit tests for matching and null cases. Verify with `uv run pytest tests/unit/test_assistant_reply_service.py -q`.
- [x] 1.2 Add orchestrator coverage that a redirect outcome carrying `asked_question_id` marks the selected question `ASKED`, while a redirect without it does not. Verify with `uv run pytest tests/unit/test_agent_orchestrator_reply.py -q`.

## 2. Grounding natural paraphrase

- [x] 2.1 Remove the validator's “referenced value must appear verbatim in reply text” check while keeping allowed_values and `REQ-` whitelist checks. Add tests: allowed value with natural paraphrase passes; unknown value still falls back. Verify with `uv run pytest tests/unit/test_assistant_reply_validator.py -q`.
- [x] 2.2 Update any affected reply/eval expectations for natural grounded references. Verify with `uv run pytest tests/unit/test_assistant_reply_service.py tests/evals/test_reply_eval.py -q`.

## 3. Natural fallback wording

- [x] 3.1 Update `ResponseComposer` so the planned-question fallback uses the question text directly and does not prepend “我先确认一个问题：”; update/add tests. Verify with `uv run pytest tests/unit/test_response_composer.py -q`.
- [x] 3.2 Add a regression assertion that a forced substantive fallback contains no “我先确认一个问题”. Verify the same test file.

## 4. Guided interview integration

- [x] 4.1 Extend `tests/integration/test_guided_interview_flow.py` with a greeting redirect that declares Q-01-01, followed by one substantive answer; assert Q-01-01 becomes `ASKED`/`ENOUGH_INFO` and the next question is Q-01-02, not a repeat of Q-01-01. Verify with `uv run pytest tests/integration/test_guided_interview_flow.py -q`.
- [x] 4.2 Verify the first substantive reply is LLM-sourced (or correctly falls back without the mechanical prefix) and that no `REPLY_UNGROUNDED_VALUE` fallback occurs for a natural paraphrase. Verify the same test.

## 5. Documentation

- [x] 5.1 Update the reply/redirect sections in `docs/architecture.md` to document redirect asked-state tracking, natural grounded paraphrases, and direct fallback question text. Verify by reading the updated section against both delta specs.

## 6. Integration verification

- [x] 6.1 Run `uv run pytest tests/unit tests/evals -q`, then `uv run pytest tests/integration tests/contract -q` with PostgreSQL/Redis running; confirm no regressions.
- [x] 6.2 Restart API and session-drain Worker; replay 你好 → 第一次“手动排班，比较耗时间”：confirm the first answer advances to Q-01-02, and replies no longer always start with “我先确认一个问题”.
- [x] 6.3 Run `openspec validate fix-guided-answer-flow --strict` and confirm it passes.

## Workflow follow-up

- Archive this change after review and verification.
