# Data Model: 医院排班需求收集 Agent MVP

**Feature**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md) | **Research**: [research.md](./research.md)

**Source of truth**: 技术方案 V2.0 第 9 章（字段字典与 DDL）、第 4 章（状态机）、第 5 章（模板与冲突）。本文件把设计基线收敛为可执行的数据模型；正式 DDL 以 Alembic 迁移为准。

---

## 1. 建模约定

| 项目 | 规则 |
|---|---|
| 主键 | UUID v4，由应用生成；禁止连续整数暴露业务规模 |
| 租户 | 所有 tenant-owned 业务表含 `tenant_id UUID NOT NULL`；关键关系使用 `(tenant_id, id)` 组合唯一键与组合外键。系统级参考表（`tenants`、`users`、`role_definitions`、`question_template_versions`）按受控全局表管理，不参与租户 RLS；全局表由 `app_migrator`/受控种子写入，`app_runtime` 仅 SELECT，变更写 `audit_events` |
| 时间 | `timestamptz`，数据库统一 UTC；展示按租户/用户时区转换 |
| 枚举 | `varchar + CHECK` 或受控字典表；变更走 Alembic，禁止代码随意扩展 |
| JSON | `jsonb` 只承载变化频繁/低频查询字段；核心查询字段必须列化 |
| 删除 | 业务撤回用状态；用户/租户停用用 `status`；证据、确认、审计不物理删除 |
| 乐观锁 | `sessions.revision`、`sessions.question_plan_revision`、`requirements.current_version` |
| 序号 | `input_seq`（仅 USER）、`message_order`（全部消息）、`event_seq`（Session 内单调递增），三者不可互相替代 |
| 版本 | `requirement_versions`、`report_snapshots`、`question_template_versions` 只追加不覆盖 |
| 审计 | 关键写操作追加 `audit_events`；before/after 先脱敏 |
| RLS | 所有 tenant-owned 表启用 `ENABLE/FORCE ROW LEVEL SECURITY`；应用账号非 Owner/Superuser/BYPASSRLS |

---

## 2. 关系概览

```mermaid
erDiagram
  TENANTS ||--o{ TENANT_MEMBERSHIPS : has
  USERS ||--o{ TENANT_MEMBERSHIPS : joins
  TENANT_MEMBERSHIPS ||--o{ MEMBERSHIP_ROLE_ASSIGNMENTS : granted
  TENANT_MEMBERSHIPS ||--o{ MEMBERSHIP_SCOPES : scoped
  SESSIONS ||--o{ MESSAGES : contains
  MESSAGES ||--o{ MESSAGE_ANALYSES : analyzed_as
  MESSAGE_ANALYSES ||--o{ EXTRACTED_FIELDS : extracts
  MESSAGES ||--o{ PROCESSING_JOBS : queued
  SESSIONS ||--o{ REQUIREMENTS : ledger
  REQUIREMENTS ||--o{ REQUIREMENT_VERSIONS : versioned
  REQUIREMENT_VERSIONS ||--o{ REQUIREMENT_FIELD_VALUES : fields
  REQUIREMENTS ||--o{ EVIDENCES : evidenced_by
  REQUIREMENT_VERSIONS ||--o{ REQUIREMENT_CONFIRMATIONS : confirmed
  REQUIREMENTS ||--o{ REQUIREMENT_STATUS_HISTORY : transitions
  REQUIREMENTS ||--o{ AUTHORITY_VERIFICATIONS : verified
  REQUIREMENTS ||--o{ FOLLOW_UPS : follow_up
  SESSIONS ||--o{ SESSION_QUESTION_NODES : plan
  QUESTION_TEMPLATE_VERSIONS ||--o{ SESSION_QUESTION_NODES : materializes
  SESSIONS ||--o{ CONFLICTS : detects
  CONFLICTS ||--o{ CONFLICT_REQUIREMENTS : links
  SESSIONS ||--o{ SESSION_EVENTS : emits
  SESSIONS ||--o{ REPORT_REQUESTS : requests
  REPORT_REQUESTS ||--o| REPORT_SNAPSHOTS : produces
  SESSIONS ||--o| SESSION_PROCESSING_LEASES : leased_by
  SESSIONS ||--o{ OUTBOX_EVENTS : outbox
  SESSIONS ||--o{ AUDIT_EVENTS : audited
```

---

## 3. 实体目录

### 3.1 租户、用户与权限

| 表 | 用途 | 关键字段 | 关键约束 |
|---|---|---|---|
| `tenants` | 医院租户 | `id`、`code`、`name`、`status`、`timezone` | `code` 唯一；`status` ACTIVE/DISABLED |
| `users` | 用户身份 | `id`、`external_issuer`、`external_subject`、`display_name`、`email`、`status` | `(external_issuer, external_subject)` 唯一；业务岗位不等于系统角色 |
| `tenant_memberships` | 租户成员关系 | `id`、`tenant_id`、`user_id`、`status`、`joined_at` | `(tenant_id, user_id)` 唯一；`(tenant_id, id)` 唯一供组合外键 |
| `role_definitions` | 系统角色定义 | `id`、`role_code`、`display_name`、`role_category` | `role_code` 受控；与业务岗位解耦 |
| `membership_role_assignments` | 角色授予/撤销 | `id`、`tenant_id`、`membership_id`、`role_code`、`granted_by`、`granted_at`、`revoked_at` | 不存逗号分隔角色数组；每次授予/撤销留痕 |
| `membership_scopes` | 数据范围授权 | `id`、`tenant_id`、`membership_id`、`scope_type`、`scope_code`、`valid_from`、`valid_to` | 院区/科室/病区等范围；字典来自医院配置 |

**角色基线**：`BUSINESS_USER`、`UNIT_MANAGER`、`POLICY_VERIFIER`、`PROJECT_EDITOR`、`TENANT_ADMIN`、`PLATFORM_ADMIN`。

### 3.2 Session、Message 与 Analysis

| 表 | 用途 | 关键字段 | 关键约束 |
|---|---|---|---|
| `sessions` | 一次需求收集过程 | `id`、`tenant_id`、`created_by`、`title`、`scenario_type`、`template_code`、`template_version`、`declared_business_role`、`scope_json`、`status`、`revision`、`question_plan_revision`、`next_input_seq`、`next_process_input_seq`、`next_message_order`、`next_event_seq`、`processing_blocked_message_id`、`processing_block_reason`、`closed_at` | 各序号/版本单调递增；`(tenant_id, id)` 唯一；`status` 为 Session 枚举 |
| `messages` | 对话消息 | `id`、`tenant_id`、`session_id`、`input_seq`、`message_order`、`sender_type`、`actor_user_id`、`content_redacted`、`content_status`、`processing_status`、`idempotency_key`、`accepted_at`、`processed_at` | `(session_id, message_order)` 唯一；USER 的 `input_seq` 部分唯一；只存脱敏正文 |
| `message_analyses` | 单条消息的一次解析尝试 | `id`、`tenant_id`、`message_id`、`attempt_no`、`analysis_status`、`schema_version`、`primary_intent`、`secondary_intents_json`、`proposal_json`、`model_provider`、`model_name`、`prompt_version`、`prompt_hash`、`base_session_revision` | `(message_id, attempt_no)` 唯一；保存脱敏结构化提案，不保存完整 Prompt/原始长响应 |
| `extracted_fields` | 抽取字段候选 | `id`、`tenant_id`、`analysis_id`、`dimension_code`、`field_code`、`raw_text`、`raw_value_json`、`normalized_value_json`、`value_type`、`unit_code`、`scope_json`、`constraint_type`、`confidence_level`、`field_status`、`source_start_utf16`、`source_end_utf16` | 区间 `>=0` 且 `end > start`；`field_code` 受 Field Catalog 校验 |
| `analysis_corrections` | 右侧字段纠正 | `id`、`tenant_id`、`analysis_id`、`extracted_field_id`、`old_value_json`、`new_value_json`、`reason`、`actor_user_id` | 追加式，不覆盖原始解析 |
| `analysis_feedback` | 解析正确/忽略/待复核反馈 | `id`、`tenant_id`、`analysis_id`、`actor_user_id`、`feedback_type`、`comment` | MARKED_CORRECT/IGNORED/NEEDS_REVIEW；不直接改需求确认状态 |

**序号语义**：
- `input_seq` 只分配给 USER 消息，Worker 按此顺序处理；助手消息不占用，避免序号空洞。
- `message_order` 分配给 USER/ASSISTANT/SYSTEM 全部展示消息，用于聊天排序。
- `event_seq` 在 Session 内单调递增，用于 SSE 重放。
- `next_process_input_seq` 只推进用户输入流。

### 3.3 Requirement、Field、Evidence、确认与跟进

| 表 | 用途 | 关键字段 | 关键约束 |
|---|---|---|---|
| `requirements` | 需求当前投影 | `id`、`tenant_id`、`session_id`、`display_no`、`requirement_type`、`dimension_code`、`status`、`authority_status`、`current_version`、`created_by`、`withdrawn_at` | `(tenant_id, session_id, display_no)` 唯一；`current_version >= 1` |
| `requirement_versions` | 需求版本（只追加） | `id`、`tenant_id`、`requirement_id`、`version_no`、`title`、`description`、`scope_json`、`constraint_type`、`priority`、`priority_status`、`content_snapshot_json`、`change_type`、`change_reason`、`source_message_id`、`changed_by` | `(requirement_id, version_no)` 唯一；不更新历史版本；`priority_status=AI_SUGGESTED` 时必须标注为建议 |
| `requirement_field_values` | 版本内结构化字段 | `id`、`tenant_id`、`requirement_id`、`version_no`、`field_code`、`ordinal`、`raw_value_json`、`normalized_value_json`、`value_type`、`unit_code`、`constraint_type`、`scope_json`、`source_extracted_field_id`、`field_status` | `(requirement_id, version_no, field_code, ordinal)` 唯一；组合外键引用版本 |
| `evidences` | 需求证据 | `id`、`tenant_id`、`requirement_id`、`requirement_version_no`、`evidence_type`、`source_message_id`、`source_analysis_id`、`source_extracted_field_id`、`source_start_utf16`、`source_end_utf16`、`quote_redacted`、`actor_user_id` | 区间校验同 `extracted_fields`；`AI_SUGGESTION` 不得作为确认依据 |
| `requirement_confirmations` | 用户确认事件 | `id`、`tenant_id`、`requirement_id`、`version_no`、`confirmed_by`、`confirmation_method`、`confirmation_note` | `(requirement_id, version_no)` 唯一；只绑定被确认版本 |
| `requirement_status_history` | 状态变更历史 | `id`、`tenant_id`、`requirement_id`、`version_no`、`from_status`、`to_status`、`reason_code`、`actor_type`、`actor_user_id`、`source_message_id` | 每次状态变更追加；当前状态只是投影 |
| `authority_verifications` | 制度核验记录 | `id`、`tenant_id`、`requirement_id`、`version_no`、`verifier_user_id`、`verifier_role`、`source_evidence_id`、`scope_json`、`effective_from`、`effective_to`、`verification_result`、`note` | 独立 API/权限/表；仅 `POLICY_VERIFIER` 在授权范围可写 |
| `follow_ups` | 待跟进事项 | `id`、`tenant_id`、`requirement_id`、`follow_up_type`、`todo`、`responsible_role`、`owner_user_id`、`due_date`、`dependency_material`、`status` | 负责人/日期/依赖材料可为 NULL；不得由 AI 编造 |

**证据类型语义**：
- `USER_MESSAGE`：脱敏消息中的可定位片段。
- `USER_CONFIRMATION`：用户确认动作，必须绑定版本与确认人。
- `AUTHORIZED_DOCUMENT`：**本期仅表示制度依据文本引用**（名称/文号/版本/条款/院内链接），不存文件、不解析文档。
- `AUTHORIZED_SYSTEM`：经授权的系统来源引用。
- `AI_SUGGESTION`：AI 推断候选，**不得作为确认依据**。

### 3.4 模板、问题节点与冲突

| 表 | 用途 | 关键字段 | 关键约束 |
|---|---|---|---|
| `question_template_versions` | 已发布问题模板 | `id`、`template_code`、`version`、`content_json`、`content_hash`、`status`、`published_by`、`published_at` | `(template_code, version)` 唯一；已发布不可覆盖 |
| `session_question_nodes` | Session 物化的问题节点 | `id`、`tenant_id`、`session_id`、`template_code`、`template_version`、`question_id`、`dimension_code`、`status`、`priority`、`position`、`answer_coverage_json`、`updated_at` | `(session_id, question_id)` 唯一；运行时状态只在此表 |
| `conflicts` | 冲突记录 | `id`、`tenant_id`、`session_id`、`conflict_type`、`impact_level`、`description`、`detector_type`、`status`、`resolution_question`、`resolution_summary`、`resolved_by`、`resolved_at` | 同一 Session 可有多个未决冲突；不自动裁决 |
| `conflict_requirements` | 冲突与需求的版本关联 | `tenant_id`、`conflict_id`、`requirement_id`、`requirement_version_no`、`status_before_conflict`、`evidence_id` | 复合主键/唯一约束；冲突双方与版本可还原 |

**冲突枚举基线**（Phase 0 冻结）：
- `conflict_type`：`VALUE_CONFLICT`、`TIMING_CONFLICT`、`ROLE_CONFLICT`、`SEVERITY_CONFLICT`、`SEMANTIC_CONFLICT`。
- `impact_level`：`HIGH`、`MEDIUM`、`LOW`。
- `detector_type`：`DETERMINISTIC`、`SEMANTIC`。
- `status`：`OPEN`、`RESOLVED`。

### 3.5 Worker、Outbox、Event、Report、Audit、Deletion

| 表 | 用途 | 关键字段 | 关键约束 |
|---|---|---|---|
| `processing_jobs` | 消息处理任务 | `id`、`tenant_id`、`session_id`、`message_id`、`job_type`、`status`、`payload_json`、`attempts`、`max_attempts`、`next_retry_at`、`last_error_code`、`started_at`、`finished_at` | `(message_id, job_type)` 唯一；`payload_json` 仅存非敏感参数 |
| `session_processing_leases` | 单 Session 租约 | `tenant_id`、`session_id`、`lease_owner`、`lease_until`、`fencing_token`、`updated_at` | `(tenant_id, session_id)` 主键；只协调同一 Session |
| `outbox_events` | 事务性 Outbox | `id`、`tenant_id`、`aggregate_type`、`aggregate_id`、`event_type`、`payload_json`、`published_at`、`attempts`、`next_retry_at` | 未发布事件扫描索引；事件数据脱敏 |
| `session_events` | SSE 事件事实源 | `id`、`tenant_id`、`session_id`、`event_seq`、`event_type`、`payload_json` | `(session_id, event_seq)` 唯一 |
| `report_requests` | 报告请求与输入屏障 | `id`、`tenant_id`、`session_id`、`requested_by`、`report_type`、`requested_after_input_seq`、`idempotency_key`、`status`、`report_snapshot_id` | `(tenant_id, session_id, idempotency_key)` 唯一；请求不等于已生成 |
| `report_snapshots` | 不可变报告快照 | `id`、`tenant_id`、`session_id`、`report_type`、`report_version`、`snapshot_revision`、`snapshot_json`、`snapshot_hash`、`content_md`、`content_hash`、`status`、`generated_by` | `(session_id, report_type, report_version)` 唯一；快照/内容只追加 |
| `audit_events` | 追加式审计 | `id`、`tenant_id`、`actor_user_id`、`action`、`resource_type`、`resource_id`、`request_id`、`result_status`、`source_ip`、`before_json_redacted`、`after_json_redacted` | 只追加；before/after 先脱敏；`source_ip` 是否记录按医院策略 |
| `deletion_requests` | 受控删除请求与执行记录 | `id`、`tenant_id`、`requested_by`、`resource_type`、`resource_ids_json`、`reason`、`legal_basis`、`retention_policy_version`、`status`、`approval_note`、`approved_by`、`approved_at`、`rejection_reason`、`rejected_by`、`rejected_at`、`executed_by`、`executed_at`、`result_json`、`idempotency_key`、`created_at`、`updated_at` | `(tenant_id, id)` 唯一；`(tenant_id, requested_by, idempotency_key)` 唯一；状态只按 §5.6 转换；`approved_by <> requested_by`、`executed_by <> requested_by`；仅允许内容类删除，证据/确认/审计不物理删除 |
| `emergency_access_requests` | 管理员紧急访问申请、审批与单次执行 | `id`、`tenant_id`、`resource_type`、`resource_id`、`reason`、`requested_by`、`approved_by`、`status`、`decision_note`、`decided_at`、`granted_at`、`expires_at`、`executed_by`、`executed_at`、`idempotency_key`、`created_at`、`updated_at` | `(tenant_id, id)` 唯一；`(tenant_id, requested_by, idempotency_key)` 唯一；`status`：`PENDING_APPROVAL`→`APPROVED`/`REJECTED`，`APPROVED`→`EXPIRED`（执行或到期）；`approved_by <> requested_by`；批准后 15 分钟、单次只读；tenant-owned + RLS |
| `llm_calls` | 模型调用运营元数据 | `id`、`tenant_id`、`message_id`、`analysis_id`、`provider`、`model`、`prompt_version`、`prompt_hash`、`schema_version`、`input_tokens`、`output_tokens`、`latency_ms`、`status`、`error_code` | 不记录完整原文/密钥 |

---

## 4. 枚举基线

| 枚举 | 值 | 说明 |
|---|---|---|
| `requirement_type` | `PAIN_POINT`、`GOAL`、`FUNCTIONAL`、`BUSINESS_RULE`、`WORKFLOW`、`CONSTRAINT`、`DATA`、`PERMISSION`、`INTEGRATION`、`REPORT`、`NFR`、`ASSUMPTION` | 回答“这是什么内容” |
| `requirement.status` | `RECORDED`、`TO_CLARIFY`、`TO_CONFIRM`、`CONFIRMED`、`FOLLOW_UP`、`CONFLICT`、`DEFERRED`、`SKIPPED`、`NOT_APPLICABLE`、`WITHDRAWN` | 回答“处理到哪一步” |
| `requirement.authority_status` | `NOT_REQUIRED`、`TO_VERIFY`、`SOURCE_PROVIDED`、`AUTHORIZED_VERIFIED` | 回答“是否经过正式制度核验” |
| `session.status` | `INIT`、`COLLECTING`、`LISTENING`、`CLARIFYING`、`REVIEWING`、`REPORT_READY`、`PAUSED`、`CLOSED` | 与需求状态独立 |
| `message.processing_status` | `RECEIVED`、`QUEUED`、`PROCESSING`、`RETRY_WAIT`、`COMPLETED`、`FAILED_FINAL`、`SKIPPED_PROCESSING` | `BLOCKED_PRIVACY` 是 API 拒绝结果，不创建 Message，故不入库枚举 |
| `processing_jobs.status` | `QUEUED`、`RUNNING`、`RETRY_WAIT`、`SUCCEEDED`、`FAILED_FINAL`、`CANCELLED` | **决策**：初始态统一为 `QUEUED`（以 DDL 为准），并保留 `CANCELLED` 终态 |
| `question_node.status` | `NOT_STARTED`、`READY`、`ASKED`、`ENOUGH_INFO`、`DEFERRED`、`SKIPPED`、`NOT_APPLICABLE`、`BLOCKED` | `NOT_APPLICABLE` 必须用户确认或确定性规则命中 |
| `message.sender_type` | `USER`、`ASSISTANT`、`SYSTEM` | SYSTEM 不占 `input_seq` |
| `message.content_status` | `SAFE`、`REDACTED` | 只存脱敏正文 |
| `analysis_status` | `SUCCEEDED`、`FAILED`、`REJECTED` | 每次尝试一行 |
| `constraint_type` | `HARD`、`SOFT`、`UNDETERMINED` | 无法判断时主动澄清 |
| `confidence_level` | `HIGH`、`MEDIUM`、`LOW` | 仅供提示，不得用于自动确认 |
| `value_type` | `STRING`、`INTEGER`、`DECIMAL`、`BOOLEAN`、`DATE`、`TIME`、`RANGE`、`OBJECT`、`ARRAY` | 字段值类型 |
| `field_status` | `RECORDED`、`TO_CONFIRM`、`TO_CLARIFY`、`FOLLOW_UP` | 抽取字段状态 |
| `evidence_type` | `USER_MESSAGE`、`USER_CONFIRMATION`、`AUTHORIZED_DOCUMENT`、`AUTHORIZED_SYSTEM`、`AI_SUGGESTION` | `AUTHORIZED_DOCUMENT` 仅文本引用 |
| `confirmation_method` | `WEB_BUTTON`、`EXPLICIT_TEXT`、`REVIEW_WORKFLOW` | 确认动作来源 |
| `priority_status` | `AI_SUGGESTED`、`USER_CONFIRMED`、`PROJECT_LEAD_CONFIRMED` | AI 建议优先级必须保持建议状态，直到用户或项目负责人确认 |
| `report_type` | `STAGE`、`FINAL`、`CHANGE` | 阶段/最终/变更报告 |
| `report_request.status` | `QUEUED`、`WAITING_BARRIER`、`GENERATING`、`SUCCEEDED`、`FAILED` | 请求生命周期 |
| `follow_up_type` | `AUTHORITY_SOURCE`、`EXTERNAL_CONFIRMATION`、`DATA_MISSING`、`SCOPE_CONFIRMATION` | 待跟进原因基线（Phase 0 冻结） |
| `follow_up.status` | `OPEN`、`RESOLVED`、`CANCELLED` | 待跟进生命周期 |
| `audit_events.result_status` | `SUCCESS`、`FAILURE`、`DENIED` | 审计结果 |
| `deletion_request.status` | `PENDING_APPROVAL`、`APPROVED`、`REJECTED`、`EXECUTING`、`SUCCEEDED`、`FAILED` | 受控删除状态机；终态为 `REJECTED`/`SUCCEEDED`/`FAILED` |
| `deletion_request.resource_type` | `MESSAGE_CONTENT`、`REPORT_CONTENT`、`SESSION_CONTENT` | 只允许删除/脱敏内容；证据、确认、审计、撤回需求不可删除 |
| `emergency_access_requests.status` | `PENDING_APPROVAL`、`APPROVED`、`REJECTED`、`EXPIRED` | 管理员紧急访问：另一名平台管理员审批，批准后 15 分钟单次执行 |
| `emergency_access_requests.resource_type` | `SESSION`、`REQUIREMENT`、`REPORT` | 紧急访问的业务资源类型 |
| `report_snapshot.status` | `READY`、`REVOKED` | 快照状态 |
| `actor_type` | `USER`、`AGENT`、`SYSTEM` | 状态历史操作者 |
| `role_code` | `BUSINESS_USER`、`UNIT_MANAGER`、`POLICY_VERIFIER`、`PROJECT_EDITOR`、`TENANT_ADMIN`、`PLATFORM_ADMIN` | 系统角色 |
| `intent` | `ANSWER`、`ASK_CLARIFICATION`、`ADD_REQUIREMENT`、`MODIFY_REQUIREMENT`、`WITHDRAW_REQUIREMENT`、`SKIP`、`DEFER`、`REORDER`、`PAUSE_LISTEN`、`RESUME`、`REPORT`、`OFF_TOPIC`、`SENSITIVE_PRIVACY`、`OUT_OF_SCOPE`、`PRODUCT_HELP`、`CONFIRM_REQUIREMENT` | 以技术方案 3.3 为准；示例中的 `PAUSE_LISTENING`/`DEFER_DIMENSION` 视为非规范别名，契约与代码使用本表 |

**17 个维度代码基线**（Phase 0 随模板冻结；中文名保持 PRD 原顺序）：

| # | `dimension_code` | 中文名 |
|---:|---|---|
| 1 | `GOAL_SCOPE` | 目标与范围 |
| 2 | `ROLES_DECISION` | 用户角色与决策关系 |
| 3 | `ORG_UNITS` | 组织与排班单元 |
| 4 | `CURRENT_PROCESS_PAIN_POINTS` | 现状流程与痛点 |
| 5 | `STAFF_QUALIFICATIONS` | 人员与资质 |
| 6 | `SCHEDULE_CYCLE_SHIFTS` | 排班周期与班次 |
| 7 | `STAFFING_COVERAGE` | 人员配置/覆盖需求 |
| 8 | `HARD_CONSTRAINTS` | 硬性约束 |
| 9 | `SOFT_PREFERENCES_FAIRNESS` | 软性偏好与公平性 |
| 10 | `AVAILABILITY_LEAVE` | 可用性与请休假 |
| 11 | `SCHEDULING_WORKFLOW` | 排班工作流 |
| 12 | `EXCEPTIONS_CHANGES` | 异常与变更 |
| 13 | `PERMISSIONS_AUDIT_NOTIFICATIONS` | 权限、审计与通知 |
| 14 | `DATA_INTEGRATIONS` | 数据与系统集成 |
| 15 | `REPORTS_METRICS` | 报表与指标 |
| 16 | `NON_FUNCTIONAL_ROLLOUT` | 非功能与上线 |
| 17 | `PRIORITY_ACCEPTANCE` | 优先级与验收 |

---

## 5. 状态机

### 5.1 Session

| 当前状态 | 事件 | 目标状态 | 校验/动作 |
|---|---|---|---|
| `INIT` | 目标/范围初步识别 | `COLLECTING` | 记录场景与初始计划 |
| `COLLECTING` | 用户要求先听 | `LISTENING` | 消息仍解析，不自动追问 |
| `LISTENING` | 用户明确继续 | `COLLECTING`/`CLARIFYING` | 有阻塞澄清则进入 `CLARIFYING` |
| `COLLECTING` | 发现关键模糊/冲突 | `CLARIFYING` | 设置优先澄清节点 |
| `CLARIFYING` | 已澄清或转待跟进 | `COLLECTING` | 记录澄清结果 |
| `COLLECTING` | 请求阶段总结 | `REVIEWING` | 不自动完成收集 |
| `REVIEWING` | 用户补充/修正 | `COLLECTING`/`CLARIFYING` | 保留变更历史 |
| `REVIEWING`/`COLLECTING` | 报告生成成功 | `REPORT_READY` | 存快照与版本 |
| `REPORT_READY` | 用户追加需求 | `COLLECTING`/`CLARIFYING` | 旧报告不变 |
| `COLLECTING`/`LISTENING`/`PAUSED` | 用户暂停 | `PAUSED` | 停止自动追问 |
| `PAUSED` | 用户恢复 | `COLLECTING`/`CLARIFYING` | 按未解决事项决定 |
| `COLLECTING`/`PAUSED`/`REPORT_READY` | 用户结束 | `CLOSED` | 检查未决项并提示；允许带未决事项结束 |
| `CLOSED` | 重新开启 | `COLLECTING` | 须明确授权操作并审计 |

**规则**：`LISTENING`（只解析不追问）与 `PAUSED`（只接受控制命令）不可合并；`REPORT_READY` 不是结束状态。

### 5.2 Requirement

| 当前状态 | 可转换状态 | 触发条件 |
|---|---|---|
| `RECORDED` | `TO_CLARIFY`、`TO_CONFIRM`、`FOLLOW_UP`、`DEFERRED`、`SKIPPED`、`NOT_APPLICABLE`、`WITHDRAWN` | 字段完整性、用户控制或明确撤回 |
| `TO_CLARIFY` | `TO_CONFIRM`、`FOLLOW_UP`、`DEFERRED`、`WITHDRAWN` | 澄清完成或需外部确认 |
| `TO_CONFIRM` | `CONFIRMED`、`TO_CLARIFY`、`FOLLOW_UP`、`DEFERRED`、`WITHDRAWN`、`CONFLICT` | 当前版本明确确认或出现冲突 |
| `CONFIRMED` | `CONFLICT`、`TO_CONFIRM`、`WITHDRAWN` | 新信息推翻、重大变更或撤回 |
| `FOLLOW_UP` | `TO_CLARIFY`、`TO_CONFIRM`、`DEFERRED`、`WITHDRAWN`、`CONFLICT` | 外部材料/角色跟进结果到达 |
| `CONFLICT` | `TO_CONFIRM`、`TO_CLARIFY`、`FOLLOW_UP`、`WITHDRAWN` | 冲突显式解决，进入重新确认 |
| `DEFERRED` | `RECORDED`、`TO_CLARIFY`、`TO_CONFIRM`、`WITHDRAWN` | 用户重新打开 |
| `SKIPPED` | `RECORDED`、`WITHDRAWN` | 用户重新打开或撤回 |
| `NOT_APPLICABLE` | `RECORDED`、`WITHDRAWN` | 用户重新界定范围 |
| `WITHDRAWN` | 无直接复活 | 重新提出时创建新事项并关联旧事项 |

**硬规则**：任何路径都不得自动进入 `CONFIRMED`；确认不改变 `authority_status`；冲突解除后默认回 `TO_CONFIRM`/`TO_CLARIFY`，不得恢复历史 `CONFIRMED`。

### 5.3 Message 与 ProcessingJob

```text
Message: RECEIVED → QUEUED → PROCESSING → COMPLETED
                              ↘ RETRY_WAIT → PROCESSING
                              ↘ FAILED_FINAL（保留消息与失败原因）
                              ↘ SKIPPED_PROCESSING（二次确认后推进序号）
```

```text
Job: QUEUED → RUNNING → SUCCEEDED
              ↘ RETRY_WAIT → RUNNING
              ↘ FAILED_FINAL
              ↘ CANCELLED（未执行/取消）
```

**决策**：Job 初始态统一为 `QUEUED`；技术方案 4.3 的 `PENDING` 视为同义旧值，迁移与代码不采用。

### 5.4 QuestionNode

`NOT_STARTED → READY → ASKED → ENOUGH_INFO`；可进入 `DEFERRED`、`SKIPPED`、`NOT_APPLICABLE`、`BLOCKED`。`ENOUGH_INFO` 只表示该维度字段覆盖达到完成条件，不代表需求已确认；`DEFERRED/SKIPPED` 不得自动进入 `ENOUGH_INFO`。

### 5.5 Report

`QUEUED → WAITING_BARRIER → GENERATING → SUCCEEDED`；失败为 `FAILED`。快照生成后 `READY`；撤销为 `REVOKED`，不覆盖历史内容。

### 5.6 DeletionRequest

`PENDING_APPROVAL → APPROVED/REJECTED`；`APPROVED → EXECUTING → SUCCEEDED/FAILED`。`REJECTED`、`SUCCEEDED`、`FAILED` 为终态。所有转换校验 `expected_status` 并写 `audit_events`；`TENANT_ADMIN` 只能创建请求，`PLATFORM_ADMIN` 审批/驳回/执行且不得审批或执行自己创建的请求。

---

## 6. 核心不变量

1. **租户隔离**：所有 tenant-owned 业务表必须带 `tenant_id`，关键关系使用 `(tenant_id, id)` 组合外键；应用层与 RLS 双重校验；`tenant_id` 只能来自认证成员关系。系统级参考表（`tenants`、`users`、`role_definitions`、`question_template_versions`）按受控全局表管理，由 `app_migrator`/受控种子写入，`app_runtime` 只读，变更写 `audit_events`。
2. **三状态分离**：`requirement_type`、`status`、`authority_status` 独立列、独立 CHECK、独立 UI/报告展示；任何 API DTO 不得合并。
3. **确认绑定版本**：`requirement_confirmations` 必须引用存在的 `(requirement_id, version_no)`；同一版本幂等唯一；`expected_version` 不匹配返回 409。
4. **证据可定位**：`source_start_utf16 >= 0` 且 `source_end_utf16 > source_start_utf16`；`raw_text`/`quote_redacted` 必须能在 `content_redacted` 中定位；无来源不得落为有效需求字段。
5. **证据与确认分离**：`AI_SUGGESTION` 不得作为确认依据；确认证据必须为 `USER_CONFIRMATION` 且绑定确认人。
6. **制度核验独立**：只有 `POLICY_VERIFIER` 在授权范围可写 `authority_verifications`；用户确认、管理员角色、模型置信度均不得改写 `authority_status`。
7. **版本只追加**：`requirement_versions`、`requirement_confirmations`、`report_snapshots`、`question_template_versions` 不更新历史；撤回/停用用状态表达。
8. **消息顺序**：同一 Session 只处理 `next_process_input_seq` 对应的 USER 消息；不同 Session 可并发；重复投递按 `message_id + job_type` 与 `input_seq` 去重。
9. **租约与 fencing**：Worker 写最终结果前必须校验 `fencing_token` 与租约；旧 Worker 结果丢弃。
10. **报告快照**：报告必须绑定 `snapshot_revision`、`snapshot_json`、`snapshot_hash`、`content_md`、`content_hash`；后续对话只增加 Session revision，不改历史快照。
11. **报告屏障**：`report_requests.requested_after_input_seq` 之前未处理/失败的消息必须单列为“未处理输入”，报告不得声称已解析，也不得推进 `next_process_input_seq`。
12. **DLP 前置**：不可可靠脱敏或命中禁止采集规则时，不创建含原文的 Message、不调用模型、不写普通日志；仅返回安全错误码。
13. **模板不可变**：Session 创建时绑定模板版本并物化节点；已发布模板版本不可覆盖，历史 Session 不因模板更新改变。
14. **删除**：证据、确认、审计、报告快照不物理删除；受控删除必须审计并记录范围。
15. **问题计划版本**：问题计划的调整（跳过/延后/重排/重开）递增 `sessions.question_plan_revision`，并在 `question_plan.updated` 事件中携带；客户端用 `expected_question_plan_revision` 防覆盖。
16. **优先级建议**：AI 产生的优先级必须 `priority_status=AI_SUGGESTED`；只有用户或项目负责人明确确认后才可变为 `USER_CONFIRMED`/`PROJECT_LEAD_CONFIRMED`，报告与 UI 必须标注建议来源。
17. **受控删除**：只允许 `MESSAGE_CONTENT`、`REPORT_CONTENT`、`SESSION_CONTENT`；证据、确认、审计、撤回需求不得物理删除。`TENANT_ADMIN` 只能创建/查看请求，`PLATFORM_ADMIN` 审批/驳回/执行且不得审批或执行自己创建的请求；每次转换写 `audit_events`，默认不自动清理。

---

## 7. 关键索引与唯一性

| 对象 | 约束/索引 | 用途 |
|---|---|---|
| Session | `(tenant_id, id)` 唯一；`(tenant_id, updated_at DESC)` | 租户隔离、会话列表 |
| Message | `(session_id, message_order)` 唯一；USER 的 `(tenant_id, session_id, input_seq)` 部分唯一；`(tenant_id, actor_user_id, idempotency_key)` 部分唯一 | 展示顺序、输入顺序、幂等 |
| Analysis | `(tenant_id, message_id, attempt_no)` 唯一 | 多次尝试可追踪 |
| Requirement | `(tenant_id, session_id, display_no)` 唯一；`(tenant_id, session_id, status)`、`dimension_code` 索引 | 清单筛选 |
| RequirementVersion | `(tenant_id, requirement_id, version_no)` 唯一 | 历史版本 |
| FieldValue | `(tenant_id, requirement_id, version_no, field_code, ordinal)` 唯一 | 精确字段版本 |
| Confirmation | `(tenant_id, requirement_id, version_no)` 唯一 | 同版本确认幂等 |
| QuestionNode | `(tenant_id, session_id, question_id)` 唯一 | Session 实例节点 |
| ConflictRelation | `(tenant_id, conflict_id, requirement_id, requirement_version_no)` 唯一 | 冲突证据 |
| SessionEvent | `(tenant_id, session_id, event_seq)` 唯一 | SSE 重放 |
| ReportSnapshot | `(tenant_id, session_id, report_type, report_version)` 唯一 | 报告版本 |
| Outbox | `(published_at, created_at)` 部分索引 | 未发布事件扫描 |
| DeletionRequest | `(tenant_id, id)` 唯一；`(tenant_id, requested_by, idempotency_key)` 唯一；`(tenant_id, status, created_at)` 索引 | 受控删除请求、幂等与待审批扫描 |

---

## 8. 与澄清结论的对应

| 澄清 | 数据模型落点 |
|---|---|
| 单一通用模板 + 场景参数 | `sessions.template_code/template_version` + `sessions.scenario_type`；无三套模板表 |
| 角色分工访问、无实时协同 | `tenant_memberships` + `membership_role_assignments` + `membership_scopes`；Session 资源级授权；`expected_version` 冲突 |
| 制度依据仅文本引用 | `evidences.evidence_type = AUTHORIZED_DOCUMENT` 仅存引用文本；无文件表/对象存储字段 |
| 保留期限可配置、默认不清理 | 配置项驱动；无自动清理任务；受控删除写入 `audit_events` |
| 最终报告单人生成定稿 | `report_snapshots.generated_by` + `report_version`；无会签表 |
