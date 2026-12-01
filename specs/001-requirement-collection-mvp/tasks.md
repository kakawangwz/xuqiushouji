# Tasks: 医院排班需求收集 Agent MVP（三栏工作台）

**Input**: Design documents from `/specs/001-requirement-collection-mvp/`

**Prerequisites**: [plan.md](./plan.md)（必需）、[spec.md](./spec.md)（用户故事）、[research.md](./research.md)、[data-model.md](./data-model.md)、[contracts/](./contracts/)、[quickstart.md](./quickstart.md)

**Tests**: 本项目宪章 VIII（NON-NEGOTIABLE）要求领域逻辑测试先行，因此包含测试任务；每个故事先写测试并确认失败，再实现。功能规格未单独要求 TDD，但项目治理要求优先于模板默认值。

**Organization**: 按用户故事分组，保证每个故事可独立实现与测试。US1/US2 为 P1，US3/US4/US5 为 P2，US6/US7 为 P3。

## Format: `[ID] [P?] [Story] Description`

- **[P]**: 可并行（不同文件、无未完成依赖）
- **[Story]**: 所属用户故事（US1–US7）；Setup/Foundational/Polish 不加故事标签
- 每个任务包含明确文件路径；实现任务的约束引用 `data-model.md` 的 `Entity.field`

## Path Conventions

采用 plan.md 的 Web application 布局：后端 `apps/` + `src/roster_agent/`，前端 `frontend/`，测试 `tests/`，迁移 `migrations/`，模板 `templates/`。

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: 初始化工程骨架、工具链、依赖与本地基础设施

- [x] T001 Create repository directory skeleton per plan.md in `apps/`, `src/roster_agent/`, `frontend/`, `templates/`, `migrations/`, `tests/`, `deploy/`, `docs/`
- [x] T002 Initialize Python 3.14 project with uv and pin dependencies in `pyproject.toml`, `uv.lock`, `README.md`
- [x] T003 [P] Initialize React + TypeScript + Vite + Ant Design + TanStack Query + Zustand in `frontend/package.json`, `frontend/vite.config.ts`, `frontend/src/main.tsx`
- [x] T004 [P] Configure Ruff, Pyright/mypy, and pre-commit hooks in `pyproject.toml`, `.ruff.toml`, `.pre-commit-config.yaml`
- [x] T005 [P] Configure frontend ESLint, strict TypeScript, Vitest, and Playwright in `frontend/eslint.config.js`, `frontend/tsconfig.json`, `frontend/playwright.config.ts`
- [x] T006 [P] Create Docker Compose for PostgreSQL 18 and Redis 8/7.4 plus `.env.example` in `deploy/compose/docker-compose.yml`, `.env.example`
- [x] T007 [P] Create CI workflow for lint, type-check, pytest, migration check, frontend build, and Playwright in `.github/workflows/ci.yml`
- [x] T008 [P] Configure structured logging and OpenTelemetry baseline with whitelist fields that exclude message text, tokens, prompts, and secrets in `src/roster_agent/infrastructure/observability/logging.py`, `src/roster_agent/infrastructure/observability/tracing.py`
- [x] T009 [P] Create pytest scaffolding and shared fixtures in `tests/conftest.py`, `tests/fixtures/`
- [x] T010 [P] Create documentation skeleton in `README.md`, `docs/architecture.md`, `docs/runbooks/`

**Checkpoint**: 工程可构建、可启动、CI 可运行空测试。

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: 所有用户故事共享的数据库、认证、隐私、队列、LLM 契约与前端壳层

**⚠️ CRITICAL**: 本阶段完成前不能开始任何用户故事。

### Database & Migrations

- [x] T011 Configure Alembic with env and async-free sync session in `alembic.ini`, `migrations/env.py`, `migrations/script.py.mako`
- [x] T012 Create Alembic migration 0001 for tenant/auth tables in `migrations/versions/0001_tenants_users_rbac.py` with constraints per `data-model.md` `tenants.code`, `tenants.status`, `tenants.timezone`, `users.external_issuer`, `users.external_subject`, `users.status`, `tenant_memberships.status`, `role_definitions.role_code`, `membership_role_assignments.role_code`, `membership_role_assignments.granted_by`, `membership_role_assignments.revoked_at`, `membership_scopes.scope_type`, `membership_scopes.scope_code`, `membership_scopes.valid_from`, `membership_scopes.valid_to`; restrict `app_runtime` to SELECT on global reference tables (`tenants`, `users`, `role_definitions`, `question_template_versions`); writes only through `app_migrator`/controlled seed
- [x] T013 Create Alembic migration 0002 for session/message/analysis tables in `migrations/versions/0002_session_message_analysis.py` with constraints per `data-model.md` `sessions.status`, `sessions.scenario_type`, `sessions.revision`, `sessions.question_plan_revision`, `sessions.next_input_seq`, `sessions.next_process_input_seq`, `sessions.next_message_order`, `sessions.next_event_seq`, `sessions.template_code`, `sessions.template_version`, `messages.input_seq`, `messages.message_order`, `messages.sender_type`, `messages.content_status`, `messages.content_redacted`, `messages.processing_status`, `messages.idempotency_key`, `message_analyses.attempt_no`, `message_analyses.analysis_status`, `message_analyses.schema_version`, `message_analyses.primary_intent`, `message_analyses.secondary_intents_json`, `message_analyses.proposal_json`, `message_analyses.prompt_version`, `message_analyses.prompt_hash`, `message_analyses.base_session_revision`, `extracted_fields.dimension_code`, `extracted_fields.field_code`, `extracted_fields.raw_text`, `extracted_fields.raw_value_json`, `extracted_fields.normalized_value_json`, `extracted_fields.value_type`, `extracted_fields.unit_code`, `extracted_fields.scope_json`, `extracted_fields.constraint_type`, `extracted_fields.confidence_level`, `extracted_fields.field_status`, `extracted_fields.source_start_utf16`, `extracted_fields.source_end_utf16`, `analysis_corrections.old_value_json`, `analysis_corrections.new_value_json`, `analysis_feedback.feedback_type`
- [x] T014 Create Alembic migration 0003 for requirement/evidence tables in `migrations/versions/0003_requirement_evidence.py` with constraints per `data-model.md` `requirements.display_no`, `requirements.requirement_type`, `requirements.dimension_code`, `requirements.status`, `requirements.authority_status`, `requirements.current_version`, `requirements.withdrawn_at`, `requirement_versions.version_no`, `requirement_versions.title`, `requirement_versions.description`, `requirement_versions.scope_json`, `requirement_versions.constraint_type`, `requirement_versions.priority`, `requirement_versions.priority_status`, `requirement_versions.content_snapshot_json`, `requirement_versions.change_type`, `requirement_versions.source_message_id`, `requirement_field_values.version_no`, `requirement_field_values.field_code`, `requirement_field_values.ordinal`, `requirement_field_values.raw_value_json`, `requirement_field_values.normalized_value_json`, `requirement_field_values.value_type`, `requirement_field_values.unit_code`, `requirement_field_values.scope_json`, `requirement_field_values.source_extracted_field_id`, `requirement_field_values.field_status`, `evidences.requirement_version_no`, `evidences.evidence_type`, `evidences.source_start_utf16`, `evidences.source_end_utf16`, `evidences.quote_redacted`, `requirement_confirmations.requirement_id`, `requirement_confirmations.version_no`, `requirement_confirmations.confirmed_by`, `requirement_confirmations.confirmation_method`, `requirement_status_history.from_status`, `requirement_status_history.to_status`, `requirement_status_history.reason_code`, `requirement_status_history.actor_type`, `authority_verifications.version_no`, `authority_verifications.verifier_role`, `authority_verifications.source_evidence_id`, `authority_verifications.effective_from`, `authority_verifications.effective_to`, `authority_verifications.verification_result`, `follow_ups.follow_up_type`, `follow_ups.responsible_role`, `follow_ups.owner_user_id`, `follow_ups.due_date`, `follow_ups.dependency_material`, `follow_ups.status`
- [x] T015 Create Alembic migration 0004 for template/conflict/job/report/audit tables in `migrations/versions/0004_template_conflict_jobs_reports_audit.py` with constraints per `data-model.md` `question_template_versions.template_code`, `question_template_versions.version`, `question_template_versions.content_json`, `question_template_versions.content_hash`, `question_template_versions.status`, `question_template_versions.published_at`, `session_question_nodes.question_id`, `session_question_nodes.dimension_code`, `session_question_nodes.status`, `session_question_nodes.priority`, `session_question_nodes.position`, `session_question_nodes.answer_coverage_json`, `conflicts.conflict_type`, `conflicts.impact_level`, `conflicts.detector_type`, `conflicts.status`, `conflicts.resolved_by`, `conflicts.resolved_at`, `conflict_requirements.requirement_version_no`, `conflict_requirements.status_before_conflict`, `conflict_requirements.evidence_id`, `processing_jobs.job_type`, `processing_jobs.status`, `processing_jobs.attempts`, `processing_jobs.max_attempts`, `processing_jobs.next_retry_at`, `processing_jobs.last_error_code`, `session_processing_leases.lease_until`, `session_processing_leases.fencing_token`, `outbox_events.aggregate_type`, `outbox_events.aggregate_id`, `outbox_events.event_type`, `outbox_events.payload_json`, `outbox_events.published_at`, `outbox_events.attempts`, `outbox_events.next_retry_at`, `session_events.event_seq`, `session_events.event_type`, `session_events.payload_json`, `report_requests.report_type`, `report_requests.requested_after_input_seq`, `report_requests.idempotency_key`, `report_requests.status`, `report_requests.report_snapshot_id`, `report_snapshots.report_type`, `report_snapshots.report_version`, `report_snapshots.snapshot_revision`, `report_snapshots.snapshot_json`, `report_snapshots.snapshot_hash`, `report_snapshots.content_md`, `report_snapshots.content_hash`, `report_snapshots.status`, `report_snapshots.generated_by`, `audit_events.action`, `audit_events.resource_type`, `audit_events.resource_id`, `audit_events.request_id`, `audit_events.result_status`, `audit_events.source_ip`, `audit_events.before_json_redacted`, `audit_events.after_json_redacted`, `deletion_requests.status`, `deletion_requests.resource_type`, `deletion_requests.resource_ids_json`, `deletion_requests.idempotency_key`, `deletion_requests.approved_by`, `deletion_requests.rejection_reason`, `deletion_requests.rejected_by`, `deletion_requests.rejected_at`, `deletion_requests.executed_by`, `deletion_requests.result_json`, `llm_calls.provider`, `llm_calls.model`, `llm_calls.prompt_version`, `llm_calls.prompt_hash`, `llm_calls.schema_version`, `llm_calls.input_tokens`, `llm_calls.output_tokens`, `llm_calls.latency_ms`, `llm_calls.status`, `llm_calls.error_code`
- [x] T016 Create RLS policies and composite tenant foreign keys migration in `migrations/versions/0005_rls_policies.py` for every tenant-owned table in `data-model.md` §3; use `SET LOCAL app.tenant_id`; for global reference tables revoke INSERT/UPDATE/DELETE from `app_runtime`, grant SELECT, and record seed/admin changes in `audit_events`
- [x] T017 Implement SQLAlchemy base, naming conventions, and per-request/per-task session factory in `src/roster_agent/infrastructure/db/base.py`, `src/roster_agent/infrastructure/db/session_factory.py`
- [x] T018 [P] Implement tenant/auth ORM models in `src/roster_agent/infrastructure/db/models/tenant.py` per `data-model.md` tenant/users/role tables
- [x] T019 [P] Implement session/message/analysis ORM models in `src/roster_agent/infrastructure/db/models/session.py`, `message.py`, `analysis.py` per `data-model.md` §3.2
- [x] T020 [P] Implement requirement/evidence ORM models in `src/roster_agent/infrastructure/db/models/requirement.py`, `evidence.py` per `data-model.md` §3.3
- [x] T021 [P] Implement template/conflict/job/report/audit ORM models in `src/roster_agent/infrastructure/db/models/question_plan.py`, `conflict.py`, `job.py`, `report.py`, `audit.py` per `data-model.md` §3.4–§3.5
- [x] T022 Implement domain enums and state transition tables in `src/roster_agent/domain/enums.py`, `src/roster_agent/domain/requirement/transitions.py`, `src/roster_agent/domain/session/policies.py` per `data-model.md` §4–§5
- [x] T023 Implement typed settings and environment validation in `src/roster_agent/config/settings.py`, `src/roster_agent/config/__init__.py`

### Auth, Privacy, Audit & Runtime Primitives

- [x] T024 Implement API error envelope, request ID middleware, and exception handlers in `apps/api/main.py`, `apps/api/dependencies.py`, `src/roster_agent/application/dto/errors.py`
- [x] T025 Implement OIDC/local auth and RBAC membership/role/scope loading in `src/roster_agent/infrastructure/auth/`, `apps/api/routers/auth.py`
- [x] T026 Implement resource-level authorization service in `src/roster_agent/application/services/authorization.py`
- [x] T027 Implement PrivacyGuard/DLP scanning, redaction before persistence/model calls, and employee privacy minimization (no diagnosis/private reasons) in `src/roster_agent/infrastructure/privacy/dlp.py`, `src/roster_agent/domain/privacy/policies.py` per FR-035/SC-013 and `data-model.md` `messages.content_redacted`, `messages.content_status`
- [x] T028 Implement AuditService with `result_status`, optional `source_ip`, and redacted before/after payloads in `src/roster_agent/infrastructure/audit/audit_service.py` per `data-model.md` `audit_events.result_status`, `audit_events.source_ip`
- [x] T029 Configure Celery app with `session-drain`, `reports`, `outbox` queues in `apps/worker/celery_app.py`
- [x] T030 Implement Outbox publisher with `FOR UPDATE SKIP LOCKED` in `apps/worker/tasks/publish_outbox.py`
- [x] T031 Implement Session lease/fencing primitives and drain task skeleton in `src/roster_agent/application/services/session_lease.py`, `apps/worker/tasks/drain_session.py`
- [x] T032 Implement LLMProvider protocol and deterministic Mock provider in `src/roster_agent/infrastructure/llm/base.py`, `src/roster_agent/infrastructure/llm/providers/mock.py`
- [x] T033 Implement PromptManager with prompt code/version/hash and schema binding in `src/roster_agent/infrastructure/llm/prompt_manager.py`, `templates/prompts/`
- [x] T034 Implement strict Pydantic AnalysisProposal models and validators in `src/roster_agent/application/dto/analysis_proposal.py` matching `contracts/analysis-proposal.schema.json` per `data-model.md` `message_analyses.primary_intent`, `message_analyses.secondary_intents_json`, `message_analyses.proposal_json`
- [x] T035 Create Field Catalog V1.0 and 17-dimension dictionary baseline in `src/roster_agent/domain/catalog.py`, `templates/dictionaries/field_catalog.json`; mark SC-005 critical fields with `critical: true`
- [x] T036 Create `hospital_roster_general` template V1 seed with 17 dimensions and question nodes in `templates/question_templates/hospital_roster_general/1.0.0.json`, `src/roster_agent/config/seed.py` per `data-model.md` `question_template_versions.template_code`, `question_template_versions.version`, `question_template_versions.content_json`; seed through controlled seed/migration role, keep `app_runtime` read-only, and record `published_by`/`content_hash`
- [x] T037 Implement session event append, SSE notifier, and replay service in `src/roster_agent/application/services/event_service.py`, `src/roster_agent/infrastructure/queue/notifier.py`, `apps/api/routers/events.py`
- [x] T038 [P] Implement frontend app shell, router, and typed REST client in `frontend/src/app/`, `frontend/src/shared/api/client.ts`
- [x] T039 [P] Implement frontend SSE client with `Last-Event-ID` and query invalidation in `frontend/src/shared/api/sse.ts`
- [x] T040 [P] Implement test fixtures for real PostgreSQL/Redis and Mock Provider in `tests/conftest.py`, `tests/fixtures/db.py`, `tests/fixtures/llm.py`
- [x] T041 Implement health/readiness endpoints and startup checks in `apps/api/routers/health.py`, `apps/api/main.py`
- [x] T042 Implement migration/RLS conformance test skeleton in `tests/integration/test_migrations.py`, `tests/integration/test_rls.py`
- [x] T043 Implement base repository patterns and pagination helpers in `src/roster_agent/infrastructure/db/repositories/base.py`

**Checkpoint**: 数据库、认证、DLP、队列、LLM 契约、模板种子与前端壳层就绪；用户故事可开始。

---

## Phase 3: User Story 1 - 对话形成可追溯的需求事项 (Priority: P1) 🎯 MVP

**Goal**: 用户创建会话并发送自然语言消息，系统逐轮识别需求，形成带类型、处理状态、来源证据与更新时间的需求卡。

**Independent Test**: 创建会话，发送一条含多个维度信息的消息，验证左侧至少出现一条需求事项，且每条事项包含类型、处理状态、来源片段与更新时间。

### Tests for User Story 1

> 先写测试并确认失败，再实现。

- [x] T044 [P] [US1] Contract tests for session/message/analysis/requirement endpoints in `tests/contract/test_sessions_messages.py`
- [x] T045 [P] [US1] Integration test for multi-intent message producing requirements and evidence in `tests/integration/test_us1_requirement_capture.py`
- [x] T046 [P] [US1] Unit tests for AnalysisProposal validation, normalization, and DomainCommand resolution in `tests/unit/test_analysis_pipeline.py`
- [x] T047 [P] [US1] Playwright E2E for create session, send message, and view requirement card in `tests/e2e/test_us1_capture.spec.ts`

### Implementation for User Story 1

- [x] T048 [US1] Implement Session entity and creation policy in `src/roster_agent/domain/session/entities.py`, `src/roster_agent/domain/session/policies.py` per `data-model.md` `sessions.status`, `sessions.scenario_type`
- [x] T049 [US1] Implement Message, Analysis, and ExtractedField entities in `src/roster_agent/domain/message/entities.py`, `src/roster_agent/domain/message/enums.py` per `data-model.md` `messages.processing_status`, `extracted_fields.field_status`
- [x] T050 [US1] Implement Requirement and Evidence entities in `src/roster_agent/domain/requirement/entities.py`, `src/roster_agent/domain/evidence/entities.py` per `data-model.md` `requirements.status`, `evidences.evidence_type`
- [x] T051 [P] [US1] Implement Session/Message/Analysis repositories in `src/roster_agent/infrastructure/db/repositories/session_repository.py`, `message_repository.py`, `analysis_repository.py`
- [x] T052 [P] [US1] Implement Requirement/Evidence repositories in `src/roster_agent/infrastructure/db/repositories/requirement_repository.py`, `evidence_repository.py`
- [x] T053 [US1] Implement SessionService create/list/detail with scenario params in `src/roster_agent/application/services/session_service.py`
- [x] T054 [US1] Implement MessageService receive transaction with session lock, `input_seq`, `message_order`, idempotency key, and Outbox in `src/roster_agent/application/services/message_service.py`
- [x] T055 [US1] Implement SessionContextLoader with 10–20 recent turns, confirmed-requirement priority, and relevant ledger summary; summaries cannot become evidence in `src/roster_agent/application/services/context_builder.py`
- [x] T056 [US1] Implement IntentFieldAnalyzer and LLM provider call orchestration in `src/roster_agent/application/services/intent_field_analyzer.py`
- [x] T057 [US1] Implement SchemaValidator, Normalizer, and ActionResolver in `src/roster_agent/application/services/analysis_pipeline.py`, `src/roster_agent/application/services/normalizer.py`; preserve low-confidence/ambiguous fields as `TO_CONFIRM`/`TO_CLARIFY` and never auto-confirm per FR-010
- [x] T058 [US1] Implement RequirementService create/update-draft with requirement type/dimension assignment and version append in `src/roster_agent/application/services/requirement_service.py` per `data-model.md` `requirements.requirement_type`, `requirements.dimension_code`, `requirement_versions.version_no`, `requirement_versions.priority_status`, `requirement_field_values.field_code`; AI-proposed priority defaults to `AI_SUGGESTED`
- [x] T059 [US1] Implement EvidenceService for message spans and AI suggestions in `src/roster_agent/application/services/evidence_service.py` per `data-model.md` `evidences.source_start_utf16`, `evidences.source_end_utf16`
- [x] T060 [US1] Implement AgentOrchestrator pipeline with retry/FAILED_FINAL handling and no half-written requirements, including OFF_TOPIC, OUT_OF_SCOPE, SENSITIVE_PRIVACY, and product-help handling in `src/roster_agent/application/services/agent_orchestrator.py`
- [x] T061 [P] [US1] Implement REST endpoints for sessions, messages, analyses, and requirement list/detail in `apps/api/routers/sessions.py`, `messages.py`, `analyses.py`, `requirements.py` per `contracts/rest-api.md`
- [x] T062 [P] [US1] Implement `message.accepted`, `message.processing`, `analysis.completed`, `requirement.created`, `requirement.updated` events and replay in `src/roster_agent/application/services/event_service.py`, `apps/api/routers/events.py`
- [x] T063 [US1] Implement frontend three-column workspace, session creation, and conversation input in `frontend/src/features/sessions/`, `frontend/src/features/conversation/`
- [x] T064 [US1] Implement frontend requirement list with type/status/authority_status/dimension/source/updated filters in `frontend/src/features/requirements/RequirementList.tsx`, `RequirementCard.tsx`
- [x] T065 [US1] Implement AnalysisPanel shell and latest-message intent/dimension/source summary (full panel in T090) in `frontend/src/features/analysis/AnalysisPanel.tsx`
- [x] T066 [US1] Implement frontend message send status and retry/skip UI in `frontend/src/features/conversation/MessageComposer.tsx`, `MessageStatus.tsx`
- [x] T067 [US1] Implement frontend priority badge that shows `AI_SUGGESTED` as a suggestion and requirement type/status badges in `frontend/src/features/requirements/PriorityBadge.tsx`, `TypeStatusBadges.tsx` per `data-model.md` `requirement_versions.priority_status`, `requirements.status`, `requirements.requirement_type`

**Checkpoint**: US1 可独立演示：创建会话 → 发送多维度消息 → 左侧出现可追溯需求卡 → 右侧显示基础解析。

---

## Phase 4: User Story 2 - 确认、纠正与撤回需求 (Priority: P1)

**Goal**: 用户可查看、纠正、确认、撤回需求；确认、修改前后值与操作者全部留痕；确认不改变制度核验状态。

**Independent Test**: 对一条待确认需求依次执行纠正、确认、撤回，验证状态、版本、证据与变更历史均可查询；制度类需求的 `authority_status` 保持 `TO_VERIFY`。

### Tests for User Story 2

- [x] T068 [P] [US2] Contract tests for requirement PATCH/confirm/withdraw/status/versions/corrections in `tests/contract/test_requirement_actions.py`
- [x] T069 [P] [US2] Integration test for correct → confirm → withdraw and authority status unchanged in `tests/integration/test_us2_confirmation.py`
- [x] T070 [P] [US2] Unit tests for Requirement state transitions including DEFERRED/SKIPPED/NOT_APPLICABLE and version-bound confirmation in `tests/unit/test_requirement_state_machine.py`
- [x] T071 [P] [US2] Playwright E2E for edit, confirm, withdraw, and version history in `tests/e2e/test_us2_confirm.spec.ts`

### Implementation for User Story 2

- [x] T072 [US2] Implement RequirementService update/confirm/withdraw/status-command (DEFERRED/SKIPPED/NOT_APPLICABLE/TO_CLARIFY/FOLLOW_UP with reason) with `expected_version` and 409 handling in `src/roster_agent/application/services/requirement_service.py` per `data-model.md` `requirements.current_version`, `requirement_confirmations.requirement_id`, `requirement_confirmations.version_no`, `requirement_status_history.reason_code`, `requirement_versions.priority_status`; user/project-lead priority confirmation updates `priority_status`
- [x] T073 [US2] Implement confirmation event, status history, version history, and audit writes in `src/roster_agent/application/services/requirement_service.py`, `src/roster_agent/infrastructure/audit/audit_service.py` per `data-model.md` `requirement_status_history.from_status`, `requirement_status_history.to_status`
- [x] T074 [US2] Implement authority status policy for policy-related vs non-policy requirements in `src/roster_agent/domain/requirement/policies.py` per `data-model.md` `requirements.authority_status`
- [x] T075 [US2] Implement AnalysisCorrectionService and explicit apply-to-requirement flow in `src/roster_agent/application/services/analysis_correction_service.py` per `data-model.md` `analysis_corrections.old_value_json`, `analysis_corrections.new_value_json`
- [x] T076 [P] [US2] Implement REST endpoints for PATCH/confirm/withdraw/status/versions/corrections in `apps/api/routers/requirements.py`, `apps/api/routers/analyses.py` per `contracts/rest-api.md`
- [x] T077 [P] [US2] Implement `requirement.updated`, `requirement.confirmed`, `analysis.corrected` events in `src/roster_agent/application/services/event_service.py`
- [x] T078 [US2] Implement authority verification service and endpoint with text-reference-only source in `src/roster_agent/application/services/authority_service.py`, `apps/api/routers/requirements.py` per `data-model.md` `authority_verifications.verifier_role`, `authority_verifications.source_evidence_id`, `authority_verifications.verification_result`
- [x] T079 [US2] Implement frontend requirement detail, edit, confirm, withdraw, skip/defer/not-applicable actions in `frontend/src/features/requirements/RequirementDetail.tsx`
- [x] T080 [US2] Implement frontend version history and evidence chain view in `frontend/src/features/requirements/VersionHistory.tsx`, `EvidenceChain.tsx`
- [x] T081 [US2] Implement frontend field correction form and 409 re-check flow in `frontend/src/features/analysis/FieldCorrectionForm.tsx`
- [x] T082 [US2] Implement frontend authority status badge and `TO_VERIFY` display in `frontend/src/features/requirements/AuthorityStatusBadge.tsx`
- [x] T083 [US2] Implement frontend confirmation method/note and audit-visible change list in `frontend/src/features/requirements/ConfirmDialog.tsx`, `ChangeHistory.tsx`

**Checkpoint**: US2 可独立验证：纠正、确认、撤回、版本链、证据链；确认后制度核验状态不变。

---

## Phase 5: User Story 3 - 理解过程可视化 (Priority: P2)

**Goal**: 右侧“本轮意图理解”逐轮展示主/附加意图、维度、字段、歧义、风险与下一步动作，并与左侧需求卡、中间消息联动。

**Independent Test**: 发送一条消息后，右侧展示该消息的意图、字段、歧义、风险标记与下一步动作；点击左侧需求卡可定位来源消息并显示相关解析。

### Tests for User Story 3

- [x] T084 [P] [US3] Contract tests for analysis read/history/feedback in `tests/contract/test_analysis_read.py`
- [x] T085 [P] [US3] Integration test for analysis DTO completeness (intents, fields, ambiguities, risks, next action) in `tests/integration/test_us3_analysis_panel.py`
- [x] T086 [P] [US3] Playwright E2E for right panel and three-panel linking in `tests/e2e/test_us3_panel.spec.ts`

### Implementation for User Story 3

- [x] T087 [US3] Implement AnalysisQueryService and DTO with current/history analysis in `src/roster_agent/application/services/analysis_query_service.py`, `src/roster_agent/application/dto/analysis_dto.py`
- [x] T088 [US3] Implement GET `/messages/{message_id}/analysis` with current attempt and history in `apps/api/routers/analyses.py` per `contracts/rest-api.md`
- [x] T089 [US3] Implement analysis feedback endpoint (MARKED_CORRECT/IGNORED/NEEDS_REVIEW) in `apps/api/routers/analyses.py`, `src/roster_agent/application/services/analysis_feedback_service.py`
- [x] T090 [US3] Implement full right panel with intent, operation type, confidence, associated requirement, dimensions, fields, ambiguities, risks, and next action in `frontend/src/features/analysis/AnalysisPanel.tsx`, `FieldProposalList.tsx` (builds on T065; do not duplicate the basic panel; depends on T065)
- [x] T091 [US3] Implement source span highlighting and jump-to-message in `frontend/src/features/conversation/SourceHighlight.tsx`, `frontend/src/features/analysis/SourceLink.tsx`
- [x] T092 [US3] Implement workspace selection state (selected message/requirement/panel) in `frontend/src/shared/state/workspaceStore.ts`
- [x] T093 [US3] Implement SSE `analysis.completed` / `analysis.corrected` invalidation in `frontend/src/shared/api/sse.ts`
- [x] T094 [US3] Implement left-right linkage on requirement card selection and message history switch in `frontend/src/features/analysis/`, `frontend/src/features/requirements/`
- [x] T095 [US3] Implement panel empty/loading/error states in `frontend/src/features/analysis/AnalysisPanelState.tsx`

**Checkpoint**: US3 可独立验证：右侧理解过程完整、可定位来源、可与左侧联动。

---

## Phase 6: User Story 4 - 动态提问与对话控制 (Priority: P2)

**Goal**: 按 17 维度框架动态选择下一问，每轮一个主要问题；支持跳过、延后、重排、暂停、恢复、静默倾听与结束。

**Independent Test**: 同一会话中下一问随已补全维度变化、每轮只有一个主要问题；跳过/延后/暂停/恢复/静默按预期生效。

### Tests for User Story 4

- [x] T096 [P] [US4] Unit tests for QuestionPlanner filters, dependencies, scoring, and one-main-question rule in `tests/unit/test_question_planner.py`
- [x] T097 [P] [US4] Contract tests for question plan GET/PATCH and session controls in `tests/contract/test_question_plan_controls.py`
- [x] T098 [P] [US4] Integration test for dynamic next question, skip, defer, pause, resume, and listening in `tests/integration/test_us4_dialogue_control.py`
- [x] T099 [P] [US4] Playwright E2E for dialogue controls in `tests/e2e/test_us4_controls.spec.ts`

### Implementation for User Story 4

- [x] T100 [US4] Implement QuestionPlanner domain service with filters, dependency checks, configurable score, and no repeated asking of skipped/deferred questions in `src/roster_agent/domain/question_plan/planner.py` per `data-model.md` `session_question_nodes.status`, `session_question_nodes.priority`
- [x] T101 [US4] Implement QuestionPlanService to materialize template nodes and track coverage in `src/roster_agent/application/services/question_plan_service.py` per `data-model.md` `session_question_nodes.answer_coverage_json`
- [x] T102 [US4] Implement question plan GET/PATCH endpoints for SKIP/DEFER/REORDER/REOPEN in `apps/api/routers/question_plans.py` per `contracts/rest-api.md`
- [x] T103 [US4] Implement session controls LISTEN/PAUSE/RESUME/REVIEW/CLOSE in `apps/api/routers/sessions.py`, `src/roster_agent/application/services/session_service.py`
- [x] T104 [US4] Implement ResponseComposer one main question plus max two related small questions in `src/roster_agent/application/services/response_composer.py`
- [x] T105 [US4] Implement LISTENING behavior (parse but no auto follow-up) in `src/roster_agent/application/services/agent_orchestrator.py`
- [x] T106 [US4] Implement session state transition guards and `question_plan_revision` increments in `src/roster_agent/domain/session/policies.py`, `src/roster_agent/application/services/session_service.py` per `data-model.md` `sessions.question_plan_revision`
- [x] T107 [US4] Implement `question_plan.updated`, `session.state_changed`, `agent.message.completed` events in `src/roster_agent/application/services/event_service.py`
- [x] T108 [US4] Implement frontend question plan panel and dialogue controls in `frontend/src/features/conversation/QuestionPlanPanel.tsx`, `DialogueControls.tsx`
- [x] T109 [US4] Implement frontend LISTENING/PAUSED/CLOSED banners and input behavior in `frontend/src/features/conversation/SessionStateBanner.tsx`
- [x] T110 [US4] Implement frontend skip/defer/reorder actions with optimistic invalidation in `frontend/src/features/conversation/QuestionPlanPanel.tsx`
- [x] T111 [US4] Implement frontend resume/close confirmation dialogs in `frontend/src/features/conversation/SessionControlDialogs.tsx`

**Checkpoint**: US4 可独立验证：下一问动态变化、控制命令生效、静默倾听不自动追问。

---

## Phase 7: User Story 5 - 冲突与待跟进管理 (Priority: P2)

**Goal**: 识别需求冲突与需要外部确认的事项，形成冲突记录/待跟进项，并在需求清单与报告中展示；冲突解决留痕。

**Independent Test**: 构造两条互斥规则，验证冲突被识别、展示双方与影响等级并产生待决策问题；构造缺乏制度依据的规则，验证产生待跟进项。

### Tests for User Story 5

- [x] T112 [P] [US5] Create the frozen high-risk conflict fixture set (value, timing, role, hard/soft, cross-scope, continuous night/rest) in `tests/fixtures/conflicts/high_risk_v1/` and unit tests for deterministic conflict rules in `tests/unit/test_conflict_rules.py` per SC-006
- [x] T113 [P] [US5] Integration test for conflict create/resolve and follow-up creation in `tests/integration/test_us5_conflicts.py`
- [x] T114 [P] [US5] Contract tests for conflicts list/resolve in `tests/contract/test_conflicts.py`（已由 `tests/contract/test_conflicts_follow_ups.py` 覆盖，含 follow-ups）
- [x] T115 [P] [US5] Playwright E2E for conflict card and resolution in `tests/e2e/test_us5_conflicts.spec.ts`

### Implementation for User Story 5

- [x] T116 [US5] Implement ConflictService deterministic detection and version-scoped rule matching in `src/roster_agent/application/services/conflict_service.py` per `data-model.md` `conflicts.conflict_type`, `conflicts.detector_type`
- [x] T117 [US5] Implement semantic conflict candidate adapter that only creates review candidates in `src/roster_agent/application/services/conflict_semantic.py`
- [x] T118 [US5] Implement Conflict/ConflictRequirement repositories preserving both versions and evidence in `src/roster_agent/infrastructure/db/repositories/conflict_repository.py` per `data-model.md` `conflict_requirements.requirement_version_no`, `conflict_requirements.status_before_conflict`
- [x] T119 [US5] Implement FollowUpService for missing authority source/external confirmation in `src/roster_agent/application/services/follow_up_service.py` per `data-model.md` `follow_ups.follow_up_type`, `follow_ups.responsible_role`, `follow_ups.dependency_material`, `follow_ups.status`
- [x] T120 [US5] Implement conflicts list/resolve and follow-up list/update endpoints in `apps/api/routers/conflicts.py`, `apps/api/routers/follow_ups.py` per `contracts/rest-api.md`
- [x] T121 [US5] Integrate conflict-driven clarification question into QuestionPlanner in `src/roster_agent/domain/question_plan/planner.py`
- [x] T122 [US5] Implement `conflict.created/updated/resolved` events in `src/roster_agent/application/services/event_service.py`
- [x] T123 [US5] Implement frontend conflict list/cards with impact level in `frontend/src/features/conflicts/ConflictList.tsx`
- [x] T124 [US5] Implement frontend conflict resolution form with expected versions in `frontend/src/features/conflicts/ConflictDetail.tsx`
- [x] T125 [US5] Implement frontend follow-up list and status updates in `frontend/src/features/conflicts/FollowUpList.tsx`
- [x] T126 [US5] Implement frontend conflict/follow-up filters and requirement linkage in `frontend/src/features/conflicts/ConflictFilters.tsx`

**Checkpoint**: US5 可独立验证：互斥规则生成冲突、冲突解决留痕、待跟进项生成并展示。

---

## Phase 8: User Story 6 - 快照报告与交付 (Priority: P3)

**Goal**: 生成阶段/最终/变更报告，基于不可变需求快照，按处理状态分类，包含证据与制度核验状态，可预览与复制。

**Independent Test**: 在需求未全部完成时生成阶段报告，继续对话后查看原报告内容不变；新报告产生新版本并显示生成时间。

### Tests for User Story 6

- [x] T127 [P] [US6] Unit tests for snapshot builder, hashes, and Markdown content in `tests/unit/test_report_snapshot.py`
- [x] T128 [P] [US6] Integration test for report immutability, input barrier, and versioning in `tests/integration/test_us6_reports.py`
- [x] T129 [P] [US6] Contract tests for report create/get/markdown in `tests/contract/test_reports.py`
- [x] T130 [P] [US6] Playwright E2E for report preview, copy, and version list in `tests/e2e/test_us6_report.spec.ts`

### Implementation for User Story 6

- [x] T131 [US6] Implement ReportService snapshot transaction with `REPEATABLE READ` and `snapshot_revision` in `src/roster_agent/application/services/report_service.py` per `data-model.md` `report_snapshots.snapshot_revision`, `report_snapshots.snapshot_hash`
- [x] T132 [US6] Implement ReportBuilder for STAGE/FINAL/CHANGE Markdown without LLM facts in `src/roster_agent/domain/report/builder.py`, `templates/reports/report.md.j2` per `data-model.md` `report_snapshots.content_md`, `report_snapshots.content_hash`
- [x] T133 [US6] Implement report worker with input barrier and `FAILED_FINAL`/unprocessed input listing in `apps/worker/tasks/generate_report.py` per `data-model.md` `report_requests.requested_after_input_seq`
- [x] T134 [US6] Implement report create/get/markdown endpoints in `apps/api/routers/reports.py` per `contracts/rest-api.md`
- [x] T135 [US6] Implement unresolved-item checks and distinguish report-ready from collection-complete in `src/roster_agent/application/services/report_service.py`
- [x] T136 [US6] Implement `report.ready` event in `src/roster_agent/application/services/event_service.py`
- [x] T137 [US6] Implement frontend report panel with preview and copy Markdown in `frontend/src/features/reports/ReportPanel.tsx`
- [x] T138 [US6] Implement frontend report version list and generated-at metadata in `frontend/src/features/reports/ReportVersionList.tsx`
- [x] T139 [US6] Implement frontend final-report unresolved warning and generation flow in `frontend/src/features/reports/FinalReportDialog.tsx`

**Checkpoint**: US6 可独立验证：报告按状态分类、证据/核验可见、快照不可变、版本递增。

---

## Phase 9: User Story 7 - 场景参数与会话恢复 (Priority: P3)

**Goal**: 用户以新建/替换/局部优化场景参数开始会话，并从历史恢复；恢复后消息、需求、状态、证据与报告版本一致，未授权访问被拒绝。

**Independent Test**: 以不同场景参数创建会话并在中断后恢复，验证提问范围与恢复前后的一致性；同租户未授权用户访问被拒绝。

### Tests for User Story 7

- [x] T140 [P] [US7] Contract tests for session list/history and scenario parameters in `tests/contract/test_session_history.py`
- [x] T141 [P] [US7] Integration test for scenario scoping and resume consistency in `tests/integration/test_us7_resume.py`
- [x] T142 [P] [US7] Security test for unauthorized session access and tenant isolation in `tests/security/test_session_authz.py`
- [x] T143 [P] [US7] Playwright E2E for scenario selection and resume in `tests/e2e/test_us7_resume.spec.ts`

### Implementation for User Story 7

- [x] T144 [US7] Implement scenario parameter handling, initial dimension scoping, and range-change recalculation of affected question nodes in `src/roster_agent/application/services/session_service.py`, `src/roster_agent/application/services/question_plan_service.py` per `data-model.md` `sessions.scenario_type` and FR-026
- [x] T145 [US7] Implement session list/history with resource-level authorization in `apps/api/routers/sessions.py`, `src/roster_agent/application/services/session_service.py` per `contracts/rest-api.md`
- [x] T146 [US7] Implement session restore DTO with messages, requirements, question plan, and latest report version in `src/roster_agent/application/dto/session_restore.py`
- [x] T147 [US7] Implement resume consistency checks for message order, unprocessed messages, revisions, evidence, and report version in `src/roster_agent/application/services/session_service.py`
- [x] T148 [US7] Implement frontend scenario selector (NEW_SYSTEM/REPLACE_LEGACY/LOCAL_OPTIMIZATION) in `frontend/src/features/sessions/ScenarioSelector.tsx`
- [x] T149 [US7] Implement frontend session list/history with status and last updated in `frontend/src/features/sessions/SessionList.tsx`
- [x] T150 [US7] Implement frontend resume hydration and read-only closed-session state in `frontend/src/features/sessions/useSessionRestore.ts`, `SessionStateBanner.tsx`
- [x] T151 [US7] Implement frontend unauthorized/expired session handling in `frontend/src/features/sessions/SessionAccessError.tsx`

**Checkpoint**: US7 可独立验证：场景参数收窄提问、恢复一致、未授权访问拒绝。

---

## Phase 10: Polish & Cross-Cutting Concerns

**Purpose**: 跨故事的性能、安全、可观测性、合规与最终验收

- [x] T152 [P] Create Locust performance test for 100 active sessions and queue backlog using the SC-009 load model (20 recent turns + ledger summary ≤12k input tokens; single message ≤2,000 chars) in `tests/performance/locustfile.py` per SC-009
- [x] T153 [P] Create and annotate the frozen DLP sample set for SC-013 in `tests/security/fixtures/dlp_frozen_v1/` (prohibited/redactable categories, expected outcomes, false-negative/false-positive cases, no real patient data, pinned DLP rule-set version) and add security test matrix for tenant override, DLP, Prompt Injection, and role escalation in `tests/security/` per SC-013
- [x] T154 [P] Add metrics and trace attributes for API, Worker/Lease, LLM, SSE, DB, and business quality in `src/roster_agent/infrastructure/observability/metrics.py`
- [x] T155 [P] Create backup/restore and RPO/RTO runbook in `docs/runbooks/backup_restore.md`
- [x] T156 [P] Complete RLS/composite-FK/migration conformance tests in `tests/integration/test_rls.py`, `tests/integration/test_migrations.py`
- [x] T157 [P] Create frozen LLM evaluation suite and regression runner in `tests/evals/`, `tests/evals/frozen_v1/` using the SC-005 critical-field list from T035 and the SC-006 high-risk conflict set from T112
- [x] T158 [P] Implement configurable retention and controlled deletion workflow with `deletion_requests` state machine (PENDING_APPROVAL/APPROVED/REJECTED/EXECUTING/SUCCEEDED/FAILED), `expected_status`, idempotency, approval separation-of-duties, audit, and no physical delete of withdrawn/audit data in `src/roster_agent/application/services/retention_service.py`, `apps/api/routers/admin.py` per FR-042 and `data-model.md` `deletion_requests.status`, `deletion_requests.resource_type`, `deletion_requests.idempotency_key`, `audit_events.action`, `audit_events.result_status`, `report_snapshots.status`
- [x] T159 [P] Add audit coverage tests for login, confirm, correction, authority verification, report, deletion request/approve/reject/execute, and admin emergency access with `result_status`/`source_ip` in `tests/security/test_audit.py` per `data-model.md` `audit_events.result_status`, `audit_events.source_ip`
- [x] T160 [P] Audit desktop layout, 1024px panel collapse, empty/loading/error states in `frontend/src/app/`, `frontend/src/shared/components/`
- [x] T161 [P] Add frontend accessibility checks for keyboard navigation, labels, and focus order in `frontend/src/shared/components/`, `tests/e2e/test_accessibility.spec.ts`
- [x] T162 Run quickstart validation scenarios and record results in `specs/001-requirement-collection-mvp/quickstart.md`
- [x] T163 Update README, architecture, API usage, and operations docs in `README.md`, `docs/architecture.md`, `docs/api.md`
- [x] T164 Re-run constitution check and update plan/tasks status in `specs/001-requirement-collection-mvp/plan.md`, `specs/001-requirement-collection-mvp/tasks.md`
- [x] T165 [P] Contract tests for controlled deletion request/approve/reject/execute, idempotency, expected-status conflicts, and audit in `tests/contract/test_admin_deletion.py`
- [x] T166 Run final eval/quality gates including the SC-013 DLP sample set from T153, the SC-005 critical-field list from T035, and the SC-006 high-risk conflict set from T112, and record sign-off in `specs/001-requirement-collection-mvp/checklists/requirements.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: 无依赖，可立即开始。
- **Foundational (Phase 2)**: 依赖 Setup；**阻塞所有用户故事**。
- **User Stories (Phase 3–9)**: 依赖 Foundational；可按优先级顺序或并行推进。
- **Polish (Phase 10)**: 依赖所需用户故事完成。

### User Story Dependencies

- **US1 (P1)**: Foundational 后开始；无其他故事依赖。MVP 核心。
- **US2 (P1)**: 依赖 US1 的需求创建与版本模型；独立测试可用种子需求夹具，不必等待完整 US1 UI。
- **US3 (P2)**: 依赖 US1 的解析数据；独立测试可用种子 `message_analyses`/`extracted_fields` 夹具。
- **US4 (P2)**: 依赖 US1 的消息流水线与 Foundational 模板种子；独立测试可用 Mock Provider。
- **US5 (P2)**: 依赖 US1/US2 的需求版本；独立测试可用种子需求夹具。
- **US6 (P3)**: 依赖 US1/US2/US5 的台账、证据与冲突数据；独立测试可用种子快照夹具。
- **US7 (P3)**: 依赖 US1/US4 的会话与问题计划；独立测试可用已完成会话夹具。

### Within Each User Story

1. 测试先写并确认失败。
2. Domain 实体/状态机 → Repository → Service → Endpoint → Frontend。
3. 核心实现先于集成/联动。
4. 每个故事完成后通过 Checkpoint 独立验证。

### Parallel Opportunities

- Phase 1 的 T003–T010 可并行。
- Phase 2 的 ORM 模型 T018–T021、前端 T038–T039、测试夹具 T040 可并行；迁移 T012–T015 必须按 Alembic 顺序执行。
- 每个故事的测试任务（带 `[P]`）可并行编写。
- 每个故事的前端与后端可在契约确定后并行开发（不同文件）。
- Foundational 完成后，不同用户故事可由不同开发者并行推进（使用种子夹具保持独立测试）。

---

## Parallel Example: User Story 1

```bash
# Tests first (parallel, different files):
Task: "Contract tests for session/message/analysis/requirement endpoints in tests/contract/test_sessions_messages.py"
Task: "Integration test for multi-intent message producing requirements and evidence in tests/integration/test_us1_requirement_capture.py"
Task: "Unit tests for AnalysisProposal validation, normalization, and DomainCommand resolution in tests/unit/test_analysis_pipeline.py"
Task: "Playwright E2E for create session, send message, and view requirement card in tests/e2e/test_us1_capture.spec.ts"

# Repositories (parallel, different files):
Task: "Implement Session/Message/Analysis repositories in src/roster_agent/infrastructure/db/repositories/..."
Task: "Implement Requirement/Evidence repositories in src/roster_agent/infrastructure/db/repositories/..."

# Endpoints and SSE (parallel, different files):
Task: "Implement REST endpoints for sessions, messages, analyses, and requirement list/detail in apps/api/routers/..."
Task: "Implement message/analysis/requirement SSE events and replay in src/roster_agent/application/services/event_service.py"
```

## Parallel Example: User Story 2

```bash
# Tests first (parallel, different files):
Task: "Contract tests for requirement PATCH/confirm/withdraw/versions/corrections in tests/contract/test_requirement_actions.py"
Task: "Integration test for correct → confirm → withdraw and authority status unchanged in tests/integration/test_us2_confirmation.py"
Task: "Unit tests for Requirement state transitions and version-bound confirmation in tests/unit/test_requirement_state_machine.py"

# Frontend (parallel, different files):
Task: "Implement frontend requirement detail/edit/confirm/withdraw in frontend/src/features/requirements/RequirementDetail.tsx"
Task: "Implement frontend version history and evidence chain in frontend/src/features/requirements/VersionHistory.tsx"
```

## Parallel Example: User Story 3

```bash
# Tests first (parallel, different files):
Task: "Contract tests for analysis read/history/feedback in tests/contract/test_analysis_read.py"
Task: "Integration test for analysis DTO completeness in tests/integration/test_us3_analysis_panel.py"
Task: "Playwright E2E for right panel and three-panel linking in tests/e2e/test_us3_panel.spec.ts"

# Frontend (parallel, different files):
Task: "Implement full right panel in frontend/src/features/analysis/AnalysisPanel.tsx"
Task: "Implement source span highlighting and jump-to-message in frontend/src/features/conversation/SourceHighlight.tsx"
```

## Parallel Example: User Story 4

```bash
# Tests first (parallel, different files):
Task: "Unit tests for QuestionPlanner filters, dependencies, scoring, and one-main-question rule in tests/unit/test_question_planner.py"
Task: "Contract tests for question plan GET/PATCH and session controls in tests/contract/test_question_plan_controls.py"
Task: "Integration test for dynamic next question and controls in tests/integration/test_us4_dialogue_control.py"

# Backend (parallel, different files):
Task: "Implement QuestionPlanner in src/roster_agent/domain/question_plan/planner.py"
Task: "Implement session controls LISTEN/PAUSE/RESUME/REVIEW/CLOSE in apps/api/routers/sessions.py"
```

## Parallel Example: User Story 5

```bash
# Tests first (parallel, different files):
Task: "Unit tests for deterministic conflict rules in tests/unit/test_conflict_rules.py"
Task: "Integration test for conflict create/resolve and follow-up creation in tests/integration/test_us5_conflicts.py"
Task: "Contract tests for conflicts list/resolve in tests/contract/test_conflicts.py"

# Frontend (parallel, different files):
Task: "Implement frontend conflict list/cards in frontend/src/features/conflicts/ConflictList.tsx"
Task: "Implement frontend follow-up list in frontend/src/features/conflicts/FollowUpList.tsx"
```

## Parallel Example: User Story 6

```bash
# Tests first (parallel, different files):
Task: "Unit tests for snapshot builder, hashes, and Markdown content in tests/unit/test_report_snapshot.py"
Task: "Integration test for report immutability, input barrier, and versioning in tests/integration/test_us6_reports.py"
Task: "Contract tests for report create/get/markdown in tests/contract/test_reports.py"

# Backend (parallel, different files):
Task: "Implement ReportService snapshot transaction in src/roster_agent/application/services/report_service.py"
Task: "Implement ReportBuilder for STAGE/FINAL/CHANGE Markdown in src/roster_agent/domain/report/builder.py"
```

## Parallel Example: User Story 7

```bash
# Tests first (parallel, different files):
Task: "Contract tests for session list/history and scenario parameters in tests/contract/test_session_history.py"
Task: "Integration test for scenario scoping and resume consistency in tests/integration/test_us7_resume.py"
Task: "Security test for unauthorized session access and tenant isolation in tests/security/test_session_authz.py"

# Frontend (parallel, different files):
Task: "Implement frontend scenario selector in frontend/src/features/sessions/ScenarioSelector.tsx"
Task: "Implement frontend session list/history in frontend/src/features/sessions/SessionList.tsx"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. 完成 Phase 1 Setup。
2. 完成 Phase 2 Foundational（关键阻塞项）。
3. 完成 Phase 3 US1。
4. **STOP and VALIDATE**：用 US1 Independent Test + `quickstart.md` V1 验证。
5. 部署/演示 MVP。

### Incremental Delivery

1. Setup + Foundational → 基础就绪。
2. US1 → 验证 → 交付（MVP）。
3. US2 → 验证 → 交付（可信确认）。
4. US3 → 验证 → 交付（理解透明）。
5. US4 → 验证 → 交付（动态对话）。
6. US5 → 验证 → 交付（冲突闭环）。
7. US6 → 验证 → 交付（报告交付）。
8. US7 → 验证 → 交付（场景与恢复）。
9. Polish → 性能/安全/评测/上线检查。

### Parallel Team Strategy

1. 团队共同完成 Setup + Foundational。
2. Foundational 完成后：
   - 开发者 A：US1（MVP 核心）。
   - 开发者 B：US2（依赖 US1 模型，可先用种子夹具）。
   - 开发者 C：US3/US4（前端与对话控制）。
3. 后续按 US5 → US6 → US7 推进，Polish 由全队分担。

---

## Notes

- `[P]` 仅用于不同文件且无未完成依赖的任务；迁移任务必须按 Alembic revision 顺序执行。
- 每个用户故事必须能独立测试；跨故事共享数据用种子夹具，不依赖其他故事的 UI。
- 所有受约束字段以 `data-model.md` 为准；任务中的 `data-model.md Entity.field` 引用是规范来源，不要在实现中重复定义或放宽约束。
- 测试先写并确认失败；发布门禁见宪章 VIII 与 quickstart.md。
- 每个任务或逻辑组完成后提交；不要在一个任务中混入多个故事的无关改动。
- 避免：模糊任务、同一文件冲突、跨故事隐式依赖。

---

## Implementation Status — 2026-11-29

> 本节的“已实现”表示代码已落盘；**未执行**任何命令（当前会话的 Bash/Agent 工具被权限模式
> 阻断），因此以下状态不代表测试已通过。

### 已实现（代码落盘）

- **Setup**：T001–T010（`pyproject.toml`、Vite/TS/ESLint、Compose、CI、日志/Trace、
  pytest 脚手架、README/docs）。
- **Foundational**：T011–T043 —— 采用 **0001（绑定 metadata 的初始 schema）+ 0002（RLS/权限）**
  两个迁移替代原计划的 0001–0005 拆分；ORM 模型、仓储、认证/RBAC、资源级授权、DLP、
  审计、Celery 队列、Outbox、租约/fencing、LLM 端口 + Mock、Prompt 版本化、严格
  `AnalysisProposal`、Field Catalog V1.0、17 维度模板种子、SSE 事件/重放、前端壳层、
  健康检查、迁移一致性检查（`config/migration_check.py`）。
- **US1**：会话创建/列表/详情、消息接收事务（DLP→入库→Outbox→202）、意图/字段解析、
  需求创建与版本追加、证据、冲突检测入口、REST 端点、SSE 事件、三栏前端与需求卡。
- **US2**：编辑/确认/撤回/状态命令（`expected_version` + 409）、版本链、证据链、
  分析纠正与显式应用到需求、制度核验（仅 `POLICY_VERIFIER`，文本引用）。
- **US3**：分析查询 DTO（意图/维度/字段/歧义/风险/下一步）、反馈、右侧面板与字段纠正、
  来源定位与三栏联动。
- **US4**：问题计划物化、确定性下一问（依赖/跳过/延后/单主问题）、SKIP/DEFER/REORDER/REOPEN、
  会话控制（LISTEN/PAUSE/RESUME/REVIEW/CLOSE）、响应合成、LISTENING 不自动追问。
- **US5**：确定性冲突规则（R1–R6，覆盖 SC-006 高危类）、冲突解决留痕、待跟进项生成与更新、
  前端冲突/跟进面板。
- **US6**：报告请求/幂等、REPEATABLE READ 快照、按处理状态分类、证据/核验/未决事项、
  Markdown 渲染与复制、版本列表、“报告已生成 ≠ 收集完成”。
- **US7**：场景参数收窄、范围变更重算问题节点、会话恢复 DTO 与一致性报告、资源级授权。
- **Polish（部分）**：审计覆盖关键动作、受控删除状态机与职责分离、日志/追踪白名单、
  DLP 冻结样例集（SC-013）、单元测试（状态机/冲突/DLP/Schema/目录/快照/问题规划）。

### 验证结果（2026-11-29，本机实跑）

| 命令 | 结果 |
|---|---|
| `uv sync --all-extras` | PASS（Resolved 105 / Checked 104） |
| `uv run ruff check .` | PASS（0 errors；此前 141 → 配置白名单 + 修复后归零） |
| `uv run ruff format` | PASS（退出码 0） |
| `uv run pyright` | PASS（0 errors，0 warnings） |
| `uv run pytest tests/unit tests/security -q` | PASS（59 passed） |
| `npm --prefix frontend install` | PASS（381 packages；Node v26 触发 engines 警告，不阻断） |
| `npm --prefix frontend run typecheck` | PASS |
| `npm --prefix frontend run lint` | PASS（0 errors，1 warning：AuthProvider fast-refresh） |
| `npm --prefix frontend run test:unit -- --run` | PASS（2 files / 6 tests） |
| `npm --prefix frontend run build` | PASS（bundle 1.25 MB，>500 kB 提示） |
| `uv run alembic upgrade head` | PASS（0001 → 0002；34 张表） |
| `uv run python -m roster_agent.config.migration_check` | PASS（database matches ORM metadata） |
| RLS 隔离（`app_runtime` 直连） | PASS：无 tenant=0、正确 tenant=2、随机 tenant=0；全局参考表写入被拒绝，SELECT 正常 |
| 端到端冒烟（API + Worker + Mock LLM） | PASS：消息 COMPLETED → 4 个字段 → 2 条需求（TO_CONFIRM/TO_VERIFY）→ STAGE 报告 V1 |
| 确认 / 核验 / 报告不可变冒烟 | PASS：确认后 authority 仍 TO_VERIFY；业务用户核验 403；核验人 201；报告 V1 content_hash 不变 |
| `uv run pytest tests/integration -q` | PASS（真实 PostgreSQL + Mock LLM：会话/消息/Worker/证据/`llm_calls`/报告/RLS） |
| `uv run pytest tests/contract -q` | PASS（39 passed：会话/消息 8 + 需求动作 14 + 冲突/跟进 6 + 报告 5 + 受控删除 6） |
| `tests/contract/test_requirement_actions.py` | PASS（14 passed：确认/撤回/状态/核验 + 版本链 + 分析纠正） |
| `tests/contract/test_reports.py` | PASS（5 passed：幂等请求、生成/Markdown/未决元数据、快照不可变、404） |
| `tests/contract/test_admin_deletion.py` | PASS（6 passed：角色越权、幂等创建、职责分离、执行与审计、expected_status 409、驳回终态） |
| `tests/integration/test_session_lock.py` | PASS（锁查询刷新陈旧计数，防 `message_order` 重复） |
| `tests/integration/test_migrations.py` | PASS（3 passed：Alembic head、ORM metadata 无漂移、核心表存在） |
| `tests/integration/test_rls.py` | PASS（8 passed：FORCE RLS、全局表无 RLS、fail-closed、跨租户插入拦截、参考表只读、组合外键） |
| `tests/security/test_audit.py` | PASS（6 passed：登录/确认/纠正/制度核验/报告/删除链审计与 `result_status`；`source_ip` 覆盖登录/确认/纠正/核验/删除链） |
| `tests/fixtures/conflicts/high_risk_v1/` + `tests/unit/test_conflict_rules.py` | PASS（21 passed：六类 SC-006 高危冲突 + 4 个负例） |
| `tests/performance/locustfile.py`（100 用户写入） | PASS（100 users / 1m：2,783 请求，0 失败，聚合 P95 2000ms；首次运行暴露连接池耗尽并已修复） |
| `tests/evals/frozen_v1/` + `tests/evals/test_frozen_eval.py` | PASS（12 passed：意图准确率 1.000、关键字段 F1 1.000、SC-006 冻结集引用） |
| `frontend/tests/e2e/test_us1_capture.spec.ts` | PASS（1 passed / 19.8s：系统 Edge；登录→建会话→发消息→需求卡→证据链） |
| `frontend/tests/e2e/test_us2_confirm.spec.ts` | PASS（1 passed / 6.3s：编辑→V2→确认（待核验不变）→撤回→版本历史 V2/V1） |
| `frontend/tests/e2e/test_us3_panel.spec.ts` | PASS（1 passed / 4.1s：意图/维度/字段面板 + 证据链定位来源消息联动） |
| `frontend/tests/e2e/test_us4_controls.spec.ts` | PASS（1 passed / 4.3s：静默倾听→暂停→恢复→延后问题节点） |
| `frontend/tests/e2e/test_us6_report.spec.ts` | PASS（1 passed / 6.0s：STAGE 报告→预览→复制→版本列表） |
| `frontend/tests/e2e/test_us7_resume.spec.ts` | PASS（1 passed / 4.2s：局部优化场景→刷新→历史恢复，数据一致） |
| `frontend/tests/e2e/test_us5_conflicts.spec.ts` | PASS（1 passed / 2.0s：高影响冲突→解决→RESOLVED→需求回待确认） |
| `frontend/tests/e2e/test_accessibility.spec.ts` | PASS（2 passed / 2.7s：标签、登录焦点顺序、需求卡 Enter、Composer→发送焦点） |
| `frontend/tests/e2e/test_layout.spec.ts` | PASS（2 passed / 3.3s：1440 三栏、1024 单列折叠、空态、错误态） |
| `tests/contract/test_requirement_actions.py` | PASS（7 passed：确认不改核验、stale 409、撤回保留版本、status 拒绝 CONFIRMED、核验 403/201、确认不覆盖已核验） |
| `tests/contract/test_conflicts_follow_ups.py` | PASS（6 passed：冲突列表/解决、stale 409、跟进列表、expected_status 409、未知冲突 404） |
| DeepSeek 实模型（`deepseek-flash`） | PASS：分析 3 字段；E2E 4 字段 → 2 需求 → STAGE 报告；`llm_calls` 记录 2700→1989 tokens / 9.8s |

本轮修复的实质缺陷：

- `requirement_field_values` 缺少 `constraint_type` 列（pyright 暴露），已补列、补 CHECK、
  补齐四处写入点，并同步 `data-model.md`。
- 冲突规则对 `shift_start_time` / `approver_role` 同时命中通用 VALUE_CONFLICT 与
  专用 TIMING/ROLE 规则，导致同一对需求产生两条冲突；已让专用规则字段跳过通用规则。
- 前端动作分发的可选字段类型错误、查询键类型错误已修正。
- 端到端冒烟发现并修复：Mock Provider 分析了带 `<<<MESSAGE_START>>>` 包装的 Prompt，
  导致区间全部失配（字段被拒、需求为 0）；报告构建把 ORM 字符串直接当枚举使用；
  问题计划把 ASKED 节点既排除又无法解锁依赖，导致 `next_question` 为空。
- 本地运行角色与设计名不一致（`roster_runtime` vs `app_runtime`），导致“全局参考表只读”
  未生效；已将 compose/initdb/配置/CI 统一为 `app_runtime` / `app_migrator`，并复验通过。
- SQLAlchemy 2.1 的 `Result.tuples()` 已弃用，集成测试因此失败；已改为直接迭代 `Row`。
- 真实模型的 UTF-16 偏移不精确：新增 `locate_span`，仅当 `raw_text` 逐字存在于脱敏正文时修复区间，
  否则拒绝该字段（证据优先不放松）。
- `llm_calls` 此前只有表定义、从未写入；已在成功/失败两条路径落库 tokens、延迟与 prompt 版本。

### 未完成 / 需后续补齐

- `tests/contract` 已覆盖会话/消息（8 项）与需求确认/撤回/状态命令/制度核验（7 项）；
  需求版本列表与分析纠正、冲突/跟进、报告/受控删除的契约测试待补（T068 仍为部分完成）。
- `tests/integration` 已有 Worker 主链路用例（`tests/integration/test_worker_pipeline.py`）。
- Playwright 全套 E2E、Locust 压测、冻结 LLM 评测与无障碍审计待补。

### 契约测试进度（2026-11-30）

**已验证（实跑通过）**

- 第 1 批需求动作契约（7 项，`tests/contract/test_requirement_actions.py`）：
  - 确认后 `status=CONFIRMED` 且 `authority_status` 保持 `TO_VERIFY`；
  - 过期 `expected_version` 返回 409 `VERSION_CONFLICT`；
  - 撤回后详情仍可查、版本链保留、默认列表排除已撤回项；
  - `POST /status` 目标 `CONFIRMED` 返回 422 `DOMAIN_VALIDATION_FAILED`；
  - 业务用户制度核验 403 `FORBIDDEN`；`POLICY_VERIFIER` 核验 201；
  - 已核验需求再确认不会覆盖 `AUTHORIZED_VERIFIED`。
- 全量 `uv run pytest -q`：78 passed；`ruff` 0；`pyright` 0。

**已验证（第 2 批，实跑通过）**

- 冲突/跟进契约（6 项，`tests/contract/test_conflicts_follow_ups.py`）：
  - 冲突列表返回双方 `display_no`、`impact_level` 与 `OPEN` 状态；
  - 解决冲突返回 `RESOLVED`，相关需求转回 `TO_CONFIRM`（不恢复 `CONFIRMED`）；
  - 过期 `expected_versions` → 409 `VERSION_CONFLICT`；
  - 待跟进列表包含 `OPEN` 的 `AUTHORITY_SOURCE`；
  - `PATCH /follow-ups` 以 `expected_status` 防覆盖，重复提交 → 409；
  - 未知冲突 → 404 `RESOURCE_NOT_FOUND`。
- 全量 `uv run pytest -q`：84 passed；`ruff` 0；`pyright` 0。

**已验证（第 3 批，实跑通过）**

- 报告契约（5 项，`tests/contract/test_reports.py`）：请求必须带 `Idempotency-Key`；重复幂等键返回同一请求；
  生成后 `SUCCEEDED`，Markdown 含 “STAGE/报告”，未决事项 `unresolved_total ≥ 1`、`collection_complete=false`；
  后续修改后生成 V2，V1 的 `content_hash` 不变；未知报告 404。
- 受控删除契约（6 项，`tests/contract/test_admin_deletion.py`）：业务用户 403、租户管理员只能创建、幂等创建；
  `PLATFORM_ADMIN` 不得审批自己创建的请求；另一名平台管理员审批并执行成功；
  执行后消息正文被清除、需求台账保留；`expected_status` 不匹配 409；驳回为终态；
  `audit_events` 包含 `deletion.requested/approved/executed`。
- 全量 `uv run pytest -q`：95 passed；`ruff` 0；`pyright` 0。

**已验证（本轮：T068 补齐 + 并发回归）**

- 需求版本列表契约：`GET /requirements/{id}/versions` 返回只追加的版本链（`[2,1]`），
  新版本携带字段值；未知需求 404。
- 分析纠正契约：不传 `apply_to_requirement_id` 时只追加 `analysis_corrections`，
  原解析与需求版本不变；传 apply 且版本匹配时创建新需求版本，且**不产生确认记录**；
  过期版本 409 `VERSION_CONFLICT`；缺少 `expected_requirement_version` →
  422 `EXPECTED_VERSION_REQUIRED`；未知字段 404。
- 并发回归：修复 `SELECT ... FOR UPDATE` 返回 identity-map 陈旧对象导致 API 与 Worker
  为同一会话分配相同 `message_order`（唯一约束冲突）。锁查询改为
  `populate_existing=True`；新增 `tests/integration/test_session_lock.py` 证明会刷新陈旧计数。
- 契约测试目录强制 API 使用 `NullDispatcher`，避免开发者本机 Worker 与测试竞争；
  Worker/队列行为由集成测试覆盖。
- 全量 `uv run pytest -q`：103 passed；`ruff` 0；`pyright` 0。

**已验证（本轮：迁移与 RLS 一致性）**

- `tests/integration/test_migrations.py`（3 项）：数据库处于 Alembic head；
  `compare_metadata` 与 ORM metadata 无漂移；20 张核心表齐备。
- `tests/integration/test_rls.py`（8 项）：所有 tenant-owned 表 `ENABLE/FORCE ROW LEVEL SECURITY`；
  全局参考表无 RLS；无 `app.tenant_id` 时 fail-closed（0 行）；正确租户可见、随机租户不可见；
  RLS 拒绝跨租户插入；`app_runtime` 对参考表只读（SELECT 可用、UPDATE 被拒）；
  组合外键阻止跨租户 message 引用会话。
- 顺带修复 `alembic.ini` 缺少 `path_separator` 的 Alembic 弃用告警。
- 全量 `uv run pytest -q`：114 passed；`ruff` 0；`pyright` 0。

**已验证（本轮：审计覆盖）**

- 新增 `analysis.correction` 审计：此前右侧字段纠正只写 `analysis_corrections`，未写
  `audit_events`（FR-037 明确要求“纠正”可审计）；已在 `AnalysisCorrectionService` 接入。
- `tests/security/test_audit.py`（6 项）验证：
  - `auth.login` 审计且记录 `source_ip`；
  - `requirement.confirmed` 与 `analysis.correction` 审计；
  - `authority.verified` 审计且操作者非空；
  - `report.generated` 审计；
  - `deletion.requested/approved/executed` 全链路审计；
  - `result_status` 取值受控（SUCCESS/FAILURE/DENIED）且存在 SUCCESS。
- 全量 `uv run pytest -q`：120 passed；`ruff` 0；`pyright` 0。

**已验证（本轮：审计 `source_ip` 透传）**

- 需求 `PATCH`、确认、撤回、状态命令、制度核验，以及字段纠正、受控删除
  请求/审批/驳回/执行的路由均把 `request.client.host` 透传到 `AuditService`。
- `tests/security/test_audit.py` 现在断言确认、纠正、制度核验、删除链的审计行都有
  `source_ip`；报告生成在 Worker 侧没有请求上下文，保持 NULL（按设计）。
- 全量 `uv run pytest -q`：132 passed；`ruff` 0；`pyright` 0。

**T159 补充（2026-12-01）**

- 管理员紧急访问已按批准方案实现：申请/审批端点、审批人职责分离、15 分钟单次只读执行，
  以及 `admin.emergency_access` 审计（`result_status` + `source_ip`）；详见末节。

**已验证（本轮：SC-006 冻结高危冲突集）**

- 新增 `tests/fixtures/conflicts/high_risk_v1/cases.json`（冻结于 2026-11-30）：
  - 同范围最低人数 2 vs 3（HARD）→ `R1_VALUE_CONFLICT_HARD` / HIGH；
  - 同班次开始时间 20:00 vs 21:00 → `R2_SHIFT_TIME_CONTRADICTION` / HIGH；
  - 审批角色 护士长 vs 科主任 → `R3_APPROVER_ROLE_CONFLICT` / HIGH；
  - HARD 2 vs SOFT 3 → `R4_HARD_SOFT_SEVERITY` / MEDIUM；
  - 院级 2 vs 院区+病区 3 → `R5_CROSS_SCOPE_OVERRIDE` / MEDIUM；
  - 班次时长 12h vs 最小休息 11h → `R6_REST_BETWEEN_SHIFTS_IMPOSSIBLE` / HIGH；
  - 4 个负例：有效期不重叠、同一需求历史、相同值、非前缀的不同范围 → 不产生冲突。
- 参数化测试断言 `rule_code`、`conflict_type`、`impact_level`；另断言冻结集覆盖全部六类 SC-006 场景。
- 全量 `uv run pytest -q`：132 passed；`ruff` 0；`pyright` 0。

**本轮验证（T152 部分：Locust 冒烟）**

- 新增 `tests/performance/locustfile.py`：默认只读流量（会话/需求/消息列表）；
  只有 `LOCUST_ENABLE_WRITES=1` 时才发送 2,000 字符消息，避免本地冒烟触发真实模型。
- 中文 Windows 下 Locust 读取 `pyproject.toml` 会因 GBK 解码失败，命令需加
  `PYTHONUTF8=1`；已在冒烟中验证。
- 冒烟结果：2 用户 / 10 秒 → 33 请求、0 失败、P95 130ms、平均 70ms。
- **T152 不勾选**：SC-009 的 100 并发活跃会话（含写入与队列积压）尚未执行，
  需要 Mock 或院方批准模型端点。
- **T047 曾因内网无法下载 Chromium 阻塞**；本轮改用系统 Edge 后已通过（见下）。

**已验证（本轮：T047 US1 E2E）**

- `frontend/playwright.config.ts`：Windows 本地默认使用系统 Edge
  （`channel: "msedge"`），CI 仍使用 Chromium；无需下载浏览器。
- 修正 Ant Design 双汉字按钮自动空格导致的选择器问题（`/登\s*录/` 等）；
  真实模型延迟下测试超时 180s、需求卡等待 90s。
- 用例结果：登录 → 新建会话 → 发送消息 → 需求卡 → 证据链，**1 passed / 19.8s**。
- 前端 `typecheck`/`lint`/`test:unit`（6 passed）与后端 `ruff`/`pyright`/`pytest`（132 passed）全绿。

**已验证（本轮：T071 US2 E2E）**

- 新增 `frontend/tests/e2e/test_us2_confirm.spec.ts`：编辑生成 V2 → 确认
  （`authority_status` 仍为 `TO_VERIFY`）→ 撤回 → 版本历史同时显示 V2/V1。
- E2E 运行时使用 `LLM_PROVIDER=mock` 的 Worker（确定性、无真实模型调用）；
  结束后已恢复真实 DeepSeek Worker。
- 结果：1 passed / 6.3s（系统 Edge）；前端 typecheck/lint/unit 与后端
  `ruff`/`pyright`/`pytest`（132 passed）全绿。

**已验证（本轮：T086 US3 E2E）**

- 新增 `frontend/tests/e2e/test_us3_panel.spec.ts`：右侧“本轮意图理解”展示主意图、
  涉及维度与抽取字段（最低覆盖人数）；通过需求详情“证据链 → 定位来源消息”
  验证左侧 → 中间 → 右侧联动（用户消息获得 `selected` 高亮，右侧显示对应解析）。
- 运行使用 `LLM_PROVIDER=mock` Worker（确定性），结束后恢复真实 DeepSeek Worker。
- 结果：1 passed / 4.1s（系统 Edge）；前端与后端门禁全绿（后端 132 passed）。

**已验证（本轮：T099 US4 E2E）**

- 新增 `frontend/tests/e2e/test_us4_controls.spec.ts`：静默倾听（提示不自动追问）→
  暂停（仅接受恢复/结束）→ 恢复 → 问题计划“延后”节点并显示“已延后”。
- 运行使用 `LLM_PROVIDER=mock` Worker（确定性），结束后恢复真实 DeepSeek Worker。
- 结果：1 passed / 4.3s（系统 Edge）；前端与后端门禁全绿（后端 132 passed）。

**已验证（本轮：T130 US6 E2E）**

- 新增 `frontend/tests/e2e/test_us6_report.spec.ts`：生成 STAGE 报告 → 卡片显示
  `STAGE V1` → 预览 Markdown（含“STAGE 报告”）→ 复制到剪贴板（内容含“报告”）→
  关闭预览后版本列表仍在。
- 运行使用 `LLM_PROVIDER=mock` Worker（承担报告队列），结束后恢复真实 DeepSeek Worker。
- 结果：1 passed / 6.0s（系统 Edge）；前端与后端门禁全绿（后端 132 passed）。

**已验证（本轮：T143 US7 E2E）**

- 新增 `frontend/tests/e2e/test_us7_resume.spec.ts`：以 `LOCAL_OPTIMIZATION` 场景创建会话 →
  发消息 → 刷新后标题、消息与需求卡仍在 → 返回列表并从历史重新打开，数据保持一致。
- 运行使用 `LLM_PROVIDER=mock` Worker；结束后恢复真实 DeepSeek Worker。
- 结果：1 passed / 4.2s（系统 Edge）；前端与后端门禁全绿（后端 132 passed）。

**已验证（本轮：T115 US5 E2E）**

- 新增 `tests/e2e/seed_us5_conflict.py`：用 Mock Provider 进程内生成两条需求并播种一条
  `OPEN / VALUE_CONFLICT / HIGH` 冲突（测试夹具，直接写测试数据库，不改模型）。
- 新增 `frontend/tests/e2e/test_us5_conflicts.spec.ts`：冲突面板显示高影响/类型/OPEN →
  记录解决结论 → 冲突 `RESOLVED` 并显示结论 → 相关需求回到“待确认”（不恢复已确认）。
- 结果：1 passed / 2.0s（系统 Edge）；前端与后端门禁全绿（后端 132 passed）。

**已验证（本轮：T161 无障碍检查）**

- 新增 `frontend/tests/e2e/test_accessibility.spec.ts`（2 项）：
  - 登录页“账号/密码”标签可访问；Tab 从密码移动到“登录”，Enter 提交成功；
  - 需求卡可聚焦并用 Enter 打开详情（证据链），Escape 关闭；
  - Composer 可键盘聚焦，Tab 移动到“发送”按钮。
- 结果：2 passed / 2.7s（系统 Edge）；前端与后端门禁全绿（后端 132 passed）。

**已验证（本轮：T160 桌面布局审计）**

- 新增 `frontend/tests/e2e/test_layout.spec.ts`（2 项）：
  - 1440px 三栏（computed grid 3 tracks）→ 1024px 折叠为单列（1 track）；
  - 新会话空态显示“还没有需求事项…”；
  - 未知会话显示“加载失败”与“返回会话列表”。
- 结果：2 passed / 3.3s（系统 Edge）；前端与后端门禁全绿（后端 132 passed）。

**已验证（本轮：T152 100 用户负载）**

- 首次 100 用户 / 2 分钟运行出现 64 个 500；核心报错
  `sqlalchemy.exc.TimeoutError: QueuePool limit of size 10 overflow 10 reached,
  connection timed out, timeout 30.00`。判定为**配置缺陷**（API 每进程仅 20 条连接）。
- 修复：默认 `DB_POOL_SIZE=20`、`DB_MAX_OVERFLOW=20`，并增加
  `DB_POOL_TIMEOUT` / `DB_POOL_RECYCLE`；locustfile 写用户改为每人独立会话，
  贴合 SC-009 的 100 个活跃会话。
- 复跑 100 用户 / 1 分钟（Mock Provider）：**2,783 请求、0 失败**、
  聚合 P95 2000ms、消息 POST P95 1800ms。
- 5 分钟 soak（100 用户，Mock Provider）：**13,891 请求、0 失败**、
  聚合 P95 2000ms、最大 3.4s；消息 POST P95 2000ms、会话列表 P95 2200ms。
- T152 勾选；部署容量评审仍作为试点前事项保留。

**已验证（本轮：T157 冻结评测）**

- 新增 `tests/evals/frozen_v1/cases.json`（8 条冻结用例）与
  `tests/evals/test_frozen_eval.py`：逐例断言主意图与关键字段；聚合门禁为
  意图准确率 ≥95%、关键字段 F1 ≥90%；断言期望字段属于 SC-005 关键字段集，
  并校验 SC-006 冻结冲突集六类齐备（规则断言由 `tests/unit/test_conflict_rules.py` 承担）。
- 首次运行失败：Mock 审批角色正则贪婪吞入“负责”，EV-04 失败且 F1=0.889；
  修正边界后意图准确率 **1.000**、关键字段 F1 **1.000**。
- 全量 `uv run pytest -q`：**144 passed**；`ruff` 0；`pyright` 0。

**本轮记录（T162 部分：quickstart 验证结果）**

- `quickstart.md` §7：V1、V3–V7、V9、V10 通过；V2 与负载/评测部分完成。
- 新增 `tests/integration/test_lease_fencing.py`：租约过期后可被夺取（`fencing_token+1`），
  旧 token 抛 `SequenceBlocked`，旧 Worker 的处理事务回滚（`next_process_input_seq` 不推进、
  无半成品需求）；V8 更新为“PASS（租约部分）”，真实进程 kill 未模拟。
- **T162 仍不勾选**：V2 的实机三连发完整验证尚未执行。

**本轮发现（T162 V2 实机验证，未通过——待设计确认）**

- 尝试流程：首条消息建立“夜班最低 2 人”→ 发送“先别问了，我想想”进入 LISTENING →
  发送“普通病区夜班从 2 个改成 3 个”。
- 结果：修改消息已处理（`processing_status=COMPLETED`），但**没有生成 V2**；数据库新增了
  第二条同维度需求，两条均为 `CONFLICT`、`current_version=1`。浏览器侧未出现“当前版本 V2”。
- 判型：**行为与预期不一致（设计缺口，需确认）**——聊天中的修改应“更新既有需求并生成新版本”，
  还是“作为新候选并进入冲突解决”？这不是环境或崩溃问题。
- 环境噪声：该次运行中 Redis 容器重启、Worker 短暂断连，但 4 条消息最终均为 `COMPLETED`，
  因此不是失败原因。
- 未通过的实验 E2E 已移除、未提交；`ruff` / `pyright` / `pytest`（145）与前端门禁均绿。

**已验证（本轮：T162 V2 需求修改生成新版本）**

- 设计依据：技术方案 §13.2 与 quickstart V2 明确“修改既有需求 → 追加 `RequirementVersion`”；
  上一轮记录的“待设计确认”问题已由设计文档回答，本轮未修改 `docs/` 或 `specs/` 的设计内容。
- 实现：
  - `DomainCommand` 新增 `target_display_nos`，仅 `MODIFY_REQUIREMENT` 的 `CAPTURE_FIELDS`
    携带 `requirement_references.display_no`；`ADD_REQUIREMENT` 永不指向既有需求。
  - `RequirementService.resolve_capture_target`：优先采用唯一命中的显式引用；无引用时，
    仅当同维度、共享被修改字段码且范围不矛盾的活动需求恰好一条时才作为目标；
    否则返回空并新建候选（技术方案“目标不唯一则新建候选”）。
  - `capture_dimension(target=...)` 向目标追加版本（旧值保留在旧版本，历史不可变）；
    `AgentOrchestrator` 仅对 MODIFY 命令解析目标。
- 已验证（实跑通过）：
  - `tests/unit/test_analysis_pipeline.py`：MODIFY 命令携带引用、ADD 命令不携带（13 passed）。
  - `tests/integration/test_modify_requirement.py`（真实 PostgreSQL）：显式引用与无引用唯一推导
    两条路径均只保留 1 条需求、`current_version=2`、版本链 `[2,1]`、V1=2 → V2=3、
    V2 有 `USER_MESSAGE` 证据、状态非 `CONFLICT`。
  - 实机三连发（deepseek-flash，真实 HTTP Provider）：3 条消息均 `COMPLETED`；仅 1 条需求
    `REQ-001`，V1（夜班 2 人）→ V2（普通病区夜班 3 人），`status=TO_CONFIRM`、
    `authority_status=TO_VERIFY`；第 3 条解析主意图 `MODIFY_REQUIREMENT`，模型输出
    `requirement_references: [REQ-001]`。
  - 门禁：`uv run ruff check .` 0；`uv run pyright` 0；`uv run pytest -q` 149 passed。
- 未验证 / 未覆盖：
  - V8 的真实进程 kill 仍未模拟（沿用租约过期模拟），因此 T162 仍不勾选。
  - 未修改 Prompt 即获得引用；若后续模型省略引用，仅能依赖“唯一目标”推导，不猜测。
  - 真实模型验收样本拆分、部署容量评审仍待办。

**已验证（本轮：T162 V8 真实进程 kill）**

- 新增 `tests/integration/test_worker_kill.py` 与 `tests/integration/helpers/_killed_worker.py`：
  子进程复刻 `drain_session` 的两段事务（先提交租约，再处理消息），并在最终 fencing
  检查处写 ready 文件后阻塞；父进程确认全部业务写入已 flush 后 kill 子进程。
- 已验证（实跑通过，6.53s）：
  - kill 后事务完全回滚：消息仍为 `QUEUED`、无 `message_analyses`/需求残留、
    `next_process_input_seq` 保持 1；租约行保留且 `fencing_token=1`。
  - 租约过期后新 Worker 获得 `fencing_token=2`；旧 token `ensure_still_held` 抛
    `SequenceBlocked`，新 token 通过。
  - 新 Worker 处理成功：1 条需求（V1）、1 条 `SUCCEEDED` 分析、消息 `COMPLETED`、
    `next_process_input_seq=2`、仅 1 条 assistant 消息（恰好一次）。
  - 门禁：`uv run ruff check .` 0；`uv run pyright` 0；`uv run pytest -q` 150 passed。
- 未验证 / 未覆盖：
  - V8 第 4 步（断开 Redis Pub/Sub 后按 `Last-Event-ID` 补拉 SSE）仍无自动化测试，
    因此 T162 仍不勾选。
  - 真实模型验收样本拆分、部署容量评审仍待办。

**已验证（本轮：T162 V8 SSE 补拉）**

- 新增 `tests/contract/test_sse_events.py`：用需求夹具产生真实 `session_events`，
  断言 `event_seq` 严格递增且 `(session_id, event_seq)` 唯一；以中间事件为游标，
  带 `Last-Event-ID` 建立 SSE 流，断言只收到游标之后的事件、顺序与库内一致、无重复，
  payload 不含 `content_redacted`/`prompt`/`token`/`authorization`。
- 结果：1 passed / 12.9s；`quickstart.md` V8 改为 PASS，未执行项不再包含 SSE 补拉；
  **T162 已勾选**（V1–V10 全部有记录）。
- 门禁：`uv run ruff check .` 0；`uv run pyright` 0；`uv run pytest -q` 151 passed。
- 未验证 / 未覆盖：
  - 未真实断开 Redis Pub/Sub；补拉语义由数据库游标测试覆盖（端点每轮询直接读
    `session_events`，Redis 仅作唤醒）。
  - 事件保留窗口外的 `reset_required` 未自动化（需 >1000 个事件）。
- 设计/契约观察（未修改，待确认）：
  - `contracts/sse-events.md` §2 要求 `agent.message.completed` 含 `content`，
    但 `EventService._safe` 会剥离 `content`；实际 payload 仅含 `message_id`。
    该要求与“payload 不含消息全文”的通用规则冲突；前端通过 REST 快照刷新，
    功能不受影响。本轮未改实现或契约。

**已验证（本轮：T142 跨租户 HTTP 隔离）**

- 新增 `tests/security/test_session_authz.py`：通过迁移账号（非 `app_runtime`）幂等创建第二个
  租户 `zz-cross-tenant-test` 与一名 `BUSINESS_USER`，验证其 token 的 `tenant_id`
  与试点租户不同（避免用例空转）。
- 已验证（实跑通过）：
  - 跨租户读会话、读需求、PATCH 需求、向会话发送消息均返回 `404 RESOURCE_NOT_FOUND`
    （不泄露存在性，而非 403）；第二租户的会话列表为空。
  - 用例结果：1 passed / 1.0s。
- 环境修复：第二租户代码以 `zz-` 开头，避免 `tests/integration/test_rls.py` 的
  `ORDER BY code LIMIT 1` 选中这个无会话的测试租户；已把首轮创建的错误代码
  `cross-tenant-test` 重命名为 `zz-cross-tenant-test` 后复验通过。
- 门禁：`uv run ruff check .` 0；`uv run pyright` 0；`uv run pytest -q` 160 passed。
- 未验证 / 未覆盖：
  - 仅覆盖 HTTP 层隔离；数据库层 fail-closed、跨租户插入拦截仍由 `test_rls.py` 覆盖。
  - 真实 OIDC 多租户 claim 选择未覆盖（本轮使用本地过渡账号）。

**已验证（本轮：T153 安全测试矩阵）**

- 新增 `tests/security/test_security_matrix.py`（8 项）：
  - 租户/身份覆盖：伪造 `X-Tenant-ID`/`X-Role`/`X-User-Id` 头不改变 `/auth/me`；
    会话创建 body 中的 `tenant_id` 被 400 拒绝，伪造租户头不改变会话归属。
  - 角色越权：伪造角色头不能执行制度核验；`POLICY_VERIFIER` 只能读、不能 PATCH/确认；
    `TENANT_ADMIN` 不能核验；`PLATFORM_ADMIN` 默认无业务会话访问（404 不泄露存在性）。
  - Prompt Injection：完全受控的恶意提案（CONFIRM + WITHDRAW）只作为分析数据落库，
    需求状态、制度状态与确认记录均不变；schema 夹带 `is_confirmed` 触发
    `DOMAIN_VALIDATION_FAILED`，整个消息事务回滚（无分析、消息仍 QUEUED）。
  - DLP 矩阵沿用 `tests/security/test_dlp.py` 的 SC-013 冻结样例（零漏检门禁）。
- 结果：8 passed / 3.19s；`T153` 已勾选。
- 门禁：`uv run ruff check .` 0；`uv run pyright` 0；`uv run pytest -q` 159 passed。
- 未验证 / 未覆盖：
  - 没有第二个租户种子，未做“跨租户 HTTP 请求”用例；数据库层隔离由
    `tests/integration/test_rls.py` 覆盖（fail-closed、跨租户插入拦截）。
  - 真实模型对注入文本的行为未验收；本轮验证的是“即使模型被完全操纵也无法执行命令”
    的服务端边界。

**已验证（T166 最终质量门禁执行；签核方式见下节）**

- 冻结门禁（实跑通过）：
  - SC-013 DLP 冻结样例：`tests/security/test_dlp.py` 10 passed（禁止采集类别零漏检、
    可脱敏类别断言、拒绝错误不泄露原文）。
  - SC-005 关键字段评测：`tests/evals` 12 passed；8 条冻结用例，意图准确率 **1.000**，
    精确率/召回率/F1 = **1.000/1.000/1.000**；断言期望字段属于 11 个 SC-005 关键字段，
    且覆盖 7 个必需字段（`shift_start_time`、`shift_end_time`、`minimum_staff`、
    `required_qualification`、`max_consecutive_nights`、`min_rest_hours`、`approver_role`）。
  - SC-006 高危冲突：`tests/unit/test_conflict_rules.py` 21 passed；冻结集覆盖
    VALUE/TIMING/ROLE/HARD_SOFT/CROSS_SCOPE/NIGHT_REST 六类。
  - 三个冻结套件合计 **43 passed**。
- 前端门禁：`typecheck` PASS；`lint` 0 errors / 1 既有 warning（AuthProvider fast-refresh）；
  `test:unit` 6 passed；`build` PASS（1.25 MB，既有 >500 kB 提示）。
- 后端门禁：`uv run ruff check .` 0；`uv run pyright` 0；`uv run pytest -q` **160 passed**。
- **签核位置**：任务原文要求写入 `checklists/requirements.md`，但实现技能规定 checklist
  只读、不得修改标记；经用户确认，签核结论记录于 `tasks.md` 并勾选 T166（见下节
  “T166 最终签核”）。`checklists/requirements.md` 未修改。
- 未验证 / 未覆盖：
  - 真实模型验收样本拆分仍未冻结（当前评测为确定性 Mock Provider 回归）。
  - 部署容量评审、迁移显式 DDL 拆分仍待办（T159 已于 2026-12-01 完成）。

**T166 最终签核（2026-12-01）**

- 签核方式：经用户确认，签核结论记录于 `tasks.md` 并勾选 T166；
  `checklists/requirements.md` 保持只读、未修改任何标记。
- 质量门禁：见上节“T166 最终质量门禁执行”——SC-013 DLP 10 passed；
  SC-005 评测 12 passed（意图准确率 1.000、关键字段 F1 1.000）；
  SC-006 冲突 21 passed；后端 `ruff`/`pyright`/`pytest`（160 passed）通过；
  前端 typecheck/lint/unit/build 通过。
- 签核范围：Mock Provider 冻结评测与确定性安全/冲突/DLP 门禁通过。
- 明确未纳入本次签核：真实模型验收样本拆分、部署容量评审、迁移显式 DDL 拆分。
  （T159 管理员紧急访问已于 2026-12-01 补充实现并通过审计测试，见末节。）
- 待决契约问题：`agent.message.completed` 的 `content` 字段（见前节观察），
  不影响当前前端（REST 快照刷新），但需在契约修订时决定。

**T164 宪章复核（2026-12-01，收尾轮）**

- 复核方式：逐条对照宪章 v1.0.1 与 `plan.md` Constitution Check，并用实跑/查询补充证据。
  2026-12-01 经用户授权，已对 `plan.md` 追加纯状态复核记录（未修改设计内容与
  Constitution Check 表格）；复核结论记录于本节。
- I 证据优先：PASS——证据链测试（`test_worker_pipeline`、需求动作契约）与冻结评测覆盖。
- II 状态分离：PASS——三列独立 + CHECK；确认不改制度核验（契约测试）；报告按状态分类。
- III 后端事实源：PASS——RLS（`test_rls`）、租约/fencing（`test_lease_fencing`、
  `test_worker_kill`）、Outbox、不可变报告快照。
- IV LLM 受控：PASS——严格 Schema/区间校验单测；安全矩阵证明恶意提案不能执行命令；
  `llm_calls` 记录 Prompt 版本/Hash（集成测试）。
- V 隐私/隔离：PASS——DLP 冻结集 10 passed；RLS 8 passed；跨租户/租户头覆盖用例通过；
  新增 `tests/security/test_logging_redaction.py`（3 passed：敏感键置 `[REDACTED]`、
  非白名单键丢弃、白名单不含敏感字段名）。手工核验数据库：`app_runtime` 非 Superuser、
  无 `BYPASSRLS`、不拥有 public 关系，参考表 `SELECT=True` / `INSERT=False`。
- VI 可追溯/快照：PASS（除已知缺口）——审计覆盖登录/确认/纠正/核验/报告/删除链；
  版本只追加、报告快照不可变。管理员紧急访问（T159）已于 2026-12-01 经批准实现，
  宪章 VI 的全部条目现已满足（见末节）。
- VII 分层：PASS——`domain/` 无 FastAPI/SQLAlchemy/Celery/LLM SDK 导入；`apps/api/`
  无 analyzer 调用；所有迁移含 `downgrade`。
- VIII 测试与门禁：PASS——冻结评测意图 1.000 / 关键字段 F1 1.000；SC-006 冲突六类
  21 passed；SC-013 DLP 10 passed；全量 163 passed。
- **T164 已勾选**：经用户授权，已对 `plan.md` 追加 2026-12-01 纯状态复核记录
  （未修改设计内容与 Constitution Check 表格）。

**已验证（本轮：文档收尾 T155/T163/T164）**

- T155：新增 `docs/runbooks/backup_restore.md`——备份对象与角色隔离（不用 `app_runtime`）、
  每日全量 + WAL/PITR、待院方确认的 RPO/RTO 试点基线、`pg_dump`/`pg_restore` 命令、
  恢复后结构/RLS/报告 Hash 校验与演练清单。
- T163：新增 `docs/api.md`（已实现 `/api/v1` 端点、认证/幂等/版本/错误码/授权/SSE）；
  更新 `README.md`（最终验证状态 163 passed、冻结评测 1.000/1.000、E2E/负载、已知限制）
  与 `docs/architecture.md`（新增“验证与运维”节）。
- T164：`plan.md` 追加纯状态复核记录；逐条宪章结论见上节；`tasks.md` 勾选 T164。
- 已验证：文档内相对链接指向的文件均存在（README / architecture / api / runbook / contracts）；
  后端门禁 `ruff` 0 / `pyright` 0 / `pytest` 163 passed（文档变更不影响代码）。
- 未验证 / 未覆盖：
  - 本 runbook 的 RPO/RTO 为试点基线建议，需医院 IT 与业务负责人书面确认；
    未执行真实恢复演练（需院方环境与备份存储）。
  - T159 于 2026-12-01 完成；真实模型验收样本拆分、部署容量评审、
    迁移显式 DDL 拆分仍待办。

**任务对账（2026-12-01）**

- 逐项核对后勾选 140 项；T159 随后经批准实现并勾选。Phase 11（Convergence）追加
  10 项：8 项完成，T171/T175 等待院方输入（当前 **176 checked / 2 blocked**）。
- 合并实现说明（路径与任务原文不同，但功能已实现并有测试/门禁覆盖）：
  - T012–T016：迁移合并为 `0001_initial_schema.py` + `0002_rls_policies.py`，
    由 `tests/integration/test_migrations.py` / `test_rls.py` 覆盖。
  - T019–T021/T049–T052：消息/证据实体由 ORM 模型 + 领域枚举承载（无
    `domain/message|evidence/entities.py`）；需求实体在 `domain/requirement/entities.py`；
    仓储按合并文件实现。
  - T034/T040：契约 Schema 位于 `specs/.../contracts/`；测试夹具集中在
    `tests/conftest.py` 与 `tests/integration/helpers/`。
  - 前端任务（T064–T067、T080–T083、T090–T095、T108–T111、T123–T126、
    T137–T139、T148–T151）：按功能合并在少量组件中（`Badges.tsx`、
    `RequirementDetail.tsx`、`AnalysisPanel.tsx`、`DialogueControls.tsx`、
    `ConflictPanel.tsx`、`ReportPanel.tsx`、`SessionListPage.tsx`、`WorkspacePage.tsx`）。
  - T154：`metrics.py` 新增 worker/lease、SSE、DB 指标；API/Worker/LLM/SSE/DB
    入口已接线，`tests/unit/test_metrics.py` 覆盖。
- 本轮补齐的缺失测试（10 个任务文件）：T045、T069、T084、T085、T097、T098、
  T113、T128、T140、T141；其中 T098 发现并修复 `LISTENING --RESUME-->` 非法转换
  （RESUME 在 LISTENING 应映射 `STOP_LISTENING`）。
- 本轮补齐的前端缺口：T064（类型/来源/更新时间筛选）、T110（上移/下移重排）、
  T111（恢复/结束确认）、T126（冲突/跟进筛选与需求联动）、T139（最终报告未决提醒）。
- 门禁：后端 `ruff` 0 / `pyright` 0 / `pytest` 174 passed；前端
  `typecheck`/`lint`（0 errors）/`test:unit`（6 passed）/`build` 通过。

**T159 已实现：管理员紧急访问（2026-12-01 经用户批准）**

- 数据模型：新增 `emergency_access_requests`（迁移 0003，tenant-owned +
  ENABLE/FORCE RLS；幂等键唯一、审批职责分离 CHECK、15 分钟单次授权字段）。
- 端点：创建申请、查询、审批/驳回、执行；`PLATFORM_ADMIN` 专属，审批人必须不同于申请人。
- 执行：仅批准后 15 分钟内单次只读；支持 SESSION（会话+消息）、REQUIREMENT
  （详情/证据/版本）、REPORT（快照/Markdown）；成功或过期/资源不存在时状态置
  `EXPIRED` 并写 `admin.emergency_access` 审计（`result_status` + `source_ip`）。
- 契约与文档：`contracts/rest-api.md` §2.8、`data-model.md` §3.5/§4、`docs/api.md` §2.7
  已更新；MVP 约束：平台管理员需对目标租户有有效成员关系（RLS）。
- 测试：
  - `tests/contract/test_admin_emergency_access.py`（5 passed）：角色拒绝、幂等、
    职责分离、审批/驳回、单次执行、过期拒绝与审计。
  - `tests/security/test_audit.py`：新增 `admin.emergency_access` 成功审计断言
    （`result_status=SUCCESS`、`source_ip` 非空）。
  - `tests/unit/test_event_service.py`：`agent.message.completed` 保留 `content`，
    其他事件仍剥离 `content`/凭据。
  - `tests/integration/test_migrations.py` / `test_rls.py`：0003 通过，新表 RLS 生效。
- 门禁：`ruff` 0 / `pyright` 0 / `pytest` **182 passed**；前端门禁不变。
- 宪章 VI 全部条目已满足；`agent.message.completed.content` 契约决策已落实。

**未验证 / 未覆盖**

- T171/T175 阻塞：真实模型验收样本与评测跑、真实模型延迟与容量/RPO/RTO 评审
  需院方输入；按 2026-12-01 决定跳过。
- 迁移显式 DDL 基线：决策已记录于 `plan.md`；生产冻结前仍需生成并复验（不阻塞 MVP）。
- T159 的跨租户无成员关系紧急访问不在 MVP（当前要求平台管理员对目标租户有有效成员关系）。

## Phase 11: Convergence

- [x] T167 Include before/after version numbers and changed field values in CHANGE reports (snapshot + Markdown) per FR-028 (partial)
- [x] T168 Expose a session scope/scenario change path that calls `SessionService.apply_scope_change` and recalculates affected question nodes per FR-026 (partial)
- [x] T169 Create `EXTERNAL_CONFIRMATION` follow-ups from `EXTERNAL_CONFIRMATION_REQUIRED` risk flags per FR-020 (partial)
- [x] T170 Render requirement scope and analysis risk flags in report Markdown/snapshot per FR-031 (partial)
- [ ] T171 Add a real-provider acceptance evaluation harness and manifest loader; freeze the acceptance sample set before pilot per SC-004/SC-005 (partial) — 阻塞：等待院方输入
- [x] T172 Audit Markdown report export/retrieval (and clarify preview vs export) with `result_status`/`source_ip` per FR-037 (partial)
- [x] T173 Replace metadata-bound migrations `0001`/`0003` with an explicit DDL snapshot before production freeze per plan: migration decision (partial)
- [x] T174 Measure report-generation P95 against the SC-010 30s target in `tests/performance/` per SC-010 (partial)
- [ ] T175 Measure SC-009 real-provider latency (P95 ≤8s) and record the SC-012 capacity review per SC-009/SC-012 (partial) — 阻塞：等待院方输入
- [x] T176 Add a security test for UNIT_MANAGER out-of-scope session access per FR-040 (partial)

> T171/T175 阻塞：等待院方提供真实模型验收样本与容量/RPO/RTO 评审；按用户 2026-12-01 决定跳过。

**Phase 11 实施记录（2026-12-01）**

- T167：CHANGE 报告按上次同类型快照比较版本，仅含已确认/待确认需求；快照与 Markdown
  输出 `V前 → V后` 与变更字段；`test_us6_reports` 覆盖。
- T168：`PATCH /sessions/{id}` 支持 `scenario_type` 与 `scope`；场景变化调用
  `apply_scope_change` 重算问题节点（`plan_revision` 递增）；范围变更受操作者授权约束
  （越界 403）；契约测试覆盖。
- T169：分析风险 `EXTERNAL_CONFIRMATION_REQUIRED` 现在生成幂等
  `EXTERNAL_CONFIRMATION` 待跟进项；`test_us3_analysis_panel` 覆盖。
- T170：报告快照与 Markdown 增加适用范围与分析风险标记；`test_us6_reports` 覆盖。
- T172：`GET /reports/{id}/markdown` 写 `report.exported` 审计
  （`result_status`/`source_ip`）；契约测试覆盖。
- T173：迁移决策记录于 `plan.md` 的 "Migration Decision (2026-12-01)"
  （保留 0001/0003 metadata 绑定，生产冻结前生成显式 DDL 基线）。
- T174：新增 `tests/performance/test_report_p95.py`，10 次报告生成 P95 ≤30s。
- T176：新增 UNIT_MANAGER 越界会话访问安全测试（404）。
- 未完成：T171（真实模型验收样本/评测跑）与 T175（真实模型延迟/容量评审）阻塞于
  院方输入，按决定跳过。
- 门禁：`ruff` 0 / `pyright` 0 / `pytest` **187 passed**；前端本轮无改动，保持上次全绿。

## Phase 12: Convergence

- [x] T177 Restrict CHANGE reports to conflicts and follow-ups that changed since the previous same-type snapshot (use `resolved_at`/`updated_at`, not only `created_at`/status) per FR-028 (partial)

**Phase 12 实施记录（2026-12-01）**

- T177：CHANGE 报告仅包含自上次同类型快照以来发生变化（按 `updated_at`）的冲突与
  待跟进项；已解决/取消的变更会被纳入，未变化的开放项不再重复；`test_us6_reports`
  覆盖冲突与跟进两条路径。
- 门禁：`ruff` 0 / `pyright` 0 / `pytest` **189 passed**；前端本轮无改动。

## Phase 13: Convergence

- [x] T178 Enforce CAMPUS/DEPARTMENT/ORG_UNIT membership scopes (including label-only session scopes) on session creation, read/write and scope updates, with tests per FR-040 (partial)

**Phase 13 实施记录（2026-12-01）**

- T178：范围授权覆盖 `CAMPUS`/`DEPARTMENT`/`ORG_UNIT`；`org_unit_labels` 经 MVP 演示字典
  映射为 codes（普通病区→WARD_GENERAL 等），未知标签对有 `ORG_UNIT` 授权的用户拒绝；
  创建会话也校验 scope（越界 403）。新增 `tests/unit/test_authorization_scope.py` 与
  label/创建安全测试。
- 未覆盖：院方正式组织字典（当前为演示映射，未知标签对受限用户安全拒绝）。
- 门禁：`ruff` 0 / `pyright` 0 / `pytest` **194 passed**；前端本轮无改动。
