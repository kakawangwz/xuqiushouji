# Tasks

## 1. Reply prompt v1.1.0

- [x] 1.1 Create `templates/prompts/assistant_reply/v1.1.0/` by copying `v1.0.0/output_schema.json` and writing `system.md` with these rules: only one question mark in `reply_text`; confirmation sentences are statements; compress a multi-interrogative main question into one question. Verify with `uv run python -c "from roster_agent.infrastructure.llm.prompt_manager import PromptManager; p=PromptManager().get('assistant_reply'); print(p.version); assert p.version == 'v1.1.0'"`.
- [x] 1.2 Update `tests/unit/test_assistant_reply_prompt.py` to expect `v1.1.0` and assert the new instructions mention one question mark, statement confirmation, and compression. Verify with `uv run pytest tests/unit/test_assistant_reply_prompt.py -q`.

## 2. Deterministic PRODUCT_HELP reply

- [x] 2.1 Add `PRODUCT_HELP_REPLY` and a `PRODUCT_HELP` branch to `ResponseComposer`; it must not include the selected question or Q-GOAL text. Verify with a focused unit test that calls `compose(intents={Intent.PRODUCT_HELP}, selection=...)` and asserts the product intro is returned without the planned question.
- [x] 2.2 In `AssistantReplyService`, short-circuit `PRODUCT_HELP` before any LLM call and report `source="PRODUCT_HELP"`. Add a unit test in `tests/unit/test_assistant_reply_service.py` asserting the generator is not called and the deterministic text is returned. Verify with `uv run pytest tests/unit/test_assistant_reply_service.py -q`.

## 3. Ask-state correctness

- [x] 3.1 Add `asked_question_id: str | None` to `AssistantReplyOutcome` and set it in `AssistantReplyService`: LLM success and template fallback with a main question set the id; `SAFETY`, `PRODUCT_HELP`, and `NONE` leave it `None`. Verify with unit tests in `tests/unit/test_assistant_reply_service.py`.
- [x] 3.2 In `AgentOrchestrator._compose_and_send`, call `mark_asked` only when `outcome.asked_question_id` is non-null. Add a test that a safety/product-help outcome leaves the node state unchanged and an LLM outcome marks the node `ASKED`. Verify with `uv run pytest tests/unit/test_agent_orchestrator_reply.py -q`.
- [x] 3.3 Update prompt-version assertions in `tests/contract/test_reply_audit.py`, `tests/integration/test_reply_composition.py`, and `tests/unit/test_reply_generator.py` to `v1.1.0` (or a `LIKE 'assistant_reply/%'` check). Verify with `uv run pytest tests/contract/test_reply_audit.py tests/integration/test_reply_composition.py tests/unit/test_reply_generator.py -q`.

## 4. Reply eval regression

- [x] 4.1 Extend `tests/evals/reply_v1/cases.json` with: a multi-interrogative selected question compressed into one question and accepted as `LLM`; a confirmation statement plus one question accepted as `LLM`; a multi-question reply still rejected as `REPLY_MULTIPLE_QUESTIONS`. Verify with `uv run pytest tests/evals/test_reply_eval.py -q`.
- [x] 4.2 Update eval fixtures/assertions in `tests/evals/test_reply_eval.py` for `v1.1.0` and the new cases. Verify the same command passes.
- [x] 4.3 Pass exact `allowed_values` / `allowed_requirement_display_nos` into the reply generation context and require verbatim copying in the prompt. Verify with `uv run pytest tests/unit/test_assistant_reply_service.py tests/unit/test_assistant_reply_prompt.py -q` and the live check that `source=LLM` has no `REPLY_UNGROUNDED_VALUE`.

## 5. Documentation

- [x] 5.1 Update the reply section in `docs/architecture.md` to document the one-question-mark rule, deterministic `PRODUCT_HELP` reply, and ask-state behavior. Verify by reading the updated section and confirming it matches the delta spec.

## 6. Integration verification

- [x] 6.1 Run `uv run pytest tests/unit tests/evals -q`, then `uv run pytest tests/integration tests/contract -q` with PostgreSQL/Redis running; confirm no regressions.
- [x] 6.2 Restart API and the session-drain/reports workers; send a Q-GOAL-like substantive message. Confirm `llm_calls` contains `assistant_reply/v1.1.0` and the Worker log shows `source=LLM` with no `REPLY_MULTIPLE_QUESTIONS`. Send “你是做什么的” and confirm the product intro is returned, Q-GOAL is not asked, and no requirement is created.
- [x] 6.3 Run `openspec validate fix-reply-fallback --strict` and confirm it passes.

## Workflow follow-up

- Archive the change after review and verification.
