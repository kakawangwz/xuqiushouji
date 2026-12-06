# 医院排班需求收集 Agent MVP

把多轮自然语言对话沉淀为**可追溯、可确认、可制度核验、可快照报告**的需求台账。
生产形态是 HTTP-only 服务；本仓库的三栏 Web 只用于本地验证：左侧需求清单 / 中间对话区 / 右侧冲突/跟进与报告。分析展示、字段纠正与反馈 API 已删除，需求详情为只读。

- 规格：[specs/001-requirement-collection-mvp/spec.md](specs/001-requirement-collection-mvp/spec.md)
- 计划：[plan.md](specs/001-requirement-collection-mvp/plan.md)
- 任务：[tasks.md](specs/001-requirement-collection-mvp/tasks.md)
- 数据模型：[data-model.md](specs/001-requirement-collection-mvp/data-model.md)
- 契约：[REST](specs/001-requirement-collection-mvp/contracts/rest-api.md) ·
  [SSE](specs/001-requirement-collection-mvp/contracts/sse-events.md) ·
  [AnalysisProposal Schema](specs/001-requirement-collection-mvp/contracts/analysis-proposal.schema.json)
- 宪章：[openspec/constitution.md](openspec/constitution.md)（v2.0.0，取代 `.specify/memory/constitution.md`；旧文件为历史基线）
- 实现架构：[docs/architecture.md](docs/architecture.md) · API 使用：[docs/api.md](docs/api.md)
- 运维手册：[备份与恢复](docs/runbooks/backup_restore.md)
- 已退役能力：`intent-analysis-panel`（change 5 归档时移除；本地验证台不再提供意图理解面板）

## 架构（模块化单体）

| 进程 | 职责 |
|---|---|
| API (`apps/api`) | 认证/授权/DLP/写入与查询、SSE；**不等待模型** |
| Agent Worker (`session-drain`) | 单会话消息串行处理 + 一次联合 LLM 解析 |
| Report Worker (`reports`) | 基于不可变快照的 Markdown 报告 |
| Outbox Publisher (`outbox`) | 事务性 Outbox → Redis 唤醒 |
| PostgreSQL 18 | 唯一事实源；全部 tenant-owned 表启用 RLS + 组合外键 |
| Redis | Celery Broker、Pub/Sub 唤醒、限流；**不保存唯一业务状态** |
| React + TS + Vite | 本地验证台（非生产 UI）；REST 快照为事实，SSE 只做失效通知 |

分层：`domain`（无框架依赖）→ `application`（端口 + 用例）→ `infrastructure`（实现）→ `apps`（接口）。

## 快速开始（本地）

```bash
cp .env.example .env

# 1. 基础设施
docker compose -f deploy/compose/docker-compose.yml up -d postgres redis

# 2. 后端依赖与迁移（生产基线 CPython 3.14.x；requires-python 放宽到 >=3.12 便于本地运行）
uv sync --all-extras
uv run alembic upgrade head
uv run python -m roster_agent.config.migration_check

# 3. 种子：租户、访谈脚本模板 V2.0.0、演示账号
#    新建会话自动使用最新 PUBLISHED 模板；已创建会话继续使用创建时的模板版本。
#    如需兼容性测试或回滚演练，可再执行一次 --template-version 1.0.1。
uv run python -m roster_agent.config.seed \
  --tenant-code pilot-hospital \
  --template-code hospital_roster_general \
  --template-version 2.0.0 \
  --with-demo-users

# 4. API
uv run uvicorn apps.api.main:app --reload --port 8000

# 5. Worker（三个终端或 -Q 合并）
uv run celery -A apps.worker.celery_app worker -Q session-drain --loglevel=INFO
uv run celery -A apps.worker.celery_app worker -Q reports --loglevel=INFO
uv run celery -A apps.worker.celery_app beat --loglevel=INFO   # Outbox 定时投递

# 6. 前端（仅本地验证）
npm --prefix frontend install        # 首次运行会生成 package-lock.json（请提交）
npm --prefix frontend run dev
```

地址：前端 `http://localhost:5173/sessions`，API `http://localhost:8000`，OpenAPI `/openapi.json`。

本机打开 `http://localhost:5173/sessions` 会自动使用默认演示账号 `wang.nurse`，**不需要密码登录**。
用 `?as=<subject>` 直接切换账号，例如：

```text
http://localhost:5173/sessions?as=zhao.policy
http://localhost:5173/sessions?as=admin.tenant
```

顶部“切换用户”下拉可在演示账号间切换；切换会清空前端缓存并回到会话列表。
dev-login 仅在 `APP_ENV=local|test` 且 `AUTH_MODE=local` 时挂载，生产/预发不注册该路由。

前端不是生产交付物，只用于本地验证：需求详情只读，分析展示/纠正/反馈 API 已删除；
聊天区首次自动加载全部消息页（`next_cursor`），SSE 后重新获取完整历史。

### 演示账号（仅本地种子）

| 账号 | Web 本地验证 | API 密码 | 角色 |
|---|---|---|---|
| `wang.nurse` | 可直接切换 | `Pilot-Ward-2026!` | BUSINESS_USER + UNIT_MANAGER（普通病区） |
| `li.editor` | 可直接切换 | `Pilot-Editor-2026!` | PROJECT_EDITOR |
| `zhao.policy` | 可直接切换 | `Pilot-Policy-2026!` | POLICY_VERIFIER（普通病区） |
| `admin.tenant` | 可直接切换 | `Pilot-Tenant-2026!` | TENANT_ADMIN |
| `admin.platform.one` / `admin.platform.two` | 可直接切换 | `Pilot-Platform-2026!` | PLATFORM_ADMIN |

> Web 本地验证使用 `POST /auth/dev-login`（仅 local/test）；API 客户端/脚本继续使用 `POST /auth/login` 密码登录。两者签发相同的 JWT 与 Principal。

> 种子命令在生产环境（`APP_ENV=production`）会拒绝执行；生产必须对接医院 OIDC/SAML 并使用真实密钥。

### 使用 DeepSeek（OpenAI 兼容端点）

在本地 `.env`（已被 `.gitignore` 忽略）中配置，**不要把密钥写进仓库**：

```dotenv
LLM_PROVIDER=http
LLM_HTTP_ENDPOINT=https://api.deepseek.com/chat/completions
LLM_HTTP_MODEL=deepseek-flash
LLM_HTTP_API_KEY=<your-deepseek-key>
LLM_RESPONSE_FORMAT=json_object
LLM_MAX_TOKENS=8192
LLM_TIMEOUT_SECONDS=90
```

- DeepSeek 只支持 `json_object` 模式；系统会把 `AnalysisProposal` Schema 追加到系统提示。
- 真实模型的 UTF-16 偏移可能不精确：服务端会在脱敏正文中按 `raw_text` 定位并修复区间；
  `raw_text` 必须逐字存在，否则该字段被拒绝（证据优先）。
- 每次调用写入 `llm_calls`（provider / model / prompt 版本 / tokens / 延迟），不记录正文。
- 自动化测试始终使用 Mock Provider；真实端点仅用于手工/试点验证。

## 聊天控制意图

- 14 个路由意图：新增/修改/撤回/确认、延后/跳过、静默/恢复、报告/关闭、提问、跑题/敏感/超范围。
- `LISTEN`（“先别问了”）只解析记录，不产生任何 assistant 消息；`RESUME` 退出静默。
- `SKIP`/`DEFER` 由聊天意图直接更新问题节点；`REORDER` 只通过问题计划 API。
- `REPORT` 创建阶段报告请求；`CLOSE_SESSION` 关闭会话且不产生回复。
- 确认/撤回采用两步动作：先询问，下一轮按 `confirmation_decision` 确认或取消。
- 跑题/越界/概念提问由 `redirect_reply` LLM 简短回应并拉回；隐私投诉保持确定性；LLM 失败回退固定话术。

## 关键设计约束（宪章）

- **三套属性永不合并**：`requirement_type` / `status` / `authority_status` 在数据库、DTO、UI 与报告中独立存在。
- **确认 ≠ 核验**：确认只写 `requirement_confirmations` 与 `USER_CONFIRMATION` 证据；`authority_status` 只能由 `POLICY_VERIFIER` 改写。
- **自动确认仅限 USER_STATEMENT**：`PAIN_POINT`/`GOAL` 在无歧义、非差异、来源可定位且发送者为用户本人时自动确认；其他类型仍需显式确认，差异更新必须询问。
- **证据可定位**：抽取区间按 UTF-16 校验，`raw_text` 必须与脱敏正文区间完全一致，否则该字段被拒绝。
- **LLM 只出候选**：严格 Pydantic（`extra='forbid'`）+ Field Catalog + 区间校验；模型无工具、不能输出命令。
- **DLP 前置**：认证→授权→校验→DLP→入库；禁止采集类别直接拒绝且不落原文、不调用模型。
- **单会话串行**：`next_process_input_seq` + 租约 + fencing token；失败以独立事务记录，不产生半成品需求。
- **报告快照化**：`REPEATABLE READ` 读取，绑定 `snapshot_revision` / `snapshot_hash` / `content_hash`，后续对话不改变历史报告。

## 测试

```bash
uv run pytest tests/unit            # 状态机、冲突规则、DLP、Schema、快照、问题规划（无需数据库）
uv run pytest tests/security        # DLP 冻结集 + 租户/角色/Prompt Injection/日志白名单矩阵
uv run pytest tests/integration     # 真实 PostgreSQL + Mock LLM（先启动 compose 并执行种子）
uv run pytest tests/contract        # REST/SSE 契约（真实 PostgreSQL + 种子；无需 Worker）
uv run pytest tests/evals           # 冻结 LLM 评测（Mock Provider）
uv run pytest -q                    # 全部（当前 194 passed）
npm --prefix frontend run test:unit
npm --prefix frontend run test:e2e  # 需要 E2E_RUN=1 + 运行中的后端
```

发布门禁（宪章 VIII）：意图 ≥95%、关键字段 F1 ≥90%、来源可定位 100%、高危冲突漏检 0、严重错误确认 0、DLP 禁止采集漏检 0。

## 范围边界

不做真实排班求解、审批执行、班表发布、HR/HIS/考勤写入、自动法规判定、制度文件上传、多角色会签、实时多人协同。
报告仅 Markdown；移动端与语音持续监听不作为 MVP 验收目标。

## 版本管理

- 默认分支 `main`；新功能在 `feat/*` 分支开发并验证后合入。
- 本地首次提交使用了仓库级占位身份（`xuqiushouji <xuqiushouji@localhost>`）。推送到远端前请改为你的真实身份：
  ```bash
  git config --local user.name "你的姓名"
  git config --local user.email "你的邮箱"
  ```
- `.env`、`.venv/`、`node_modules/`、构建产物与本地诊断文件均已忽略；提交前用 `git status` 确认没有密钥进入暂存区。

## 验证状态（2026-12-01）

- 后端：`uv run pytest -q` **194 passed**（unit / integration / contract / security / evals）；
  `ruff` 0、`pyright` 0。覆盖 DLP 冻结集、RLS、审计、租户越权、Prompt Injection、日志白名单、
  真实进程 kill、SSE `Last-Event-ID` 补拉。
- 冻结评测：意图准确率 **1.000**、关键字段 F1 **1.000**（8 条冻结用例，Mock Provider）。
- 前端：`typecheck` / `lint`（0 errors）/ `test:unit`（27 passed）/ `build` 通过；
  Playwright E2E（9 个 spec / 11 tests，系统 Edge）已通过，需 `E2E_RUN=1` 与运行中的后端。
- 负载：100 用户 / 5 分钟 Mock Provider 运行，13,891 请求、0 失败、聚合 P95 2s。
- 数据库：`alembic upgrade head`（0001→0003）、`migration_check` 无漂移；
  `app_runtime` 非 Superuser/无 `BYPASSRLS`/不拥有表，参考表只读，RLS 租户隔离验证通过。
- 管理员紧急访问（T159）：申请 → 另一名平台管理员审批 → 15 分钟单次只读，
  执行写 `admin.emergency_access` 审计（`result_status`/`source_ip`）。
- Phase 11/12/13：CHANGE 报告列出 `V前 → V后` 与变更字段，并仅重复自上次同类型快照以来
  变化的冲突/待跟进项；场景/范围变更重算问题计划；院区/科室/病区与标签范围授权；
  创建会话校验范围；
  `EXTERNAL_CONFIRMATION_REQUIRED` 生成待跟进项；报告展示范围/风险；Markdown 导出写
  `report.exported` 审计；报告生成 P95 测试（≤30s）；UNIT_MANAGER 越界访问测试。
- 质量门禁签核见 `specs/001-requirement-collection-mvp/tasks.md` 的 T166 小节。

## 已知限制 / 待完善

- `migrations/versions/0001_initial_schema.py` 采用**绑定 ORM metadata** 的初始迁移：
  新建库与代码一定一致，但**模型变更必须新增迁移**，CI 的 `migration_check` 会拦截漂移。
  决策与理由见 `specs/001-requirement-collection-mvp/plan.md` 的 Migration Decision；
  生产冻结前仍需生成显式 DDL 基线并复验。
- 管理员紧急访问（T159）已实现；MVP 要求平台管理员对目标租户有有效成员关系
  （RLS），无成员关系的跨租户紧急访问不在本期范围。
- 真实模型验收样本拆分（T171）与部署容量/真实模型延迟评审（T175）等待院方输入，
  当前按约定跳过；冻结评测为确定性 Mock Provider 回归。
- 组织单位标签映射目前是 MVP 演示字典（普通病区→WARD_GENERAL 等）；未知标签对有范围
  授权的用户会被安全拒绝。生产前需替换为院方正式组织字典。
- 备份恢复见 [docs/runbooks/backup_restore.md](docs/runbooks/backup_restore.md)；
  生产 RPO/RTO 需院方确认。
- 前端 `package-lock.json` 已在首次 `npm install` 后提交；CI 使用 `npm ci`。
