# REST API Contract

**Feature**: [spec.md](../spec.md) | **Plan**: [plan.md](../plan.md) | **Data Model**: [data-model.md](../data-model.md)

**Scope**: MVP 外部 HTTP 接口契约。实现以 OpenAPI 生成为准；本文件定义端点、语义、幂等/版本规则与错误码，供 contract tests 与前端联调使用。技术方案来源：V2.0 第 11 章。

---

## 1. 通用约定

| 项目 | 规则 |
|---|---|
| 前缀 | `/api/v1` |
| 编码 | JSON UTF-8；时间统一 UTC ISO 8601（如 `2026-11-29T09:00:00Z`） |
| 认证 | 生产优先 OIDC/SAML；试点无 IdP 时本地账号过渡。`tenant_id` 由认证上下文解析，客户端不得传入可信值 |
| 授权 | 每个资源做资源级授权（Session/Requirement/Report），不可只判断“已登录” |
| 幂等 | 写操作支持 `Idempotency-Key`；消息、报告请求必须有幂等键 |
| 版本 | 写操作携带 `expected_version` 或 `If-Match`；不一致返回 `409 VERSION_CONFLICT` |
| 异步 | 消息发送、报告生成先返回 `202`，最终结果通过状态查询或 SSE 获知 |
| 错误体 | `{"code":"...","message":"...","request_id":"...","details":{}}`；不得回显敏感原文 |
| 分页 | 游标分页：`?cursor=<opaque>&limit=<1-100>`；响应含 `next_cursor` |
| 内容类型 | `application/json`；SSE 为 `text/event-stream` |

**通用响应头**：`X-Request-Id`；写操作可返回 `ETag`（对应资源版本）。

---

## 2. 端点清单

### 2.1 身份、模板与健康检查

| Method | Endpoint | 用途 | 成功 |
|---|---|---|---|
| GET | `/auth/me` | 当前用户、租户、角色与数据范围 | 200 |
| GET | `/templates` | 可用模板版本（MVP 仅 `hospital_roster_general`） | 200 |
| GET | `/healthz` | 存活检查（根路径，不校验认证） | 200 |
| GET | `/readyz` | 就绪检查（DB/Redis/迁移/模型配置；根路径） | 200/503 |

`GET /auth/me` 响应示例：

```json
{
  "user_id": "uuid",
  "tenant_id": "uuid",
  "display_name": "王护士长",
  "roles": ["BUSINESS_USER", "UNIT_MANAGER"],
  "scopes": [
    {"scope_type": "ORG_UNIT", "scope_code": "WARD_GENERAL"}
  ]
}
```

### 2.2 Session

| Method | Endpoint | 用途 | 成功 |
|---|---|---|---|
| POST | `/sessions` | 创建 Session | 201 |
| GET | `/sessions` | 授权范围内会话列表 | 200 |
| GET | `/sessions/{session_id}` | 会话详情/状态/版本 | 200 |
| PATCH | `/sessions/{session_id}` | 修改标题、场景参数或范围（场景/范围变化触发问题计划重算） | 200 |
| POST | `/sessions/{session_id}/controls` | `LISTEN`/`PAUSE`/`RESUME`/`REVIEW`/`CLOSE` | 200 |

`PATCH /sessions/{session_id}` 可携带 `title`、`scenario_type`、`scope` 与
`expected_revision`。`scenario_type` 变化会重新计算受影响的问题节点
（`question_plan_revision` 递增）；`scope` 变化必须仍在操作者授权范围内
（否则 `403 FORBIDDEN`），并记录 `session.scope_changed` 审计。

**创建 Session**：

```http
POST /api/v1/sessions
Idempotency-Key: <client-uuid>
Content-Type: application/json

{
  "title": "住院病区护理排班需求梳理",
  "template_code": "hospital_roster_general",
  "scenario_type": "NEW_SYSTEM",
  "declared_business_role": "WARD_NURSE_MANAGER",
  "scope": {"org_unit_labels": ["普通病区"]}
}
```

```json
201 Created
{
  "session_id": "uuid",
  "status": "INIT",
  "template_code": "hospital_roster_general",
  "template_version": "1.0.0",
  "scenario_type": "NEW_SYSTEM",
  "revision": 1,
  "created_at": "2026-11-29T09:00:00Z"
}
```

`scenario_type` 枚举：`NEW_SYSTEM`、`REPLACE_LEGACY`、`LOCAL_OPTIMIZATION`。MVP 只使用同一模板，场景参数仅收窄初始问题计划。

**控制命令**：

```http
POST /api/v1/sessions/{session_id}/controls
{
  "command": "LISTEN",
  "expected_session_revision": 27,
  "reason": "用户希望继续补充"
}
```

`command`：`LISTEN`、`PAUSE`、`RESUME`、`REVIEW`、`CLOSE`。`SKIP`/`DEFER`/`REORDER` 走问题计划 API，不作为 Session 生命周期命令。

### 2.3 消息与解析

| Method | Endpoint | 用途 | 成功 |
|---|---|---|---|
| POST | `/sessions/{session_id}/messages` | 发送用户消息 | 202 |
| GET | `/sessions/{session_id}/messages` | 游标分页消息 | 200 |
| GET | `/messages/{message_id}` | 消息及处理状态 | 200 |
| GET | `/messages/{message_id}/analysis` | 当前有效解析/历史分析 | 200 |
| POST | `/messages/{message_id}/retry` | 重试 `FAILED_FINAL` | 202 |
| POST | `/messages/{message_id}/skip-processing` | 跳过失败消息并推进序列 | 200 |
| POST | `/analyses/{analysis_id}/corrections` | 修正右侧字段 | 201 |
| POST | `/analyses/{analysis_id}/feedback` | 标记正确/忽略/待复核 | 201 |

**发送消息**：

```http
POST /api/v1/sessions/{session_id}/messages
Idempotency-Key: <client-uuid>

{
  "content": "我想一下，你先听着。普通病区夜班至少 3 个护士，ICU 可能要 4 个，这个还要问护理部。"
}
```

```json
202 Accepted
{
  "message_id": "uuid",
  "session_id": "uuid",
  "input_seq": 18,
  "processing_status": "QUEUED",
  "accepted_at": "2026-11-29T09:00:01Z",
  "events_url": "/api/v1/sessions/{session_id}/events"
}
```

**字段纠正**：

```http
POST /api/v1/analyses/{analysis_id}/corrections
{
  "extracted_field_id": "uuid",
  "new_value": 3,
  "new_unit_code": "PERSON_PER_SHIFT",
  "new_scope": {"org_unit_code": "WARD_GENERAL", "shift_code": "NIGHT"},
  "reason": "原字段范围识别不完整",
  "apply_to_requirement_id": "uuid",
  "expected_requirement_version": 2
}
```

语义：先写 `analysis_corrections`，原 Analysis 不变；仅当 `apply_to_requirement_id` 存在且版本匹配时创建 `RequirementVersion`；无论是否应用，都不创建确认记录。

### 2.4 需求台账

| Method | Endpoint | 用途 | 成功 |
|---|---|---|---|
| GET | `/sessions/{session_id}/requirements` | 需求卡、统计、筛选 | 200 |
| GET | `/requirements/{requirement_id}` | 详情、证据、版本、冲突 | 200 |
| PATCH | `/requirements/{requirement_id}` | 修改草稿/描述/字段 | 200 |
| POST | `/requirements/{requirement_id}/confirm` | 确认具体版本 | 200 |
| POST | `/requirements/{requirement_id}/withdraw` | 撤回需求 | 200 |
| POST | `/requirements/{requirement_id}/status` | 跳过/延后/不适用/转待澄清/转待跟进 | 200 |
| POST | `/requirements/{requirement_id}/authority-verifications` | 制度核验 | 201 |
| GET | `/requirements/{requirement_id}/versions` | 版本历史 | 200 |

**需求状态命令**：

```http
POST /api/v1/requirements/{requirement_id}/status
{
  "expected_version": 3,
  "target_status": "DEFERRED",
  "reason": "用户要求稍后再谈调班"
}
```

`target_status` 仅允许 `DEFERRED`、`SKIPPED`、`NOT_APPLICABLE`、`TO_CLARIFY`、`FOLLOW_UP`；`CONFIRMED` 只能走 confirm，`WITHDRAWN` 只能走 withdraw。服务端校验合法转换并写 `requirement_status_history.reason_code`；不匹配 `expected_version` 返回 `409 VERSION_CONFLICT`，非法转换返回 `422 DOMAIN_VALIDATION_FAILED`。

**确认需求**：

```http
POST /api/v1/requirements/{requirement_id}/confirm
{
  "expected_version": 3,
  "confirmation_method": "WEB_BUTTON",
  "confirmation_note": "该需求描述准确"
}
```

- 必须绑定 `requirement_id + version_no + actor + method`。
- 当前版本已变为 4 时返回 `409 VERSION_CONFLICT`；不得把旧版本确认应用到新版本。
- 确认**不改变** `authority_status`；涉及工时/资质/人员配置等制度内容仍为 `TO_VERIFY`。
- 需求详情返回 `priority` 与 `priority_status`（`AI_SUGGESTED` / `USER_CONFIRMED` / `PROJECT_LEAD_CONFIRMED`）；`AI_SUGGESTED` 必须在 UI 与报告中标注为建议。

**制度核验**：

```http
POST /api/v1/requirements/{requirement_id}/authority-verifications
{
  "version_no": 3,
  "source_reference": {
    "title": "护理部排班管理制度",
    "document_no": "HLB-2026-014",
    "version": "V2",
    "clause": "第 5.2 条",
    "url": "https://intranet.example/hospital/policy/HLB-2026-014"
  },
  "scope": {"org_unit_code": "WARD_GENERAL"},
  "effective_from": "2026-01-01",
  "effective_to": null,
  "verification_result": "AUTHORIZED_VERIFIED",
  "note": "已核对适用范围"
}
```

MVP 不接受文件上传；`source_reference` 仅文本/院内链接。仅 `POLICY_VERIFIER` 在授权范围内可写；`TENANT_ADMIN` 不自动具备核验权。

### 2.5 问题计划与冲突

| Method | Endpoint | 用途 | 成功 |
|---|---|---|---|
| GET | `/sessions/{session_id}/question-plan` | 问题计划与节点状态 | 200 |
| PATCH | `/sessions/{session_id}/question-plan` | 跳过/延后/重排 | 200 |
| GET | `/sessions/{session_id}/conflicts` | 冲突列表 | 200 |
| POST | `/conflicts/{conflict_id}/resolve` | 记录澄清/授权决策 | 200 |
| GET | `/sessions/{session_id}/follow-ups` | 待跟进列表 | 200 |
| PATCH | `/follow-ups/{follow_up_id}` | 更新负责人/依赖材料/状态 | 200 |

**问题计划调整**：

```http
PATCH /api/v1/sessions/{session_id}/question-plan
{
  "expected_question_plan_revision": 5,
  "action": "DEFER",
  "question_ids": ["Q-WORKFLOW-APPROVAL"],
  "reason": "用户要求稍后再谈调班"
}
```

`expected_question_plan_revision` 对应 `sessions.question_plan_revision`；不匹配返回 `409 VERSION_CONFLICT`。`action`：`SKIP`、`DEFER`、`REORDER`、`REOPEN`。`NOT_APPLICABLE` 必须由用户明确确认或确定性适用规则命中。

**冲突解决**：

```http
POST /api/v1/conflicts/{conflict_id}/resolve
{
  "resolution_summary": "确认夜班以固定小组为主，全员轮换仅适用于节假日",
  "resulting_requirement_ids": ["uuid-a", "uuid-b"],
  "expected_versions": {"uuid-a": 3, "uuid-b": 2}
}
```

解决后相关需求转 `TO_CONFIRM`/`TO_CLARIFY`，不得直接恢复历史 `CONFIRMED`。

### 2.6 报告

| Method | Endpoint | 用途 | 成功 |
|---|---|---|---|
| POST | `/sessions/{session_id}/reports` | 创建阶段/最终/变更报告任务 | 202 |
| GET | `/reports/{report_id}` | 报告元数据/生成状态 | 200 |
| GET | `/reports/{report_id}/markdown` | Markdown 内容 | 200 |

```http
POST /api/v1/sessions/{session_id}/reports
Idempotency-Key: <client-uuid>
{
  "report_type": "FINAL",
  "requested_after_input_seq": null
}
```

- `requested_after_input_seq` 缺省时由服务端取 `next_input_seq - 1` 作为屏障。
- 生成前检查未决冲突/待跟进并提醒；允许带未决项生成。
- 报告绑定 `snapshot_revision`、`report_version`、生成人、生成时间；后续对话不改变已生成内容。
- 任一有权限用户可生成并定稿，无需会签。
- `CHANGE` 报告仅包含自上次同类型报告快照以来发生变化的已确认/待确认需求、
  冲突与待跟进项，并列出需求版本 `V前 → V后` 与变更字段；无同类型历史时自会话开始。
- 报告 Markdown 渲染需求适用范围与分析风险标记；`GET /reports/{id}/markdown`
  是 MVP 的导出路径，写 `report.exported` 审计（`result_status`、`source_ip`）。

### 2.7 受控删除与留存

| Method | Endpoint | 用途 | 成功 |
|---|---|---|---|
| POST | `/admin/deletions` | 创建受控删除请求 | 201 |
| GET | `/admin/deletions/{request_id}` | 查询请求/执行状态 | 200 |
| POST | `/admin/deletions/{request_id}/approve` | 审批通过 | 200 |
| POST | `/admin/deletions/{request_id}/reject` | 驳回请求 | 200 |
| POST | `/admin/deletions/{request_id}/execute` | 执行已批准删除 | 202 |

**创建请求**：

```http
POST /api/v1/admin/deletions
Idempotency-Key: <client-uuid>
{
  "resource_type": "SESSION_CONTENT",
  "resource_ids": ["uuid"],
  "reason": "院方书面要求到期清理",
  "legal_basis": "医院数据留存策略 V1.0",
  "retention_policy_version": "1.0"
}
```

`resource_type` 枚举：`MESSAGE_CONTENT`、`REPORT_CONTENT`、`SESSION_CONTENT`。证据、确认、审计、撤回需求不得作为删除对象；`SESSION_CONTENT` 只清理该会话的消息正文与报告内容，保留需求台账、证据与审计。

创建成功返回 `201`：

```json
{
  "request_id": "uuid",
  "status": "PENDING_APPROVAL",
  "resource_type": "SESSION_CONTENT",
  "created_at": "2026-11-29T09:00:00Z"
}
```

`GET /admin/deletions/{request_id}` 返回状态、资源类型、申请人、审批人/驳回原因、执行人/结果与时间戳；不返回被删除内容的原文。

**审批/驳回**：

```http
POST /api/v1/admin/deletions/{request_id}/approve
Idempotency-Key: <client-uuid>
{
  "expected_status": "PENDING_APPROVAL",
  "approval_note": "已核对书面依据"
}
```

```http
POST /api/v1/admin/deletions/{request_id}/reject
Idempotency-Key: <client-uuid>
{
  "expected_status": "PENDING_APPROVAL",
  "rejection_reason": "依据不足"
}
```

**执行**：

```http
POST /api/v1/admin/deletions/{request_id}/execute
Idempotency-Key: <client-uuid>
{
  "expected_status": "APPROVED",
  "confirmation": "EXECUTE"
}
```

状态机：`PENDING_APPROVAL → APPROVED/REJECTED`；`APPROVED → EXECUTING → SUCCEEDED/FAILED`。`expected_status` 不匹配返回 `409 VERSION_CONFLICT`；非法转换或 `confirmation` 不为 `EXECUTE` 返回 `422 DOMAIN_VALIDATION_FAILED`。

权限：
- `TENANT_ADMIN` 只能创建请求和查看本租户请求，不能审批/驳回/执行。
- `PLATFORM_ADMIN` 负责审批/驳回/执行；不得审批或执行自己创建的请求（职责分离）。
- `PLATFORM_ADMIN` 紧急删除请求同样需要另一名 `PLATFORM_ADMIN` 审批。
- 默认不自动清理；只有配置了保留期限且院方书面策略允许时才可创建请求。
- 删除请求、审批/驳回、执行范围与结果全部写 `audit_events`，包含 `result_status`。

### 2.8 管理员紧急访问（T159）

| Method | Endpoint | 用途 | 成功 |
|---|---|---|---|
| POST | `/admin/emergency-access-requests` | `PLATFORM_ADMIN` 申请一次只读紧急访问（需 `Idempotency-Key`） | 201 |
| GET | `/admin/emergency-access-requests/{request_id}` | 查询申请/审批/执行状态 | 200 |
| POST | `/admin/emergency-access-requests/{request_id}/approve` | 另一名 `PLATFORM_ADMIN` 审批 | 200 |
| POST | `/admin/emergency-access-requests/{request_id}/reject` | 另一名 `PLATFORM_ADMIN` 驳回（终态） | 200 |
| POST | `/admin/emergency-access-requests/{request_id}/execute` | 申请人在批准后 15 分钟内执行一次只读访问 | 200 |

**创建请求**：

```http
POST /api/v1/admin/emergency-access-requests
Idempotency-Key: <client-uuid>
{
  "resource_type": "REQUIREMENT",
  "resource_id": "uuid",
  "reason": "紧急排障需要查看需求原文"
}
```

`resource_type`：`SESSION`、`REQUIREMENT`、`REPORT`。创建返回 `201`：

```json
{
  "request_id": "uuid",
  "resource_type": "REQUIREMENT",
  "resource_id": "uuid",
  "status": "PENDING_APPROVAL",
  "requested_by": "uuid",
  "created_at": "2026-12-01T09:00:00Z",
  "updated_at": "2026-12-01T09:00:00Z"
}
```

**审批/驳回**：

```http
POST /api/v1/admin/emergency-access-requests/{request_id}/approve
{
  "expected_status": "PENDING_APPROVAL",
  "decision_note": "同意紧急排障"
}
```

- `approved_by` 必须不同于 `requested_by`（服务校验 + 数据库 CHECK 双重约束）。
- 批准时写 `granted_at` 与 `expires_at = granted_at + 15 分钟`。
- `expected_status` 不匹配返回 `409 VERSION_CONFLICT`；非 `PENDING_APPROVAL` 返回 `422 DOMAIN_VALIDATION_FAILED`。
- 驳回与审批使用同一请求体；驳回为终态。

**执行**：

```http
POST /api/v1/admin/emergency-access-requests/{request_id}/execute
{"expected_status": "APPROVED"}
```

```json
200 OK
{
  "request": {"request_id": "uuid", "status": "EXPIRED", "...": "..."},
  "resource": {"requirement_id": "uuid", "display_no": "REQ-001", "...": "..."}
}
```

- 单次执行：成功后状态置 `EXPIRED`；再次执行返回 `409 VERSION_CONFLICT`。
- 过期或资源已不存在：状态置 `EXPIRED`，返回
  `409 {"code":"EMERGENCY_ACCESS_EXPIRED"}` 或 `404 {"code":"RESOURCE_NOT_FOUND"}`，
  并写 `admin.emergency_access` 失败审计（事务提交，不因错误回滚审计）。
- 审计：`emergency_access.requested/approved/rejected`；执行写
  `admin.emergency_access`，含 `result_status`、`source_ip`、`request_id`。
- MVP 约束：平台管理员必须对目标租户有有效成员关系（RLS 隔离）；无成员关系的
  跨租户紧急访问不在本期范围。

### 2.9 SSE

`GET /sessions/{session_id}/events` 详见 [sse-events.md](./sse-events.md)。

---

## 3. 错误码

| HTTP | Code | 含义 |
|---:|---|---|
| 400 | `INVALID_ARGUMENT` | 参数格式错误 |
| 401 | `UNAUTHENTICATED` | 未登录/凭证失效 |
| 403 | `FORBIDDEN` | 无权访问或执行 |
| 404 | `RESOURCE_NOT_FOUND` | 不存在或无权可见 |
| 409 | `VERSION_CONFLICT` | `expected_version` 过期 |
| 409 | `SESSION_CLOSED` | 会话已结束 |
| 409 | `MESSAGE_SEQUENCE_BLOCKED` | 前序消息未完成/失败待处理 |
| 413 | `MESSAGE_TOO_LARGE` | 消息超限 |
| 422 | `DOMAIN_VALIDATION_FAILED` | 领域规则校验失败 |
| 422 | `SENSITIVE_CONTENT_REQUIRES_REDACTION` | 内容需脱敏后提交；不保存原文 |
| 429 | `RATE_LIMITED` | 限流 |
| 502 | `LLM_PROVIDER_ERROR` | 模型供应商错误 |
| 503 | `PROCESSING_UNAVAILABLE` | Worker/Broker 不可用；消息已入库时仍返回消息 ID |
| 504 | `PROCESSING_TIMEOUT` | 后台任务超时，任务状态仍可查 |

---

## 4. 授权矩阵（MVP）

| 操作 | BUSINESS_USER | UNIT_MANAGER | POLICY_VERIFIER | PROJECT_EDITOR | TENANT_ADMIN | PLATFORM_ADMIN |
|---|---|---|---|---|---|---|
| 创建 Session | ✅ | ✅ | ❌ | ✅ | ✅ | ❌ |
| 发送消息 | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ |
| 编辑需求/纠正字段 | ✅ | ✅（授权范围） | ❌ | ✅ | ❌ | ❌ |
| 需求状态命令（跳过/延后/不适用/转待澄清/转待跟进） | ✅ | ✅（授权范围） | ❌ | ✅ | ❌ | ❌ |
| 确认需求 | ✅ | ✅（授权范围） | ❌ | ✅ | ❌ | ❌ |
| 制度核验 | ❌ | ❌ | ✅（授权范围） | ❌ | ❌ | ❌ |
| 生成报告 | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ |
| 受控删除-请求 | ❌ | ❌ | ❌ | ❌ | ✅（本租户） | ✅（紧急，需另一名平台管理员审批） |
| 受控删除-审批/执行 | ❌ | ❌ | ❌ | ❌ | ❌ | ✅（不得审批/执行自己创建的请求） |
| 紧急访问业务数据 | ❌ | ❌ | ❌ | ❌ | ❌ | ✅（审批+审计） |

说明：`TENANT_ADMIN` 管理成员与配置，不自动拥有业务编辑或制度核验权；`PLATFORM_ADMIN` 默认最小访问，紧急访问必须审批并审计。

---

## 5. 契约测试要点

1. 所有写接口校验 `Idempotency-Key`（如适用）与 `expected_version`。
2. 所有资源查询在跨租户/跨范围时返回 404 或 403，且不泄露存在性。
3. 确认接口返回 200 后，`authority_status` 不得发生变化。
4. 制度核验接口对非 `POLICY_VERIFIER` 返回 403；管理员也不例外。
5. 消息发送返回 202 后，`input_seq` 单调递增；重复幂等键返回同一 `message_id`。
6. 报告请求重复幂等键不产生第二个报告版本。
7. 错误响应不含消息正文、令牌或原始 Prompt。
