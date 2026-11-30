# 架构说明（实现版）

> 对应设计文档：`specs/001-requirement-collection-mvp/plan.md`、`research.md`、`data-model.md`。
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
9. `QuestionPlanService` 更新覆盖度、处理 DEFER；`ResponseComposer` 生成
   “一个主要问题 + 最多两个同维度小问题”（LISTENING 不自动追问）。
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
| 无自动确认 | `domain/requirement/transitions.py`（仅 `TO_CONFIRM→CONFIRMED`）、`RequirementService.confirm` |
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
