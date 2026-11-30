# SSE Event Contract

**Feature**: [spec.md](../spec.md) | **Plan**: [plan.md](../plan.md) | **Data Model**: [data-model.md](../data-model.md)

**Scope**: 三栏工作台的实时通知契约。SSE 只是“有新事实”的通知通道；事件正文持久化在 `session_events`，前端收到事件后按需用 REST 拉取权威快照。技术方案来源：V2.0 第 7.6 章。

---

## 1. 连接与恢复

| 项目 | 规则 |
|---|---|
| 端点 | `GET /api/v1/sessions/{session_id}/events` |
| 认证 | 同源 HttpOnly/Secure/SameSite Cookie 优先；Bearer 场景用 `fetch` + `ReadableStream`；禁止把长期 Token 放 Query |
| 绑定 | 一个连接只订阅一个 Session；连接时校验当前用户仍有读取权 |
| 事件序号 | 每个 Session 内 `event_seq` 单调递增，来自 `session_events` |
| 重连 | 客户端发送 `Last-Event-ID: <event_seq>`；服务端补拉 `event_seq > Last-Event-ID` 的事件 |
| 保留窗口 | 超过保留窗口返回 `reset_required` 事件；前端重新获取 Session/Requirement/Report REST 快照 |
| 权限撤销 | 成员被撤销或范围变化后，现有 SSE 连接必须停止推送并断开 |
| 心跳 | 定期发送注释行 `: keep-alive`；不作为业务事件 |
| 幂等 | 同一事件可能重复投递；前端按 `event_seq` 去重 |

**Last-Event-ID 示例**：

```http
GET /api/v1/sessions/{session_id}/events
Accept: text/event-stream
Last-Event-ID: 1042
```

服务端输出格式：

```text
id: 1043
event: requirement.updated
data: {"requirement_id":"uuid","display_no":"REQ-008","version_no":4,"changed_fields":["minimum_staff"],"session_revision":31}
```

---

## 2. 事件类型与必需字段

| Event | 必需字段 | 用途 |
|---|---|---|
| `message.accepted` | `message_id`、`message_seq`（`input_seq`）、`processing_status` | 消息已入库，进入队列 |
| `message.processing` | `message_id`、`stage` | 处理阶段变化（QUEUED/PROCESSING） |
| `analysis.completed` | `message_id`、`analysis_id`、`analysis_status` | 右侧解析面板更新 |
| `analysis.corrected` | `analysis_id`、`correction_id`、`revision` | 展示人工纠正，原解析不变 |
| `requirement.created` | `requirement_id`、`display_no`、`version_no` | 左侧新增需求卡 |
| `requirement.updated` | `requirement_id`、`version_no`、`changed_fields` | 左侧需求卡刷新 |
| `requirement.confirmed` | `requirement_id`、`version_no`、`confirmed_by` | 已确认状态 |
| `authority.verified` | `requirement_id`、`verification_id`、`authority_status` | 制度核验状态变化 |
| `conflict.created` | `conflict_id`、`requirement_ids`、`status`、`impact_level` | 新冲突卡片 |
| `conflict.updated` | `conflict_id`、`requirement_ids`、`status` | 冲突变化 |
| `conflict.resolved` | `conflict_id`、`resolution_summary` | 冲突解决 |
| `question_plan.updated` | `plan_revision`（即 `sessions.question_plan_revision`）、`next_question_id` | 当前问题计划变化 |
| `session.state_changed` | `old_state`、`new_state`、`session_revision` | 会话状态变化 |
| `agent.message.completed` | `message_id`、`content` | 助手回复完成 |
| `report.ready` | `report_id`、`report_version`、`snapshot_revision` | 报告可查看 |
| `processing.failed` | `message_id`、`error_code`、`retryable` | 处理失败与重试入口 |
| `reset_required` | `reason`、`latest_event_seq` | 事件窗口失效，需重新拉快照 |

**通用规则**：
- `data` 只含 UI 刷新所需的最小标识与状态，不含消息全文、Prompt、Token 或其他 Session 数据。
- 事件 `event_seq` 必须与 `session_events` 一致；Redis Pub/Sub 仅作唤醒，正文从 PostgreSQL 查询。
- 前端不得仅凭事件推断最终业务状态；事件后必须能用 REST 查询到对应事实。

---

## 3. 事件与三栏联动

| 面板 | 订阅事件 | 刷新动作 |
|---|---|---|
| 左侧需求清单 | `requirement.created/updated/confirmed`、`authority.verified`、`conflict.*` | 失效需求列表与统计 Query，必要时拉取详情 |
| 中间对话区 | `message.accepted/processing`、`agent.message.completed`、`processing.failed`、`session.state_changed` | 追加/更新消息状态，显示发送/排队/解析/失败 |
| 右侧本轮意图理解 | `analysis.completed`、`analysis.corrected`、`question_plan.updated` | 加载 `message_id` 对应解析与下一问 |
| 报告入口 | `report.ready` | 失效报告列表，显示新版本 |

---

## 4. 静默倾听与暂停

- `LISTENING`：仍接收普通消息；每个 `analysis.completed` 照常更新左右面板，但不得产生 `agent.message.completed` 的自动追问。
- `PAUSED`：只接受 `RESUME`/`CLOSE` 等控制命令；普通消息返回 `409 SESSION_CLOSED` 或领域错误（具体由控制 API 定义），不得静默丢弃。
- `CLOSED`：只读；重新开启需明确授权操作并产生审计。

---

## 5. 客户端状态机（前端）

```text
CONNECTING → OPEN → (event*) → OPEN
                 ↘ ERROR → RECONNECTING → OPEN
                              ↘ reset_required → RESET → REST snapshot → RECONNECTING
```

- 断线期间不清空已有 UI；显示“连接中断，正在恢复”，并停止乐观更新。
- 收到 `reset_required` 后必须重新获取 Session 快照、需求列表、最近分析与报告列表，再恢复订阅。
- 权限撤销后服务端断开；前端跳转到无权限提示，不保留敏感缓存。

---

## 6. 契约测试要点

1. 同一 Session 的 `event_seq` 严格递增，`(session_id, event_seq)` 唯一。
2. 重连带 `Last-Event-ID` 时，服务端返回该序号之后的事件且不重复。
3. `reset_required` 后前端重新拉取快照，状态与数据库一致。
4. 跨租户/无权限用户建立 SSE 连接返回 403/404，且不推送任何事件。
5. 权限撤销后 5 秒内连接关闭（按实现配置），后续事件不推送。
6. 事件 payload 不包含消息正文、Token、Prompt 或审计敏感字段。
