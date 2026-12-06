# Tasks

## 1. Read-only backend read model

- [x] 1.1 Add read-only DTOs (message_id, current/history attempt, intents, dimensions, fields, ambiguities, risk flags, model/prompt metadata) in a new `intent_analysis_dto.py`; no corrections/feedback fields. Verify by importing the module and checking the field schema with a focused unit test.
- [x] 1.2 Implement `IntentInspectionService.get(principal, message_id)` using `MessageRepository`, `SessionRepository`, `AnalysisRepository` and `AuthorizationService`; select the latest succeeded attempt (or latest failed attempt), map fields with `format_field_value` and the Field Catalog. Verify with `uv run pytest tests/unit/test_intent_inspection_service.py -q`.
- [x] 1.3 Add `GET /messages/{message_id}/analysis`, register the router in `apps/api/main.py`, and wire the service in the container. Add contract tests for success, no-analysis, 404 and cross-tenant visibility. Verify with `uv run pytest tests/contract/test_intent_inspection.py -q`.

## 2. Frontend API and types

- [x] 2.1 Add `IntentAnalysisResponse`, attempt/field/ambiguity types and `api.getAnalysis(messageId)` to the frontend client/types. Verify `npm --prefix frontend run typecheck` passes.

## 3. Read-only intent panel

- [x] 3.1 Add `IntentPanel` (read-only) showing primary/secondary intents, dimensions, fields (label, display value, confidence, status, source span), ambiguities, risk flags and model/prompt metadata; handle loading, pending, no-analysis and failed states without substituting another message. Add component tests and verify with `npm --prefix frontend run test:unit -- --run`.
- [x] 3.2 Add an “本轮理解” tab to `WorkspacePage`, default to it, and compute `analysisMessageId = selectedMessageId ?? latestUserMessageId`; show historical/pinned indicator, “有新解析，回到最新” and “回到最新”; reset pin on session switch and clear pin on send (existing store behavior). Add tests for follow-latest, pin, return-latest and session reset. Verify `npm --prefix frontend run typecheck`, `npm --prefix frontend run lint`, and `npm --prefix frontend run test:unit -- --run`.

## 4. Documentation

- [x] 4.1 Update `docs/architecture.md` and `docs/api.md` to document the read-only `GET /messages/{id}/analysis` endpoint, panel selection behavior and read-only boundary. Verify by reading the updated sections against the delta spec.

## 5. Integration verification

- [x] 5.1 Run `uv run pytest tests/unit tests/evals -q`, then `uv run pytest tests/integration tests/contract -q` with PostgreSQL/Redis running; confirm no regressions.
- [x] 5.2 Restart API; open an existing session, click a user message, and verify the panel shows that message's intents/fields; send a new message and verify the panel follows the latest unless a historical message is pinned; confirm no write endpoints or correction/feedback UI are restored.
- [x] 5.3 Run `openspec validate restore-intent-panel --strict` and confirm it passes.

## Workflow follow-up

- Archive this change after review and verification.
