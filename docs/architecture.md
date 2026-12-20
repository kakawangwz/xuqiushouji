# 架构说明（实现版）

> 方案基线：[技术方案 V2.1](医院排班系统售前访谈Agent_最终上线技术方案_V2.1.md)。
> 本文只描述**已实现**的代码结构与关键不变量，避免与设计文档重复。

## 1. 进程与端口

| 进程 | 入口 | 依赖 |
|---|---|---|
| API | `apps/api/main.py`（`uvicorn apps.api.main:app`） | PostgreSQL、Redis（可选） |
| Agent Worker | `apps/worker/celery_app.py`，队列 `session-drain` | PostgreSQL、Redis、LLM Provider |
| Report Worker | 同上，队列 `reports` | PostgreSQL |
| Outbox Publisher | `apps/worker/tasks/publish_outbox.py` + Celery beat | PostgreSQL、Redis |

API 不发起 LLM 调用；消息入队后由 Worker 处理，结果通过 SSE 通知。

## 2. 分层与依赖

```
apps/api, apps/worker        interface / process entrypoints
        │
application/                 use cases, ports, DTOs, container (composition root)
        │
domain/                      enums, state machines, policies, catalog,
                             question planner, conflict rules, report builder
        │
infrastructure/              SQLAlchemy models/repositories, auth, DLP, audit,
                             LLM providers, SSE notifier, observability
```

`domain` 不导入 FastAPI/SQLAlchemy/Celery/Jinja2。报告 Markdown 由
`infrastructure/report/renderer.py`（Jinja2）渲染 `templates/reports/report.md.j2`。

## 3. 一次消息的完整路径

1. `POST /sessions/{id}/messages` → 认证 → 资源级授权 → 长度校验 → **DLP** →
   锁定 session 行 → 分配 `input_seq` / `message_order` → 写 `messages` +
   `processing_jobs` + `session_events` + `outbox_events` → 202。
2. Worker `drain_session`：获取租约（`fencing_token` 递增），逐条处理
   `next_process_input_seq` 对应的消息。
3. `ContextBuilder`（最近 10–20 轮 + 已确认需求优先 + 台账摘要；摘要不可作为证据）。
4. `IntentFieldAnalyzer` 调用 Provider（**一次**联合解析，最多重试一次）。
5. `SchemaValidator`：Pydantic `extra='forbid'` → Field Catalog → UTF-16 区间与
   `raw_text` 一致 → 归一化 → `TO_CLARIFY/TO_CONFIRM/RECORDED`。
6. `ActionResolver` → `DomainCommand`（模型永远不直接产生命令；`CONFIRM_*`
   只能生成“建议”）。
7. `RequirementService` 按维度聚合创建/追加版本 + 证据（逐字段区间） +
   `requirement_status_history`。
8. `ConflictService` 确定性规则比对有效版本；`FollowUpService` 为制度敏感需求
   生成“缺制度依据”的待跟进项。
9. `QuestionPlanService` 更新覆盖度、处理 DEFER；`AssistantReplyService` 生成
   “围绕一个主问题，可含同一主问题的多个问句/备选，不附 related 小问题”
   （LISTENING 严格不回复）；LLM 失败或校验不通过时回退 `ResponseComposer` 模板。
10. 提交前校验 `fencing_token`，推进 `next_process_input_seq`，写
    `analysis.completed` / `agent.message.completed` 事件。
11. 任一步失败：事务回滚；新事务写 `FAILED_FINAL`/`RETRY_WAIT` 与
    `processing.failed`，**不推进**输入序号。

## 4. 租户隔离与 RLS

- 所有 tenant-owned 表 `ENABLE/FORCE ROW LEVEL SECURITY`，策略
  `tenant_id = current_setting('app.tenant_id', true)::uuid`（未设置即拒绝）。
- 每个请求/任务在事务内 `set_config('app.tenant_id', ..., true)`；`tenant_id`
  只来自认证成员关系。
- `tenant_memberships` 额外有 `app.user_id` 自读策略，支持登录前解析成员关系。
- 全局参考表（`tenants`、`users`、`role_definitions`、
  `question_template_versions`）无 RLS，`app_runtime` 仅 SELECT；写入只经
  `app_migrator`/种子并写 `audit_events`。
- `outbox_events` 另有 `app.outbox_publisher='on'` 的 SELECT 策略，仅供内部
  Publisher 进程。

## 5. 关键不变量与落点

| 不变量 | 代码位置 |
|---|---|
| 三状态分离 | `domain/enums.py`、`db/models/requirement.py`、`presenters.py`、`Badges.tsx` |
| 自动确认仅限 USER_STATEMENT | `domain/requirement/policies.py:allows_user_statement_confirmation`、`RequirementService.auto_confirm_user_statement`（所有类型、TO_CONFIRM、无歧义、非差异/冲突、用户本人）；仍只有 `TO_CONFIRM→CONFIRMED` |
| 确认不改核验 | `domain/requirement/policies.py` |
| 证据可定位 | `domain/text.py`、`EvidenceService`、`SchemaValidator` |
| 版本只追加 | `RequirementService` 只插入 `RequirementVersion`，不更新历史 |
| 报告快照 | `domain/report/builder.py` + `generate_report` 的 REPEATABLE READ |
| 受控删除 | `RetentionService`（状态机 + 职责分离 + 只清内容） |
| 顺序/幂等/租约 | `SessionRepository.allocate_*`、`SessionLeaseService`、`drain_session` |

## 6. 可观测性

- `infrastructure/observability/logging.py`：structlog + 白名单字段，正文/令牌/
  Prompt 永不落日志。
- `tracing.py`：OpenTelemetry，属性白名单。
- `metrics.py`：API、LLM、业务事件计数器（可接 OTLP）。
- `audit_events`：登录、会话控制、消息接收/失败、纠正、确认、撤回、制度核验、
  冲突解决、报告生成、删除请求/审批/驳回/执行。

## 7. 问题计划与追问推进（question_planning）

- 模板 1.0.1 为每个问题定义 `required_fields`（原始问句最低限度要回答的字段）与
  `expected_fields`（理想完整字段）；`required_fields` 必须是 `expected_fields` 的非空子集。
- 新建会话选择同一模板下最新 `PUBLISHED` 版本；已有会话保持创建时的
  `template_version`，不自动迁移。
- 节点 `answer_coverage_json` 保存 `required_fields`、`expected_fields`、`covered_fields`、
  `missing_fields`、`follow_up_asks`、`partial`；全部是 JSONB，无需数据库迁移。
- 覆盖状态机：`expected_fields` 全量覆盖 → `ENOUGH_INFO`；仍有缺失时节点保持 `ASKED`，
  下一轮只追问排序第一的缺失字段（required 优先）。同一节点最多连续追问 2 次；
  第二次追问后仍缺则置 `ENOUGH_INFO`、`partial=true` 并保留 `missing_fields`，
  随后问题计划前进。用户后续补充仍可清空缺失字段与 `partial`。
- 追问轮次只推进实际提出的主问题；不再选择 related 小问题。
- 问题计划 API 返回每个缺失字段的 code/中文标签、`partial` 与 `follow_up_asks`；
  前端展示“待补充”和“部分收集”。

## 8. 助手回复生成（assistant_reply）

- `ReplyPolicy` 选择回复模式：`NONE`（LISTENING/PAUSED/`LISTEN`）、
  `SAFETY_FIXED`（`SENSITIVE_PRIVACY`）、`ASK_QUESTION_LLM`（概念/产品提问）、
  `REDIRECT_LLM`（`OFF_TOPIC`/`OUT_OF_SCOPE`）、`SUBSTANTIVE_LLM`（其余）。
  `NONE` 在 fallback/LLM 之前短路。
- substantive 回复由 `AssistantReplyService` 调用 LLM（prompt code
  `assistant_reply/v1.6.0`）；回复先确认理解，再围绕本轮主问题或冲突问题展开；
  v1.6.0 支持 `question_kind=CONFLICT` 与新增 `performed_actions` 状态词。
- redirect/explain 使用 `redirect_reply/v1.1.0`：OFF_TOPIC 简短回应后拉回；
  OUT_OF_SCOPE 先说明边界（不执行真实排班、审批发布或写生产系统，不承诺记录）
  再拉回；ASK_QUESTION 解释概念/产品能力后拉回。连续跑题次数从最近分析派生，
  阈值默认 2。
- 回复允许同一主问题的多个问句/备选（如“A？还是 B？”），不再限制问号数量；
  确认句必须用陈述句。`AssistantReplyValidator` 保留 `used_question_id`、
  grounding、DLP 与状态断言校验，不做问号计数；substantive 回复的
  `referenced_values` 必须来自 allowed_values，但允许正文自然改写（不要求逐字出现）；
  文本中的 `REQ-编号` 必须来自允许台账。
- redirect/explain 回复不引用业务字段值，`referenced_values` 保持空数组；
  validator 不对该类回复做业务值 grounding 拒绝，但仍检查 DLP、禁止状态断言
  与问题归属。redirect/explain 的 LLM 回复若 `used_question_id` 等于本轮计划主问题，
  则该问题被标记为 `ASKED`；只使用锚点或未实际提问时保持计划状态不变。
- 存在待补充字段时，LLM 只追问排序第一的缺失字段，不重复完整主问题；回复提案
  通过 `asked_missing_field` 声明追问字段 code，validator 校验该 code 而不是
  要求文本逐字出现字段标签。`ResponseComposer` 回退模板同样只问第一个缺失字段，
  且不输出“已记录 N 个维度信息”或原始字段 code；计划问题 fallback 直接使用问题
  文本，不再拼接“我先确认一个问题”。
- 单次超时 10 秒，最多 2 次尝试；超时/瞬时错误重试一次；仍失败或校验不通过时
  回退 `ResponseComposer` 模板，消息仍可 `COMPLETED`。
- `SENSITIVE_PRIVACY` 保持确定性话术；redirect/explain 失败回退固定话术；
  LISTENING/PAUSED 不创建任何 assistant 消息。
- 只有实际提出主问题的回复才把该问题节点标记为 `ASKED`；安全回复、产品帮助回复
  和空回复不改变问题计划状态。
- 聊天控制：`SKIP`/`DEFER` 更新问题节点（带 `requirement_actions` 时改为需求动作）；`LISTEN`/`RESUME` 控制会话状态；HTTP controls 已退役；
  `REPORT` 创建阶段报告请求；`CLOSE_SESSION` 关闭会话且不产生回复。
- 确认/撤回采用两步动作：第一轮写 `sessions.pending_action_json` 并询问，
  第二轮读取 `confirmation_decision` 后才执行或取消。
- 差异更新：同一需求同字段值变化时，追加版本但保持 `TO_CONFIRM`，pending action
  记录 `DISCREPANCY`；回复问“之前 X，现在 Y，按最新 Y 更新吗？”。确认后
  `CONFIRMED`；拒绝时追加回退版本（旧值），恢复差异前状态并记录
  `USER_REJECTED_CHANGE`。
- 回复文本在持久化前经 DLP 扫描；命中禁止类别回退模板，可脱敏类别保存脱敏文本。
- `assistant_reply_enabled=false` 是 kill switch；无新增运行时依赖，LLM 调用仍在
  Worker 内执行。reply 调用以 `assistant_reply/v1.5.0` 或 `redirect_reply/v1.1.0`
  记录到 `llm_calls`。

## 8.1 HTTP surface 与本地验证台

- 生产交付是**对话 API 唯一入口**，不部署 Web UI。`frontend/` 只用于本地验证与演示。
- `GET /messages/{id}/analysis` 为**只读**解析读取：返回最新解析与历史尝试（意图、
  维度、抽取字段、歧义、风险、模型/prompt），用于右侧“本轮理解”面板。
  `POST /analyses/{id}/corrections` 与 `POST /analyses/{id}/feedback` 仍不恢复；
  `message_analyses`、`extracted_fields`、`analysis_corrections`、
  `analysis_feedback` 表保留。
- 本地验证台右侧包含“本轮理解 / 冲突 / 报告”；“本轮理解”默认跟随最新用户消息，
  点击历史消息可固定，支持“回到最新”，切换会话时清空固定。面板只读，需求详情
  只读；确认/编辑/撤回/状态/制度核验/冲突解决/跟进更新的 HTTP 端点与前端按钮均已退役，
  相关动作通过对话完成。`POST /sessions/{id}/reports` 仅在 local/test 挂载。
- `GET /sessions/{id}/messages` 契约不变；前端用 `useInfiniteQuery` 读取
  `next_cursor`，首次自动加载全部页，按 `message_order` 去重排序；SSE
  `agent.message.completed` / `message.accepted` / `requirement.*` 后失效并重新
  获取完整历史。
- 本地 Web 使用 dev-only `POST /auth/dev-login`（仅 `APP_ENV=local|test` 且
  `AUTH_MODE=local` 挂载）：不校验密码但签发与 `/auth/login` 相同的真实 JWT，
  Principal/租户/RLS 不变；`GET /auth/dev-users` 返回 allowlist 演示账号。
  生产/预发不注册该路由，`/auth/login` 与 OIDC 路径不变。

## 8.2 报告生成与下载

- 会话处于 `COLLECTING`、`CLARIFYING`、`REVIEWING` 或 `LISTENING` 时均可生成
  阶段/最终/变更报告；成功写入快照后迁移到 `REPORT_READY`。已处于
  `REPORT_READY` 的会话可继续生成新版本，不重复做状态迁移。
- 报告请求异步执行；`GET /report-requests/{id}` 返回 `status` 与失败时的
  `error_code`。前端轮询到 `FAILED` 显示错误码，等待窗口内未完成时提示
  “报告仍在生成，请稍后刷新”，不把未完成当成成功或失败。
- 报告列表、Markdown 预览和下载继续基于不可变 `report_snapshots`；失败请求
  不产生可用快照，已有 `READY` 报告保持可读。

## 9. 验证与运维（2026-12-01）

- 最终门禁：`pytest` 194 passed；`ruff`/`pyright` 0；冻结评测意图 1.000、关键字段 F1 1.000；
  DLP 10、冲突 21、安全矩阵（租户/角色/Prompt Injection/日志白名单）通过；
  前端 typecheck/lint/unit/build 通过。
- 韧性：`tests/integration/test_worker_kill.py` 真实子进程 kill（事务回滚、租约存活、
  `fencing_token` 递增、旧 token 拒绝、消息恰好一次）；`tests/contract/test_sse_events.py`
  验证 `Last-Event-ID` 只补拉游标之后的事件。
- 运维：备份/恢复与 RPO/RTO 见 [runbooks/backup_restore.md](runbooks/backup_restore.md)；
  API 使用见 [api.md](api.md)。
- 管理员紧急访问（T159）：`emergency_access_requests`（迁移 0003，RLS）、申请/审批/执行
  端点、15 分钟单次只读与 `admin.emergency_access` 审计。
- Phase 11/12/13：CHANGE 报告前后版本/字段并仅重复变化的冲突/待跟进项、
  会话场景/范围变更重算、院区/科室/病区与标签范围授权、外部确认待跟进、
  报告范围/风险渲染、Markdown 导出 `report.exported` 审计、报告 P95 测试。
- 已知缺口：真实模型验收样本（T171）与容量/真实模型延迟评审（T175）等待院方输入；
  跨租户无成员关系的紧急访问不在 MVP。
