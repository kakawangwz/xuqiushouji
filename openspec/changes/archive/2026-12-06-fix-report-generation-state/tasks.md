# Tasks

## 1. Session transition fix

- [x] 1.1 Add `CLARIFYING --REPORT_GENERATED--> REPORT_READY` and `LISTENING --REPORT_GENERATED--> REPORT_READY` to `src/roster_agent/domain/session/policies.py`. Add a parametrized unit test covering all four active states; verify `uv run pytest tests/unit/test_session_policies.py -q`.

## 2. Report request failure visibility

- [x] 2.1 Add optional `error_code` to `ReportRequestResponse` and populate it from the persisted report request; add contract coverage for a failed request shape. Verify `uv run pytest tests/contract/test_reports.py -q`.
- [x] 2.2 Add frontend `error_code` to `ReportRequestResponse` types and update `ReportPanel` polling: `SUCCEEDED` shows success, `FAILED` shows the error code, timeout shows “报告仍在生成，请稍后刷新”; add a report-list refresh button. Add component tests and verify `npm --prefix frontend run test:unit -- --run`.

## 3. Report generation integration

- [x] 3.1 Add an integration test that moves a session to `CLARIFYING`, requests a STAGE report, and asserts the request is `SUCCEEDED`, a READY snapshot exists, session status is `REPORT_READY`, and Markdown is readable. Verify `uv run pytest tests/integration/test_us6_reports.py -q`.
- [x] 3.2 Add coverage that an existing `READY` report remains listable and its Markdown equals the snapshot content. Verify the same test file.

## 4. Documentation

- [x] 4.1 Update `docs/architecture.md`/`docs/api.md` to document report generation from CLARIFYING/LISTENING, `error_code` in report request responses, and failure/in-progress UI behavior. Verify by reading the updated sections against the delta spec.

## 5. Integration verification

- [x] 5.1 Run `uv run pytest tests/unit tests/evals -q`, then `uv run pytest tests/integration tests/contract -q` with PostgreSQL/Redis running; confirm no regressions.
- [x] 5.2 Restart API and the reports worker; take the failing CLARIFYING session (or create one), request a STAGE report, and verify list/preview/download; also force a failed request or inspect a prior failure to confirm the error code is visible.
- [x] 5.3 Run `openspec validate fix-report-generation-state --strict` and confirm it passes.

## Workflow follow-up

- Archive this change after review and verification.
