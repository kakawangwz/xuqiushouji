# Quickstart Validation Guide

**Feature**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md) | **Data Model**: [data-model.md](./data-model.md) | **Contracts**: [contracts/](./contracts/)

**Status**: 本仓库当前尚未生成实现代码。以下命令与场景是**实现后的验收指南**，用于确认 MVP 端到端行为；命令入口可按实际工程调整，但语义与预期结果必须保持。

---

## 1. 前置条件

| 依赖 | 版本 | 用途 |
|---|---|---|
| Python | 3.14.x | API / Worker |
| uv | 当前稳定版 | 依赖与虚拟环境 |
| Node.js | 当前 Active LTS（锁定补丁版本） | 前端构建 |
| Docker + Docker Compose | 当前稳定版 | 本地 PostgreSQL / Redis |
| PostgreSQL | 18.7（或 17.12 兼容子集） | 唯一业务事实源 |
| Redis | 8.2 Extended 或 7.4 Extended | Celery Broker / Pub/Sub |
| 模型端点 | 院方批准或本地 Mock | LLM 解析；自动化用 Mock |

---

## 2. 本地启动

```bash
# 1. 环境变量（不要提交真实 Secret）
cp .env.example .env

# 2. 启动基础设施
docker compose -f deploy/compose/docker-compose.yml up -d postgres redis

# 3. 后端依赖与迁移
uv sync
uv run alembic upgrade head

# 4. 种子数据：租户、用户/成员、角色、通用模板 V1
uv run python -m roster_agent.config.seed \
  --tenant-code pilot-hospital \
  --template-code hospital_roster_general \
  --template-version 1.0.0

# 5. 启动 API（另开终端）
uv run uvicorn apps.api.main:app --reload --port 8000

# 6. 启动 Worker（另开终端；队列分离）
uv run celery -A apps.worker.celery_app worker -Q session-drain --loglevel=INFO
uv run celery -A apps.worker.celery_app worker -Q reports --loglevel=INFO
uv run celery -A apps.worker.celery_app worker -Q outbox --loglevel=INFO

# 7. 前端（另开终端）
npm --prefix frontend install
npm --prefix frontend run dev
```

**默认地址**：前端 `http://localhost:5173`；API `http://localhost:8000`；OpenAPI `http://localhost:8000/openapi.json`。

**本地认证**：无 IdP 时使用种子本地账号；生产优先 OIDC/SAML。任何环境都不得允许匿名写入或默认密码。

**Mock 模型**：自动化测试默认 `LLM_PROVIDER=mock`，按固定 fixture 返回 `AnalysisProposal`；手工验证可切换到院方批准端点。

---

## 3. 端到端验证场景

### V1. 创建会话与首轮需求抽取（SC-007、AC-001、AC-002）

1. 登录，`GET /api/v1/auth/me` 返回租户、角色与范围。
2. `POST /api/v1/sessions`，`scenario_type=NEW_SYSTEM`，返回 `201`、`status=INIT`、模板版本。
3. `POST /sessions/{id}/messages`，内容：“我们想做一个医院排班系统，先了解普通病区护理排班。”
4. 轮询 `GET /messages/{message_id}` 或订阅 SSE，直到 `processing_status=COMPLETED`。
5. 打开三栏工作台：左侧出现需求卡；右侧显示主/附加意图、维度、字段、来源片段与下一问。

**Expected**: 不弹出 17 题长问卷；首轮为开放式问题；需求卡包含类型、处理状态、来源与更新时间。

### V2. 多意图 + 静默 + 修改 + 延后（AC-004、AC-005、AC-006、AC-007）

发送：“先别问了，我想想。另外普通病区夜班从 2 个改成 3 个，报表先放后面。”

**Expected**:
- 识别 `PAUSE_LISTEN`、`MODIFY_REQUIREMENT`、`DEFER` 多个意图并分别应用。
- Session 进入 `LISTENING`；连续发 3 条消息仍逐条解析，不自动追问。
- 生成新的 `RequirementVersion`，包含旧值 2、新值 3、来源消息与时间；历史版本不可变。
- 报表相关 `QuestionNode` 变为 `DEFERRED`。
- 新需求仍为 `RECORDED`/`TO_CONFIRM`，不因“改成 3”自动确认。

### V3. 确认与制度核验分离（AC-009、SC-002、SC-003）

1. 对一条涉及夜班工时的需求执行 `POST /requirements/{id}/confirm`，携带 `expected_version`。
2. 查看详情与 `requirement_status_history`。

**Expected**: `status=CONFIRMED`；`authority_status` 仍为 `TO_VERIFY`；存在 `USER_CONFIRMATION` 证据且绑定版本与确认人；无自动制度核验。

3. 以 `POLICY_VERIFIER`（授权范围）提交 `POST /requirements/{id}/authority-verifications`，提供文本引用（制度名称/文号/版本/条款/院内链接）。
4. 以 `TENANT_ADMIN` 尝试同一操作。

**Expected**: 核验人成功写入 `AUTHORIZED_VERIFIED`；管理员返回 `403`；系统不接受文件上传。

### V4. 字段纠正与版本冲突（AC-011）

1. 在右侧纠正某抽取字段，`POST /analyses/{analysis_id}/corrections`，不传 `apply_to_requirement_id`。
2. 再以 `apply_to_requirement_id` + 匹配的 `expected_requirement_version` 提交。
3. 用过期版本再次提交确认或修改。

**Expected**: 第一次只写 `analysis_corrections`，原 Analysis 不变；第二次创建新 `RequirementVersion`；过期版本返回 `409 VERSION_CONFLICT`，前端提示重新核对。

### V5. 冲突检测与解决（AC-010、SC-006）

1. 先在普通病区夜班最低人数写“2 人”（HARD）。
2. 再写“3 人”（HARD），同一范围/班次/有效期。

**Expected**: 生成 `Conflict` 与 `conflict_requirements`，双方版本/证据可还原，`impact_level` 展示；不自动选择一方；`QuestionPlanner` 生成一个聚焦澄清问题。

3. 以有权限用户 `POST /conflicts/{id}/resolve` 记录结论。

**Expected**: 冲突 `RESOLVED`；相关需求转 `TO_CONFIRM`/`TO_CLARIFY`，不得直接恢复历史 `CONFIRMED`。

### V6. 报告快照不可变（AC-013、SC-010）

1. 生成 `STAGE` 报告，记录 `report_version`、`snapshot_revision`、`snapshot_hash`、`content_hash`。
2. 继续对话并新增/修改需求。
3. 再次获取原报告 Markdown 与 Hash。
4. 生成新的 `STAGE` 报告。

**Expected**: 原报告内容与 Hash 完全不变；新报告版本递增；`report.ready` 事件送达；报告包含来源证据、制度核验状态、未决项与“未处理输入”（如有失败消息）。

### V7. 租户隔离、RLS 与 DLP（AC-014、AC-015、SC-001、SC-013）

1. 用租户 A 用户访问租户 B 的 Session/Message/Report。
2. 用仅授权科室甲的成员查询科室乙数据。
3. 发送包含患者姓名/病历号/身份证号的消息。
4. 检查应用日志、LLM 请求与报告输出。

**Expected**: 跨租户/跨范围返回 403/404 且不泄露存在性；可可靠脱敏时只保存脱敏正文并提示；无法可靠脱敏时返回 `422 SENSITIVE_CONTENT_REQUIRES_REDACTION`，不落原文、不调用模型、不写普通日志。DLP 冻结样例集上禁止采集类别漏检为 0，可脱敏类别误拒率 ≤5%（SC-013）。

### V8. 顺序、幂等、租约与恢复（AC-016 ~ AC-020）

1. 同一 Session 快速发送 3 条消息，重复投递 `drain_session`。
2. 对同一 `Idempotency-Key` 重复发送消息。
3. 在 Worker 处理中 kill 进程并等待租约过期。
4. 断开 Redis Pub/Sub 后重连 SSE。

**Expected**: 只按 `input_seq` 顺序处理；重复任务只落库一次；新 Worker 获取更高 `fencing_token`，旧结果不能提交；SSE 按 `Last-Event-ID` 从 `session_events` 补拉，不丢最终状态。

### V9. 会话恢复与三栏联动（SC-008、AC-012）

1. 在会话进行中刷新页面、断网、重新登录。
2. 从历史会话列表恢复。
3. 点击左侧需求卡。

**Expected**: 消息顺序、需求状态、证据、问题计划与最近报告版本一致；点击需求卡定位到来源消息并高亮，右侧显示对应解析/需求详情。

### V10. 受控删除与留存（FR-042）

1. 以 `TENANT_ADMIN` 创建 `MESSAGE_CONTENT` 删除请求，记录 `request_id`；重复相同 `Idempotency-Key` 不产生第二条请求。
2. 以 `TENANT_ADMIN` 调用 approve/execute，预期 403。
3. 以 `PLATFORM_ADMIN` 创建一条紧急删除请求（不要自行审批）。
4. 以另一名 `PLATFORM_ADMIN` 审批该请求；记录审批人。
5. 由审批人或另一名 `PLATFORM_ADMIN` 执行，执行者不得是请求者。
6. 查询 `audit_events` 与相关证据/审计记录。

**Expected**: `TENANT_ADMIN` 的 approve/execute 返回 403；`PLATFORM_ADMIN` 不得审批/执行自己创建的请求；`expected_status` 不匹配返回 409；仅消息正文/报告内容按策略删除/脱敏，证据、确认、审计与撤回需求保留；请求/审批/驳回/执行全部有审计。

---

## 4. 测试命令

```bash
# 后端单元 / 领域状态机
uv run pytest tests/unit -q

# 仓储、RLS、组合外键、事务与快照
uv run pytest tests/integration -q

# REST / SSE 契约
uv run pytest tests/contract -q

# 受控删除契约（FR-042）
uv run pytest tests/contract/test_admin_deletion.py -q

# 安全矩阵（租户越权、DLP、Prompt Injection、权限）
uv run pytest tests/security -q

# DLP 冻结样例集（SC-013；由 T153 创建）
uv run pytest tests/security -q --dlp-suite frozen-v1

# Worker 顺序、幂等、租约、fencing、故障注入
uv run pytest tests/integration/test_worker_recovery.py -q

# LLM 冻结评测（需 Mock 或批准端点）
uv run pytest tests/evals -q --eval-suite frozen-v1

# 三栏 E2E
npm --prefix frontend run test:e2e

# 负载（SC-009 基线：最近 20 轮 + 台账摘要 ≤12k tokens，单条消息 ≤2,000 字符；100 活跃 Session，Mock Provider）
uv run locust -f tests/performance/locustfile.py --headless -u 100 -r 10 --run-time 5m
```

**发布门禁**（与宪章 VIII 一致）：关键意图路由准确率 ≥95%；关键字段抽取 F1 ≥90%（SC-005 关键字段清单）；关键字段来源可定位 100%；已知高危冲突漏检 0（SC-006 高危冲突集）；核心状态控制路径 100%；严重错误确认 0；DLP 禁止采集类别漏检 0（SC-013）。

---

## 5. 预期结果与验收映射

| 场景 | 对应需求/成功标准 |
|---|---|
| V1 首轮抽取 | US1、FR-001/005/023、SC-007 |
| V2 多意图/静默/修改/延后 | US1/US4、FR-006~012/024~027、AC-002~007 |
| V3 确认与制度核验 | US2、FR-013/016/039/041、SC-002/003、AC-009 |
| V4 纠正与版本冲突 | US2/US3、FR-017/040、AC-011 |
| V5 冲突 | US5、FR-019、SC-006、AC-010 |
| V6 报告快照 | US6、FR-028~033、SC-010、AC-013 |
| V7 隔离与 DLP | FR-034~038、SC-001、SC-013、AC-014/015 |
| V8 顺序/幂等/租约 | FR-006、SC-011、AC-016~020 |
| V9 恢复与联动 | US7、FR-002/021/022、SC-008、AC-012 |
| V10 受控删除 | FR-042、T158/T165 |

---

## 6. 常见问题

| 现象 | 检查 |
|---|---|
| 迁移失败 | 确认 PostgreSQL 版本、扩展 `pgcrypto`、Alembic head 与迁移顺序 |
| Worker 不处理消息 | 检查 Outbox Publisher、Redis 连通性、`session_processing_leases` 是否过期 |
| 报告一直等待 | 检查 `report_requests.requested_after_input_seq` 屏障与 `FAILED_FINAL` 消息 |
| SSE 无事件 | 检查 `session_events` 是否写入、`Last-Event-ID`、Redis Pub/Sub 与权限 |
| 401/403 | 检查 OIDC/本地会话、租户成员关系、角色/范围与会话资源级授权 |
| 模型返回 Schema 错误 | 检查 Prompt/Schema 版本、`analysis_proposal.schema.json`、Pydantic `extra='forbid'` |

---

## 7. 验证结果（2026-12-01，本地 Docker）

| 场景 | 结果 | 证据 |
|---|---|---|
| 环境 | PASS | PostgreSQL 18.7 + Redis 8.2；`alembic upgrade head`（0001→0002）；`migration_check` 无漂移 |
| V1 首轮抽取 | PASS | Playwright `test_us1_capture`（19.8s）；集成测试 Worker 主链路 |
| V2 多意图 / 静默 / 修改 / 延后 | PASS | 冻结评测 EV-06（PAUSE_LISTEN + MODIFY + DEFER）；US4 E2E 静默/暂停/恢复/延后；“报表放后”由单测覆盖；实机三连发（deepseek-flash）：REQ-001 由 V1（2 人）追加为 V2（3 人），状态保持 `TO_CONFIRM`，模型输出 `requirement_references: [REQ-001]`；`test_modify_requirement`（显式引用 + 唯一目标推导） |
| V3 确认与制度核验分离 | PASS | `test_requirement_actions` + US2 E2E |
| V4 字段纠正与版本冲突 | PASS | `test_requirement_actions`（纠正 / 409）+ US2 E2E（编辑生成 V2） |
| V5 冲突检测与解决 | PASS | US5 E2E + 冻结冲突集（六类 + 负例） |
| V6 报告快照不可变 | PASS | US6 E2E + 集成测试 report snapshot |
| V7 租户隔离 / RLS / DLP | PASS | `test_rls`（fail-closed、跨租户插入、参考表只读）+ SC-013 DLP 冻结集 |
| V8 顺序 / 幂等 / 租约 | PASS | 契约幂等 + 锁刷新 + `test_lease_fencing`（租约过期、旧 token 提交被拒并回滚）+ `test_worker_kill`（真实子进程 kill：事务回滚、租约存活、新 fence=2、旧 token 拒绝、消息恰好一次）+ `test_sse_events`（`Last-Event-ID` 只补拉游标之后的事件，顺序/去重/敏感字段断言） |
| V9 恢复与三栏联动 | PASS | US7 E2E（刷新 / 历史恢复）+ US3 E2E（证据链定位） |
| V10 受控删除 | PASS | `test_admin_deletion`（职责分离、审计、终态） |
| 负载 | 部分 | 100 用户 / 5 分钟：13,891 请求、0 失败、P95 2s；部署容量评审未做 |
| 评测 | PASS（Mock） | 冻结集意图准确率 1.000、关键字段 F1 1.000；真实模型验收集未冻结 |

未执行项：真实模型验收样本拆分、部署容量评审。
