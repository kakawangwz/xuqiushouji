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
9. `QuestionPlanService` 更新覆盖度、处理 DEFER；`AssistantReplyService` 生成
   “一个主要问题 + 最多两个同维度小问题”（LISTENING 不自动追问）；LLM 失败或
   校验不通过时回退 `ResponseComposer` 模板。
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
- 追问轮次不把 related 问题标记为 `ASKED`；只有实际提出的主问题才推进该节点。
- 问题计划 API 返回每个缺失字段的 code/中文标签、`partial` 与 `follow_up_asks`；
  前端展示“待补充”和“部分收集”。

## 8. 助手回复生成（assistant_reply）

- substantive 助手回复由 `AssistantReplyService` 调用 LLM（prompt code
  `assistant_reply`，版本 `v1.2.0`）；回复先确认理解，再给出本轮唯一主问题。
- `reply_text` 全篇最多一个问号；确认句必须用陈述句；主问题原文含多个问句时，
  模型必须压缩成一个问句。`AssistantReplyValidator` 仍按问号数量严格校验。
- 存在待补充字段时，LLM 只追问排序第一的缺失字段，不重复完整主问题；
  `ResponseComposer` 回退模板同样只问第一个缺失字段。
- 单次超时 10 秒，最多 2 次尝试；超时/瞬时错误重试一次；仍失败或校验不通过时
  回退 `ResponseComposer` 模板，消息仍可 `COMPLETED`。
- 安全/控制类回复（跑题、越界、隐私）保持确定性话术；`PRODUCT_HELP` 使用确定性
  产品能力介绍，不写入需求台账、不提出问题计划中的主问题；LISTENING/PAUSED
  不自动追问。
- 只有实际提出主问题的回复才把该问题节点标记为 `ASKED`；安全回复、产品帮助回复
  和空回复不改变问题计划状态。
- 回复文本在持久化前经 DLP 扫描；命中禁止类别回退模板，可脱敏类别保存脱敏文本。
- `assistant_reply_enabled=false` 是 kill switch；无新增运行时依赖，LLM 调用仍在
  Worker 内执行。reply 调用以 `assistant_reply/v1.2.0` 记录到 `llm_calls`。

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
