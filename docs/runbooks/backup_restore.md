# 备份与恢复 Runbook（MVP 试点基线）

> 设计依据：[research.md D-16](../../specs/001-requirement-collection-mvp/research.md)、
> 技术方案 §15.6。RPO/RTO 的最终数值必须由医院 IT 与业务负责人书面确认；
> 本文给出试点基线，不代表已批准的正式指标。

## 1. 目标与范围

| 项目 | 试点基线（待院方确认） |
|---|---|
| 备份对象 | PostgreSQL 全部业务事实：租户/成员、会话、消息、解析、需求与版本、证据、确认、冲突、待跟进、问题计划、报告快照、审计、任务/租约/Outbox |
| 全量备份 | 每日至少 1 次，保留期按院方数据留存策略 |
| 增量/PITR | 生产启用 WAL 归档或托管数据库 PITR；本地 Compose 不提供 PITR |
| RPO | 启用 PITR 时建议 ≤15 分钟；仅每日全量时实际为 ≤24 小时 |
| RTO | 建议 ≤4 小时（含实例准备、恢复、校验与切换） |
| 加密/存放 | 备份加密；生产至少一份跨存储域；访问最小化并审计 |
| 演练 | 每季度或每次大版本发布前至少一次恢复演练，并记录实际 RPO/RTO |

> 备份中包含业务数据与审计记录。按 FR-042/数据留存策略：撤回需求与审计记录不因备份恢复被
> 物理删除；受控删除请求的执行结果必须在恢复后仍然一致。

## 2. 账号与权限

- **禁止**使用业务运行账号 `app_runtime` 做备份/恢复（该账号不是表 Owner，受 RLS 约束）。
- 迁移/备份使用独立凭证；本地 Compose 以 `app_migrator` 承担迁移与运维，生产应再拆分
  专用备份角色与存储凭证。
- 备份文件不得包含明文密码、`.env`、LLM API Key 或 Token。
- 恢复环境的实例、磁盘与对象存储按院方安全要求加密并限制访问。

## 3. 本地/试点逻辑备份（pg_dump）

Compose 服务：`deploy/compose/docker-compose.yml`，容器 `roster-postgres`，数据库 `roster`。

```bash
# 0) 从交互输入读取密码，避免出现在命令历史/进程参数中
read -rsp "app_migrator password: " PGPASSWORD; echo; export PGPASSWORD

# 1) 全量自定义格式备份（-T 关闭 TTY，避免二进制损坏；-e PGPASSWORD 只传递变量名）
docker compose -f deploy/compose/docker-compose.yml exec -T -e PGPASSWORD postgres \
  pg_dump -U app_migrator -Fc roster > /secure/path/roster-$(date +%Y%m%dT%H%M%S).dump

# 2) 校验备份可读（列出内容，不恢复；可用本机客户端或容器内 pg_restore）
pg_restore --list /secure/path/roster-YYYYMMDDTHHMMSS.dump | head

# 3) 校验摘要并登记
sha256sum /secure/path/roster-YYYYMMDDTHHMMSS.dump
unset PGPASSWORD
```

要求：

- 备份目录不在仓库内，不进入 Git；文件名带时间戳与校验和。
- 备份完成后立即验证 `pg_restore --list`；只验证“任务成功”不算可恢复。
- 生产同步执行 WAL 归档/PITR 检查（托管数据库查看备份与 PITR 状态）。

## 4. 恢复流程（演练或事故）

> 原则：**先恢复到隔离实例并校验，再切换流量**。不要在在线库上直接覆盖恢复。

### 4.1 准备隔离实例

```bash
read -rsp "app_migrator password: " PGPASSWORD; echo; export PGPASSWORD

# 示例：新建空库（同一实例的隔离库，或独立实例）
docker compose -f deploy/compose/docker-compose.yml exec -T -e PGPASSWORD postgres \
  createdb -U app_migrator roster_restore_check
```

### 4.2 恢复全量（及可用的 PITR）

```bash
# 逻辑备份恢复到隔离库（PGPASSWORD 已在 4.1 中导出）
docker compose -f deploy/compose/docker-compose.yml exec -T -e PGPASSWORD postgres \
  pg_restore -U app_migrator -d roster_restore_check --clean --if-exists \
  < /secure/path/roster-YYYYMMDDTHHMMSS.dump

# 若生产使用 PITR：按数据库平台流程先恢复基础备份，再回放到目标时间点
unset PGPASSWORD
```

### 4.3 结构与一致性校验

```bash
# 指向恢复库执行迁移一致性检查（使用恢复库的 DATABASE_URL）
DATABASE_URL=postgresql+psycopg://app_migrator:<password>@localhost:5432/roster_restore_check \
  uv run python -m roster_agent.config.migration_check
```

至少核对：

1. Alembic 版本与发布版本一致，`migration_check` 无漂移。
2. 关键表行数与备份前基线一致（tenants/users/sessions/messages/requirements/
   requirement_versions/evidences/report_snapshots/audit_events）。
3. 抽样报告 `content_hash` 与备份前一致；需求版本链连续、无原地更新。
4. RLS 仍生效：无 `app.tenant_id` 时业务表 0 行；正确租户可见、随机租户不可见。
5. 全局参考表（tenants/users/role_definitions/question_template_versions）只读授权仍生效。
6. 审计连续性：恢复点之前的 `audit_events` 存在且未被改写。

### 4.4 业务冒烟

1. 本地账号登录成功（或 OIDC 可达）。
2. 打开一个历史会话：消息顺序、需求状态、证据、最近报告版本一致。
3. 发送一条测试消息（Mock Provider 环境），Worker 处理、SSE 事件与需求卡更新正常。
4. 触发受控删除请求（不执行）验证状态机可用；不得在恢复校验中执行真实删除。

### 4.5 切换与回滚

- 校验通过后再切换 API/Worker 的 `DATABASE_URL` 指向恢复实例，并重启进程。
- 切换前保留原实例只读；若校验失败，回退连接串，旧实例继续服务。
- 记录演练实际 RPO/RTO、失败点与改进项，归档到运维记录（不入 Git 的明文备份）。

## 5. 恢复后的必须动作

1. 确认 `alembic current` 与 `migration_check`。
2. 检查 `session_processing_leases`：过期租约可被新 Worker 夺取（fencing_token 递增），
   旧 Worker 结果不得提交。
3. 检查 `outbox_events` 未发布项与 `processing_jobs` 的 `RETRY_WAIT`，按需重新投递。
4. 检查报告请求屏障与 `FAILED_FINAL` 消息，避免恢复后重复处理。
5. 审计恢复操作本身（谁、何时、从哪个备份、恢复到哪个时间点）。

## 6. 禁止事项

- 不用 `app_runtime` 备份/恢复；不把备份、`.env` 或密钥提交到 Git。
- 不在未校验的恢复库上直接承载流量。
- 不因恢复而物理删除撤回需求、确认记录或审计记录。
- 不把“备份任务成功”当作“可恢复”；必须完成一次真实恢复演练。
