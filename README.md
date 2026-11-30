# 医院排班需求收集 Agent（三栏工作台）MVP

把多轮自然语言对话沉淀为**可追溯、可确认、可制度核验、可快照报告**的需求台账。
三栏布局：左侧需求清单 / 中间对话区 / 右侧本轮意图理解。

- 规格：[specs/001-requirement-collection-mvp/spec.md](specs/001-requirement-collection-mvp/spec.md)
- 计划：[plan.md](specs/001-requirement-collection-mvp/plan.md)
- 任务：[tasks.md](specs/001-requirement-collection-mvp/tasks.md)
- 数据模型：[data-model.md](specs/001-requirement-collection-mvp/data-model.md)
- 契约：[REST](specs/001-requirement-collection-mvp/contracts/rest-api.md) ·
  [SSE](specs/001-requirement-collection-mvp/contracts/sse-events.md) ·
  [AnalysisProposal Schema](specs/001-requirement-collection-mvp/contracts/analysis-proposal.schema.json)
- 宪章：[.specify/memory/constitution.md](.specify/memory/constitution.md)

## 架构（模块化单体）

| 进程 | 职责 |
|---|---|
| API (`apps/api`) | 认证/授权/DLP/写入与查询、SSE；**不等待模型** |
| Agent Worker (`session-drain`) | 单会话消息串行处理 + 一次联合 LLM 解析 |
| Report Worker (`reports`) | 基于不可变快照的 Markdown 报告 |
| Outbox Publisher (`outbox`) | 事务性 Outbox → Redis 唤醒 |
| PostgreSQL 18 | 唯一事实源；全部 tenant-owned 表启用 RLS + 组合外键 |
| Redis | Celery Broker、Pub/Sub 唤醒、限流；**不保存唯一业务状态** |
| React + TS + Vite | 三栏工作台；REST 快照为事实，SSE 只做失效通知 |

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

# 3. 种子：租户、模板 V1.0.0、演示账号
uv run python -m roster_agent.config.seed \
  --tenant-code pilot-hospital \
  --template-code hospital_roster_general \
  --template-version 1.0.0 \
  --with-demo-users

# 4. API
uv run uvicorn apps.api.main:app --reload --port 8000

# 5. Worker（三个终端或 -Q 合并）
uv run celery -A apps.worker.celery_app worker -Q session-drain --loglevel=INFO
uv run celery -A apps.worker.celery_app worker -Q reports --loglevel=INFO
uv run celery -A apps.worker.celery_app beat --loglevel=INFO   # Outbox 定时投递

# 6. 前端
npm --prefix frontend install        # 首次运行会生成 package-lock.json（请提交）
npm --prefix frontend run dev
```

地址：前端 `http://localhost:5173`，API `http://localhost:8000`，OpenAPI `/openapi.json`。

### 演示账号（仅本地种子）

| 账号 | 密码 | 角色 |
|---|---|---|
| `wang.nurse` | `Pilot-Ward-2026!` | BUSINESS_USER + UNIT_MANAGER（普通病区） |
| `li.editor` | `Pilot-Editor-2026!` | PROJECT_EDITOR |
| `zhao.policy` | `Pilot-Policy-2026!` | POLICY_VERIFIER（普通病区） |
| `admin.tenant` | `Pilot-Tenant-2026!` | TENANT_ADMIN |
| `admin.platform.one` / `admin.platform.two` | `Pilot-Platform-2026!` | PLATFORM_ADMIN |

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

## 关键设计约束（宪章）

- **三套属性永不合并**：`requirement_type` / `status` / `authority_status` 在数据库、DTO、UI 与报告中独立存在。
- **确认 ≠ 核验**：确认只写 `requirement_confirmations` 与 `USER_CONFIRMATION` 证据；`authority_status` 只能由 `POLICY_VERIFIER` 改写。
- **不自动确认**：任何代码路径都不会把需求置为 `CONFIRMED`，除非调用 `POST /requirements/{id}/confirm`。
- **证据可定位**：抽取区间按 UTF-16 校验，`raw_text` 必须与脱敏正文区间完全一致，否则该字段被拒绝。
- **LLM 只出候选**：严格 Pydantic（`extra='forbid'`）+ Field Catalog + 区间校验；模型无工具、不能输出命令。
- **DLP 前置**：认证→授权→校验→DLP→入库；禁止采集类别直接拒绝且不落原文、不调用模型。
- **单会话串行**：`next_process_input_seq` + 租约 + fencing token；失败以独立事务记录，不产生半成品需求。
- **报告快照化**：`REPEATABLE READ` 读取，绑定 `snapshot_revision` / `snapshot_hash` / `content_hash`，后续对话不改变历史报告。

## 测试

```bash
uv run pytest tests/unit            # 状态机、冲突规则、DLP、Schema、快照、问题规划（无需数据库）
uv run pytest tests/security        # SC-013 DLP 冻结样例集（无需数据库）
uv run pytest tests/integration     # 真实 PostgreSQL + Mock LLM（先启动 compose 并执行种子）
uv run pytest tests/contract        # REST 契约（真实 PostgreSQL + 种子；无需 Worker）
uv run pytest -q                    # 全部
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

## 已知限制 / 待完善

- `migrations/versions/0001_initial_schema.py` 采用**绑定 ORM metadata** 的初始迁移（见文件头说明）：
  新建库与代码一定一致，但**模型变更必须新增迁移**，CI 的 `migration_check` 会拦截漂移。生产冻结前建议替换为显式 DDL 快照。
- 已验证（2026-11-29）：`ruff check`、`ruff format`、`pyright`、`pytest tests/unit tests/security`（60 passed），
  以及前端 `typecheck` / `lint` / `test:unit`（6 passed）/ `build` 均通过。
- 数据库已在本机实跑（PostgreSQL 18.7 + Redis 8.2）：`alembic upgrade head`（0001→0002）、
  `migration_check` 无漂移；`app_runtime`/`app_migrator` 角色与设计一致，RLS 租户隔离与
  “全局参考表只读”均验证通过。
- 端到端冒烟已通过：登录 → 建会话 → 发消息 → 4 字段 → 2 需求（TO_CONFIRM / TO_VERIFY）→
  STAGE 报告；确认不改变 `authority_status`；业务用户核验 403、核验人 201；报告快照不可变。
- 仍待补：`tests/integration`、`tests/contract`、Playwright E2E、Locust 压测与冻结评测套件。
- 性能/评测门禁（Locust、冻结 LLM 评测集）与完整 E2E 套件尚未落地，见 `tasks.md` 末尾状态说明。
- 前端 `package-lock.json` 需在首次 `npm install` 后提交，CI 才能使用 `npm ci`。
