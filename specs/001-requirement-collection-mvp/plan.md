# Implementation Plan: 医院排班需求收集 Agent MVP（三栏工作台）

**Branch**: `001-requirement-collection-mvp` | **Date**: 2026-11-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-requirement-collection-mvp/spec.md`

## Summary

构建面向试点医院的对话式需求收集 Web 工作台：三栏布局（需求清单 / 对话区 / 本轮意图理解），把多轮自然语言对话沉淀为可追溯、可确认、可制度核验、可快照报告的需求台账。MVP 使用单一通用排班模板（17 个维度）与场景参数（新建系统 / 替换旧系统 / 局部优化），不实现真实排班、审批执行、生产系统写入、制度文件上传、报告会签或实时多人协同。

技术方案采用模块化单体：FastAPI API + Celery Agent/Report Worker + PostgreSQL 唯一事实源 + Redis 任务/通知/缓存 + React/TypeScript 三栏前端。LLM 只在 Worker 内做一次联合结构化解析（`AnalysisProposal`），所有状态流转、权限判定、确认、制度核验、冲突生效和报告事实由确定性领域服务裁决。

## Technical Context

**Language/Version**: Python 3.14.x（CPython 3.14.10 基线）；TypeScript + React（Node.js 当前 Active LTS，构建时在 `engines`/`.nvmrc`/锁文件中固定具体版本）

**Primary Dependencies**: FastAPI 0.163.x、Uvicorn、Pydantic 2.14.x、SQLAlchemy 2.1.x、Psycopg 3、Alembic、Celery 5.7.x、Redis 8.2.x Extended（或医院已有的 7.4.x Extended）、HTTPX、structlog/OpenTelemetry；React + TypeScript + Vite + Ant Design + TanStack Query + Zustand；pytest、Playwright、Locust

**Storage**: PostgreSQL 18.7（医院平台仅认证 17.x 时使用 17.12 兼容子集）为唯一业务事实源并启用 RLS；Redis 仅作 Celery Broker、Pub/Sub 唤醒、短时缓存与限流；报告 Markdown 与快照 JSONB 直接存 PostgreSQL

**Testing**: pytest（unit / integration / contract / security / performance / evals）、Playwright E2E、Locust/k6 压测、冻结脱敏评测集；自动化测试默认 Mock LLM Provider，Worker 与事务测试使用真实 PostgreSQL/Redis

**Target Platform**: Linux 容器（试点 Docker Compose，K8s 仅在院方具备时可选）；桌面浏览器视口 ≥1024px；中文界面；院方批准的内网或私有模型端点

**Project Type**: Web application（模块化单体后端 API + Agent/Report Worker + React 前端）

**Performance Goals**: 消息接收 API P95 ≤500ms（不含 LLM）；普通 Agent 处理 P95 ≤8s；报告生成 P95 ≤30s；消息持久化 ≤2s；初期 100 个并发活跃 Session；三栏核心流程 100%

**Constraints**: 不实现真实排班求解、审批执行、班表发布、HR/HIS/考勤双向写入或自动法规判定；单一通用模板 + 场景参数；无实时多人协同；制度依据仅文本引用、无文件上传；报告仅 Markdown 且无需多角色会签；保留期限可配置、默认不自动清理；所有 tenant-owned 业务表租户隔离并启用 RLS；LLM 无 SQL/Shell/任意 HTTP/生产写入工具

**Scale/Scope**: 1 个试点医院、1 个通用模板、17 个需求维度、42 条功能需求、7 个用户故事、三栏工作台、30+ 张核心表；容量以 100 个并发活跃 Session 为压测起点，最终以部署容量评审为准

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

宪章版本 **1.0.1**（2026-11-29 批准）。逐条核对：

| 原则 | 计划如何满足 | 门禁 |
|---|---|---|
| I. 证据优先，禁止臆造 | 每条需求版本绑定 `Evidence`；确认动作绑定 `requirement_id + version_no + actor + method`；`AI_SUGGESTION` 证据不得作为确认依据；低置信字段保持 `TO_CONFIRM/TO_CLARIFY`；确认与制度核验分离；验收门禁为证据覆盖 100%、严重错误确认 0 | PASS |
| II. 状态分离，禁止混用（NON-NEGOTIABLE） | `requirements` 同时持有 `requirement_type`、`status`、`authority_status` 三个独立列与 CHECK；Session/Message/Job/QuestionNode 各自独立状态机；报告按处理状态分类并同时展示类型与制度核验状态 | PASS |
| III. 后端是唯一事实源 | PostgreSQL 保存全部业务事实、版本、事件、任务、审计；Redis 不保存唯一状态；API/Worker 共享领域代码；Session 序号 + Lease + fencing token 保证单会话串行；Transactional Outbox；报告绑定不可变快照与 Hash | PASS |
| IV. LLM 受控，领域代码裁决 | `AnalysisProposal` 严格 Pydantic（`extra='forbid'`、枚举、长度、来源区间）；模型只输出候选，DomainCommand 由服务端生成；Prompt 版本化并记录 Hash；模型无工具、不得指定租户/URL/命令；报告事实不由 LLM 生成 | PASS |
| V. 隐私最小化与租户隔离（NON-NEGOTIABLE） | 入站顺序为认证/授权 → 校验 → DLP → 入库；不可可靠脱敏则拒绝且不落原文；所有 tenant-owned 表启用 RLS + 组合外键，系统级参考表由迁移/种子写入、应用账号只读且变更审计；`tenant_id` 只从认证上下文解析；日志/Prompt/Trace 禁止正文、令牌与密钥 | PASS |
| VI. 可追溯、可纠正、报告快照化 | 字段纠正、需求变更、确认、撤回、制度核验、报告生成均追加审计；需求版本只追加不更新；撤回/审计不物理删除；报告基于 `snapshot_revision` 的不可变快照并记录内容 Hash | PASS |
| VII. 模块化单体与依赖分层 | 采用模块化单体 + 独立 API/Worker 进程；Domain 不依赖 FastAPI/SQLAlchemy/Celery/LLM SDK；Application 依赖 Port；Infrastructure 实现 Port；不引入微服务、LangGraph/Temporal、向量数据库或全量 WebSocket；依赖版本锁定并说明必要性 | PASS |
| VIII. 测试先行与评测门禁（NON-NEGOTIABLE） | 状态机、冲突、权限、DLP、快照、幂等/顺序采用 Red-Green-Refactor；冻结评测集按场景分层并隔离调优/验收样本；CI 覆盖 Ruff、Pyright/mypy、pytest 全套、迁移一致性、前端严格检查；发布门禁沿用≥95% 意图、≥90% 字段 F1、100% 来源可定位、0 高危冲突漏检、0 严重错误确认、DLP 禁止采集漏检 0（SC-013） | PASS |

**Phase 0 前结论**：无宪章违规，无需 Complexity Tracking 豁免。

**Phase 1 后复核**：`research.md`、`data-model.md`、`contracts/`、`quickstart.md` 均按上述约束落盘；未发现新增违规或未解释的歧义。**PASS**。

**2026-12-01 收尾复核**：实现与质量门禁已完成（`tasks.md` T166 签核；`pytest` 194 passed；
冻结评测意图 1.000 / 关键字段 F1 1.000）。逐条复核结论见 `tasks.md` 的 T164 小节；
本次仅更新状态，未修改设计内容。T159 管理员紧急访问已于 2026-12-01 经批准实现，
宪章 VI 全部条目满足。**PASS**。

## Project Structure

### Documentation (this feature)

```text
specs/001-requirement-collection-mvp/
├── plan.md              # 本文件（/speckit-plan 输出）
├── research.md          # Phase 0：决策、理由与被拒替代方案
├── data-model.md        # Phase 1：实体、枚举、状态机、约束
├── quickstart.md        # Phase 1：端到端验证指南
├── contracts/           # Phase 1：REST、SSE、AnalysisProposal Schema
│   ├── rest-api.md
│   ├── sse-events.md
│   └── analysis-proposal.schema.json
├── checklists/
│   └── requirements.md  # /speckit-checklist 产物（已存在）
├── spec.md              # 功能规格（已澄清）
└── tasks.md             # Phase 2 输出（/speckit-tasks 创建，非本命令）
```

### Source Code (repository root)

```text
apps/
├── api/
│   ├── main.py
│   ├── dependencies.py
│   └── routers/
│       ├── auth.py
│       ├── sessions.py
│       ├── messages.py
│       ├── analyses.py
│       ├── requirements.py
│       ├── question_plans.py
│       ├── conflicts.py
│       ├── follow_ups.py
│       ├── admin.py
│       ├── reports.py
│       ├── events.py
│       └── health.py
└── worker/
    ├── celery_app.py
    └── tasks/
        ├── drain_session.py
        ├── generate_report.py
        └── publish_outbox.py

src/roster_agent/
├── domain/
│   ├── session/{entities.py,enums.py,policies.py}
│   ├── message/{entities.py,enums.py}
│   ├── requirement/{entities.py,enums.py,transitions.py}
│   ├── evidence/
│   ├── question_plan/
│   ├── conflict/
│   ├── authority/
│   └── report/
├── application/
│   ├── use_cases/
│   ├── services/
│   ├── ports/
│   └── dto/
├── infrastructure/
│   ├── db/{models,repositories,session_factory.py}
│   ├── queue/
│   ├── llm/{base.py,providers,prompt_manager.py}
│   ├── privacy/
│   ├── auth/
│   ├── audit/
│   └── observability/
└── config/

frontend/src/
├── app/
├── features/{sessions,conversation,requirements,analysis,conflicts,reports}/
└── shared/

templates/
├── question_templates/
├── dictionaries/
├── reports/
└── prompts/

migrations/                    # Alembic
tests/{unit,integration,contract,e2e,evals,security,performance}/
deploy/{docker,compose,k8s}/
docs/
└── runbooks/
pyproject.toml
uv.lock
alembic.ini
Dockerfile
README.md
```

**Structure Decision**: 采用技术方案 8.1 的 Web application 布局。后端为模块化单体，API 与 Worker 是共享同一套领域代码的两个运行进程；`src/roster_agent/domain` 不依赖任何框架，`infrastructure` 实现 `application/ports`。前端独立构建，只消费 REST 快照与 SSE 事件，不自行推断业务状态。未采用微服务拆分、LangGraph/Temporal、向量数据库或全量 WebSocket。REST 契约为实现来源；在技术方案 11.2 基础上新增 follow-ups、admin deletions 与 health 端点，实施时同步技术方案修订。

## Migration Decision (2026-12-01)

- **原计划**：T012–T016 指定 0001–0005 五个显式迁移文件（tenant/auth、session/message/analysis、requirement/evidence、template/conflict/job/report/audit、RLS）。
- **实际实现**：合并为三个迁移——`0001_initial_schema`（绑定 ORM metadata 的初始 schema）、`0002_rls_policies`（RLS/参考表权限）、`0003_emergency_access`（T159 新表 + RLS）。因此原 0001–0005 的文件名与实际迁移链不一致。
- **理由**：MVP 期间 schema 仍随实现快速演进；metadata 绑定保证新库与 ORM/CHECK/部分唯一索引/组合外键完全一致，`migration_check` 在 CI 拦截漂移，避免维护 34 张表的重复 DDL 快照。该取舍已由项目负责人在 2026-12-01 的 T173 决策中确认。
- **影响与风险**：历史迁移不是冻结快照；修改 ORM 模型会改变“全新数据库”由 0001/0003 创建出的结构。升级库与全新库仍由 `migration_check` 与 `test_migrations` 保证一致，但生产冻结前不能仅凭此方式作为不可变迁移基线。
- **生产硬化要求**：试点上线冻结 schema 前，生成一次显式 DDL 基线快照（替换 0001/0003 的 metadata 绑定），并在空库与升级库上复验；该事项保留为部署前检查项，不阻塞 MVP 功能验收。

## Complexity Tracking

> 无宪章违规，无需豁免。

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| 无 | - | - |

## Phase 0：研究与决策

已生成 [research.md](./research.md)，覆盖架构、状态机、LLM 契约、消息顺序与幂等、RBAC/RLS、报告快照、前端数据流、评测门禁，以及本次澄清的 5 个业务决策。所有 NEEDS CLARIFICATION 已关闭；阶段 0 仍需由医院确认的纯业务/部署参数以安全默认值记录在 research 的“Open Decisions”中，不阻塞架构与任务拆分。

## Phase 1：设计与契约

- [data-model.md](./data-model.md)：30+ 张核心表、枚举、状态转换、唯一性/索引、租户与版本约束。
- [contracts/rest-api.md](./contracts/rest-api.md)：`/api/v1` REST 端点、幂等/版本冲突、错误码、关键请求响应示例。
- [contracts/sse-events.md](./contracts/sse-events.md)：事件类型、`event_seq` 重放、`Last-Event-ID` 与权限撤销。
- [contracts/analysis-proposal.schema.json](./contracts/analysis-proposal.schema.json)：LLM 结构化输出 JSON Schema（严格 `additionalProperties=false`）。
- [quickstart.md](./quickstart.md)：实现后的本地启动、种子数据、端到端验证场景与测试命令。

## Next

实现与 T166 签核已完成；剩余事项见 [tasks.md](./tasks.md) 末尾“未验证 / 未覆盖”
（T159 管理员紧急访问、真实模型验收样本拆分、部署容量评审、迁移显式 DDL 拆分）。

## Assumptions / Out of Scope

- 真实模型验收样本（SC-004 / SC-005）：由院方在试点签署前冻结并提供，不属于本轮实现范围。
- 真实 provider 延迟与容量评审（SC-009 / SC-012）：容量结论由院方 IT 出具，开发侧只交付压测脚本与基线数据。
