# Tasks

## 1. Prompt and schema versions

- [x] 1.1 Create `templates/prompts/assistant_reply/v1.5.0/` by copying v1.4.0 and adding optional `asked_missing_field` to the output schema; prompt MUST require it when `missing_fields` is non-empty and allow natural paraphrases. Verify `uv run python -c "from roster_agent.infrastructure.llm.prompt_manager import PromptManager; p=PromptManager().get('assistant_reply'); print(p.version); assert p.version == 'v1.5.0'"`.
- [x] 1.2 Create `templates/prompts/redirect_reply/v1.1.0/` by copying v1.0.0; prompt MUST require redirect/explain replies to keep `referenced_values` empty and not cite business values. Verify with the same PromptManager check for `redirect_reply` and `v1.1.0`.
- [x] 1.3 Update `tests/unit/test_assistant_reply_prompt.py` and any redirect prompt tests for the new versions/schema; verify `uv run pytest tests/unit/test_assistant_reply_prompt.py -q`.

## 2. Validator natural-language support

- [x] 2.1 Extend `AssistantReplyValidator` allowed keys with `asked_missing_field`; for PLANNED + non-empty `missing_fields`, require it to equal the first missing field code and remove the exact label-in-text check. Add unit tests for natural paraphrase accepted, missing declaration rejected, wrong field rejected. Verify `uv run pytest tests/unit/test_assistant_reply_validator.py -q`.
- [x] 2.2 For `reply_mode in {REDIRECT, ASK_QUESTION}`, stop applying `referenced_values` grounding; keep DLP, forbidden status claims, `used_question_id` and safety checks. Add tests for greeting with invalid references accepted and forbidden state claims rejected. Verify the same test file.
- [x] 2.3 Update reply/eval payload builders to include `asked_missing_field` where missing fields exist; verify `uv run pytest tests/unit/test_assistant_reply_service.py tests/evals/test_reply_eval.py -q`.

## 3. Natural deterministic fallback

- [x] 3.1 Update `ResponseComposer` to remove “已记录 N 个维度信息” / “我记录了 N 个需求维度” from fallback text and use a natural acknowledgement. Verify with `uv run pytest tests/unit/test_response_composer.py -q`.
- [x] 3.2 Update the missing-field fallback to a natural sentence that does not expose raw `field_code`; add assertions for no “维度信息” and no field code. Verify the same test file.

## 4. Reply eval coverage

- [x] 4.1 Add eval cases for `你好` redirect (accepted as LLM without business references) and `人工排班很费时间` (natural follow-up + correct `asked_missing_field` accepted as LLM); update eval prompt version to v1.5.0. Verify `uv run pytest tests/evals/test_reply_eval.py -q`.
- [x] 4.2 Add eval cases for missing/wrong `asked_missing_field` fallback and redirect with forbidden status claim fallback. Verify the same test file.

## 5. Documentation

- [x] 5.1 Update the reply section in `docs/architecture.md` to document `asked_missing_field`, redirect grounding exemption, and natural fallback wording. Verify by reading the updated section against both delta specs.

## 6. Integration verification

- [x] 6.1 Run `uv run pytest tests/unit tests/evals -q`, then `uv run pytest tests/integration tests/contract -q` with PostgreSQL/Redis running; confirm no regressions.
- [x] 6.2 Restart API and the session-drain worker; replay `你好` and `我们现在是人工排班，很费时间`; confirm `reply.composed` shows `source=LLM` with no `REPLY_UNGROUNDED_VALUE` / `REPLY_MISSING_FIELD_MISMATCH`, and fallback (if forced) no longer says “维度信息” or raw field codes.
- [x] 6.3 Run `openspec validate fix-reply-naturalness --strict` and confirm it passes.

## Workflow follow-up

- Archive this change after review and verification.
