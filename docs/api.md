# API 使用说明（实现版）

> 契约来源：[contracts/rest-api.md](../specs/001-requirement-collection-mvp/contracts/rest-api.md)、
> [contracts/sse-events.md](../specs/001-requirement-collection-mvp/contracts/sse-events.md)。
> 机器可读定义以运行中的 `GET /openapi.json` 为准；本文说明已实现端点的使用方式与约束。

## 1. 基础约定

| 项目 | 规则 |
|---|---|
| Base URL | `http://localhost:8000`（本地）；业务接口前缀 `/api/v1` |
| 认证 | `Authorization: Bearer <token>`；同源场景也支持 HttpOnly Cookie `roster_session` |
| 租户 | `tenant_id` 只从已认证 token 的成员关系解析；请求头/请求体中的租户值被忽略 |
| 范围 | 会话 `scope` 的院区/科室/病区 codes 与 `org_unit_labels` 按成员范围校验；未知标签对有范围授权的用户返回 403；空 scope 视为租户级。MVP 标签映射为演示字典（普通病区→WARD_GENERAL 等），生产前替换为院方字典 |
| 请求 ID | 响应头 `X-Request-Id`；请求可自带同名头用于关联 |
| 幂等 | 消息、报告、受控删除等写操作要求 `Idempotency-Key`；重复键返回同一资源 |
| 版本 | 写操作携带 `expected_version` / `expected_session_revision` / `expected_status`；过期返回 `409 VERSION_CONFLICT` |
| 异步 | 消息发送与报告生成返回 `202`；最终状态用 REST 轮询或 SSE 获知 |
| 错误体 | `{"code":"...","message":"...","request_id":"...","details":{}}`，不回显消息正文或密钥 |
| 分页 | `?cursor=<opaque>&limit=<1-100>`；响应含 `next_cursor` |
| 健康检查 | `GET /healthz`（存活）、`GET /readyz`（DB/Redis/迁移/模型配置）；根路径、无需认证 |

登录（本地过渡账号）：

```http
POST /api/v1/auth/login
Content-Type: application/json

{"issuer": "local", "subject": "wang.nurse", "password": "Pilot-Ward-2026!"}
```

响应 `200` 返回 `access_token` 与 `expires_in`，并设置 HttpOnly Cookie（供同源 SSE 使用）。

本地 Web 验证台使用 dev-only 密码less 登录（仅 `APP_ENV=local|test` 且 `AUTH_MODE=local` 时挂载；
staging/production 返回 404 且不出现在 OpenAPI）：

| Method | Endpoint | 说明 |
|---|---|---|
| POST | `/api/v1/auth/dev-login` | 可选 `{subject}`；签发与 `/auth/login` 相同的 JWT，写 `auth.dev_login` 审计 |
| GET | `/api/v1/auth/dev-users` | 返回 allowlist 中可解析的演示账号 `{subject, display_name}` |

## 2. 已实现端点

### 2.1 身份、模板与健康

| Method | Endpoint | 说明 |
|---|---|---|
| POST | `/api/v1/auth/login` | 本地账号登录，返回 Bearer token（API/脚本） |
| POST | `/api/v1/auth/dev-login` | **dev-only**：本地 Web 密码less 登录（staging/production 404） |
| GET | `/api/v1/auth/dev-users` | **dev-only**：本地 Web 可切换演示账号 |
| GET | `/api/v1/auth/me` | 当前用户、租户、角色与数据范围 |
| GET | `/api/v1/templates` | 可用模板版本（MVP：`hospital_roster_general`） |
| GET | `/healthz` | 存活检查 |
| GET | `/readyz` | 就绪检查（200/503） |

### 2.2 会话与消息

| Method | Endpoint | 说明 |
|---|---|---|
| POST | `/api/v1/sessions` | 创建会话；需 `Idempotency-Key` |
| GET | `/api/v1/sessions` | 授权范围内的会话列表（游标分页） |
| GET | `/api/v1/sessions/{session_id}` | 会话详情与状态 |
| PATCH | `/api/v1/sessions/{session_id}` | 修改标题/场景/范围（`expected_revision`；场景变化重算问题计划） |
| POST | `/api/v1/sessions/{session_id}/controls` | `LISTEN`/`PAUSE`/`RESUME`/`REVIEW`/`CLOSE` |
| GET | `/api/v1/sessions/{session_id}/restore` | 恢复快照：消息、需求、问题计划、最近报告版本 |
| POST | `/api/v1/sessions/{session_id}/messages` | 发送用户消息；需 `Idempotency-Key`，返回 202 |
| GET | `/api/v1/sessions/{session_id}/messages` | 消息列表 |
| GET | `/api/v1/messages/{message_id}` | 消息与处理状态 |
| GET | `/api/v1/messages/{message_id}/analysis` | **只读**：该消息最新解析与历史尝试（意图、维度、字段、歧义、风险、模型/prompt） |
| POST | `/api/v1/messages/{message_id}/retry` | 重试 `FAILED_FINAL` 消息 |
| POST | `/api/v1/messages/{message_id}/skip-processing` | 跳过失败消息并推进序列 |

### 2.2.1 聊天控制意图

用户消息中的自然语言意图由 Worker 路由。消息接口本身不需要额外字段：

- `LISTEN`（“先别问了”）进入 LISTENING，本轮不产生 assistant 消息；`RESUME` 退出静默。
- `SKIP`/`DEFER` 更新当前问题或目标维度节点；`REORDER` 不在聊天中使用，仅问题计划 API。
- `REPORT` 创建阶段报告请求；`CLOSE_SESSION` 关闭会话且不产生 assistant 消息。
- `CONFIRM_REQUIREMENT` / `WITHDRAW_REQUIREMENT` 为两步动作：第一轮询问并写 pending action，第二轮读取 `confirmation_decision`（CONFIRM/REJECT/UNCLEAR）后才执行或取消。
- 旧意图值（ANSWER/ASK_CLARIFICATION/PRODUCT_HELP/PAUSE_LISTEN/REORDER）只用于读取历史分析。
- 回复路由：`OFF_TOPIC`/`OUT_OF_SCOPE`/`ASK_QUESTION` 由 `redirect_reply` LLM 简短回应并拉回；`SENSITIVE_PRIVACY` 保持确定性；LLM 失败回退固定话术。

发送消息示例：

```http
POST /api/v1/sessions/{session_id}/messages
Idempotency-Key: <client-uuid>
Content-Type: application/json

{"content": "普通病区夜班至少 3 个护士；连续夜班不超过 3 天。"}
```

```json
202 Accepted
{
  "message_id": "uuid",
  "session_id": "uuid",
  "input_seq": 3,
  "processing_status": "QUEUED",
  "accepted_at": "2026-12-01T09:00:01Z",
  "events_url": "/api/v1/sessions/{session_id}/events"
}
```

> DLP 在入库前执行：可可靠脱敏时只保存脱敏正文；命中禁止采集或无法可靠脱敏时返回
> `422 SENSITIVE_CONTENT_REQUIRES_REDACTION`，不保存原文、不调用模型。

### 2.3 需求台账

| Method | Endpoint | 说明 |
|---|---|---|
| GET | `/api/v1/sessions/{session_id}/requirements` | 需求卡、统计与筛选 |
| GET | `/api/v1/requirements/{requirement_id}` | 详情：证据链、版本、冲突、待跟进、审计可见历史 |
| PATCH | `/api/v1/requirements/{requirement_id}` | 修改描述/字段，生成新版本（`expected_version`） |
| POST | `/api/v1/requirements/{requirement_id}/confirm` | 确认具体版本；不改 `authority_status` |
| POST | `/api/v1/requirements/{requirement_id}/withdraw` | 撤回；保留版本与审计 |
| POST | `/api/v1/requirements/{requirement_id}/status` | `DEFERRED`/`SKIPPED`/`NOT_APPLICABLE`/`TO_CLARIFY`/`FOLLOW_UP` |
| POST | `/api/v1/requirements/{requirement_id}/authority-verifications` | 制度核验；仅 `POLICY_VERIFIER` |
| GET | `/api/v1/requirements/{requirement_id}/versions` | 只追加的版本链 |

规则要点：

- `CONFIRMED` 可由 confirm 设置，或由用户直述 `PAIN_POINT`/`GOAL` 的 `USER_STATEMENT` 自动设置（无歧义、非差异）；`WITHDRAWN` 只能走 withdraw；非法转换返回
  `422 DOMAIN_VALIDATION_FAILED`。
- 确认绑定 `requirement_id + version_no + actor + method`；版本过期返回 `409`。
- 制度核验仅接受文本引用（名称/文号/版本/条款/院内链接），不接受文件上传。
- AI 建议优先级保持 `AI_SUGGESTED`，直到用户/项目负责人确认。
- 需求列表/详情返回只读 `source_quote` 与 `source_message_id`：优先取当前版本
  `USER_MESSAGE` 证据的 `quote_redacted`，最多 120 字符；无用户消息证据时为
  `null`，不返回未脱敏原文，也不需要新增持久化列。

### 2.4 问题计划、冲突与待跟进

| Method | Endpoint | 说明 |
|---|---|---|
| GET | `/api/v1/sessions/{session_id}/question-plan` | 问题计划与节点状态 |
| PATCH | `/api/v1/sessions/{session_id}/question-plan` | `SKIP`/`DEFER`/`REORDER`/`REOPEN`（`expected_question_plan_revision`） |
| GET | `/api/v1/sessions/{session_id}/conflicts` | 冲突列表（双方编号、影响等级、状态） |
| POST | `/api/v1/conflicts/{conflict_id}/resolve` | 记录解决结论；相关需求回 `TO_CONFIRM`/`TO_CLARIFY` |
| GET | `/api/v1/sessions/{session_id}/follow-ups` | 待跟进列表 |
| PATCH | `/api/v1/follow-ups/{follow_up_id}` | 更新负责人/依赖材料/状态（`expected_status`） |

### 2.5 报告

| Method | Endpoint | 说明 |
|---|---|---|
| POST | `/api/v1/sessions/{session_id}/reports` | 创建 `STAGE`/`FINAL`/`CHANGE` 报告任务；需 `Idempotency-Key`，返回 202 |
| GET | `/api/v1/report-requests/{report_request_id}` | 报告请求状态、失败错误码（`error_code`）与结果标识 |
| GET | `/api/v1/reports/{report_id}` | 报告元数据、版本、生成人/时间 |
| GET | `/api/v1/reports/{report_id}/markdown` | Markdown 内容；写 `report.exported` 审计（导出路径） |

- 报告基于固定 `session_revision` 的不可变快照，记录 `snapshot_hash` 与 `content_hash`；
  后续对话不改变已生成报告。
- `CHANGE` 报告仅包含自上次同类型快照以来变化的已确认/待确认需求，并列出
  `V前 → V后` 与变更字段；Markdown 同时展示适用范围与风险标记。
- Markdown 导出（预览/复制前的服务端获取）写 `report.exported` 审计，含
  `result_status` 与 `source_ip`。
- UI 的“下载 Markdown”复用该端点；每次下载前重新请求，服务端记录一次
  `report.exported` 审计。
- 请求可带 `requested_after_input_seq` 作为输入屏障；缺省取当前输入序号。
- 未决冲突/待跟进会在报告元数据中列出，允许带未决项生成。

### 2.6 受控删除

| Method | Endpoint | 说明 |
|---|---|---|
| POST | `/api/v1/admin/deletions` | 创建删除请求（`TENANT_ADMIN`/`PLATFORM_ADMIN`） |
| GET | `/api/v1/admin/deletions/{request_id}` | 查询状态与审批/执行信息 |
| POST | `/api/v1/admin/deletions/{request_id}/approve` | 审批（另一名 `PLATFORM_ADMIN`） |
| POST | `/api/v1/admin/deletions/{request_id}/reject` | 驳回（终态） |
| POST | `/api/v1/admin/deletions/{request_id}/execute` | 执行（`APPROVED → EXECUTING → SUCCEEDED/FAILED`） |

- 状态机：`PENDING_APPROVAL → APPROVED/REJECTED`，`APPROVED → EXECUTING → SUCCEEDED/FAILED`。
- `expected_status` 不匹配返回 `409`；`confirmation` 必须为 `EXECUTE`。
- 只清理允许的内容（消息正文/报告内容），需求台账、证据、确认与审计保留。

### 2.7 管理员紧急访问（T159）

| Method | Endpoint | 说明 |
|---|---|---|
| POST | `/api/v1/admin/emergency-access-requests` | 申请一次只读紧急访问；需 `Idempotency-Key` |
| GET | `/api/v1/admin/emergency-access-requests/{request_id}` | 查询申请/审批/执行状态 |
| POST | `/api/v1/admin/emergency-access-requests/{request_id}/approve` | 另一名 `PLATFORM_ADMIN` 审批 |
| POST | `/api/v1/admin/emergency-access-requests/{request_id}/reject` | 另一名 `PLATFORM_ADMIN` 驳回（终态） |
| POST | `/api/v1/admin/emergency-access-requests/{request_id}/execute` | 申请人在批准后 15 分钟内单次只读访问 |

- 创建：`{"resource_type":"SESSION|REQUIREMENT|REPORT","resource_id":"uuid","reason":"..."}`。
- 审批/驳回：`{"expected_status":"PENDING_APPROVAL","decision_note":"..."}`；
  审批人必须不同于申请人。
- 执行：`{"expected_status":"APPROVED"}`；成功返回 `{request, resource}`，状态置
  `EXPIRED`；过期/资源不存在返回 409/404，并写 `admin.emergency_access` 审计
  （`result_status` + `source_ip`）。
- 审计：`emergency_access.requested/approved/rejected` 与 `admin.emergency_access`。
- MVP 约束：平台管理员需对目标租户有有效成员关系（RLS）；跨租户无成员关系不在本期范围。

### 2.8 SSE

`GET /api/v1/sessions/{session_id}/events`，`Accept: text/event-stream`。

- 重连带 `Last-Event-ID: <event_seq>`，服务端只补拉该序号之后的事件。
- `agent.message.completed` 的 payload 包含 `content`（assistant 回复文本）；
  其他事件不含消息正文、Prompt、Token 或 Authorization。
- 事件正文以 `session_events` 为准；Redis 只做唤醒；断线/丢事件不影响最终状态。
- 超过保留窗口返回 `reset_required`，前端应重新拉取 REST 快照。
- 详见 [contracts/sse-events.md](../specs/001-requirement-collection-mvp/contracts/sse-events.md)。

## 3. 错误码

| HTTP | Code | 含义 |
|---:|---|---|
| 400 | `INVALID_ARGUMENT` | 参数/请求体格式错误 |
| 401 | `UNAUTHENTICATED` | 未登录或凭证失效 |
| 403 | `FORBIDDEN` | 角色/范围无权执行 |
| 404 | `RESOURCE_NOT_FOUND` | 不存在或无权可见（不泄露存在性） |
| 409 | `VERSION_CONFLICT` | `expected_version` 等版本条件过期 |
| 409 | `SESSION_CLOSED` | 会话已结束 |
| 409 | `MESSAGE_SEQUENCE_BLOCKED` | 前序消息未完成/失败待处理 |
| 413 | `MESSAGE_TOO_LARGE` | 消息超限 |
| 422 | `DOMAIN_VALIDATION_FAILED` | 领域规则或 Schema 校验失败 |
| 422 | `SENSITIVE_CONTENT_REQUIRES_REDACTION` | 内容需脱敏后提交；不保存原文 |
| 429 | `RATE_LIMITED` | 限流 |
| 502 | `LLM_PROVIDER_ERROR` | 模型供应商错误 |
| 503 | `PROCESSING_UNAVAILABLE` | Worker/Broker 不可用 |
| 504 | `PROCESSING_TIMEOUT` | 后台任务超时，状态仍可查 |

## 4. 授权要点（MVP）

- `BUSINESS_USER` / `UNIT_MANAGER` / `PROJECT_EDITOR`：创建会话、发消息、编辑/确认需求、生成报告。
- `POLICY_VERIFIER`：只读业务数据 + 制度核验；不能编辑/确认需求。
- `TENANT_ADMIN`：创建会话；可发起删除请求；不能核验、不能审批删除。
- `PLATFORM_ADMIN`：默认无业务会话访问；删除审批/执行需另一名平台管理员；
  紧急访问需申请 + 另一名平台管理员审批 + 审计（T159，15 分钟单次只读）。
- 跨租户/跨范围访问统一返回 `404`，不泄露存在性。

## 5. 联调与测试

```bash
# OpenAPI
curl -s http://localhost:8000/openapi.json | python -m json.tool

# 契约 / 安全 / 集成（需 compose PostgreSQL + 种子）
uv run pytest tests/contract -q
uv run pytest tests/security -q
uv run pytest tests/integration -q
```
