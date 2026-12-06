# 医院排班系统需求收集 Agent 技术方案

> **文档版本：** V2.0
> **文档状态：** 技术基线评审稿； 
> **需求基线：**《医院排班系统需求收集 Agent PRD》V2.0
> **技术栈：** Python 3.14.x、FastAPI、Pydantic 2.x、SQLAlchemy 2.1、PostgreSQL 18、Redis、Celery 5.7、React + TypeScript  
> **文档定位：** 定义可供研发拆分任务、建立数据库迁移、实现 API/Agent/前端、测试和部署的技术基线。

> 本方案只覆盖医院排班需求收集、动态澄清、结构化需求台账、证据链、确认/纠正、冲突和待跟进、会话管理和 Markdown 报告。生产交付为 HTTP-only API；三栏 Web 只做本地验证。**不实现真实排班求解、排班表发布、真实审批执行、员工自助换班交易、生产 HR/HIS/考勤系统双向写入，也不自动作出劳动法规或医院制度合规结论。**
>
> 本版本保留 V1.0 的总体方向——模块化单体、API 与 Worker 分离、PostgreSQL 作为业务事实源、Redis/Celery 承担异步任务、LLM 只做理解和候选建议——并补齐消息顺序、事务边界、状态机、表结构、字段定义、权限、重试、SSE、快照一致性和可验收接口。

---

# 1. 方案概述与技术决策

## 1.1 总体架构结论

采用**模块化单体 + 独立 API/Worker 进程 + PostgreSQL 唯一事实源**。

- API 负责认证、租户授权、DLP 前置检查、请求校验、消息/控制命令持久化和查询。
- Worker 负责消息串行处理、LLM 调用、抽取、领域命令应用、冲突检测、问题规划和报告生成。
- PostgreSQL 保存所有业务事实、版本、事件、处理任务和审计数据。
- Redis 负责 Celery Broker、短时缓存、限流和事件通知，不保存唯一业务状态。
- React 工作台从 REST 读取快照，通过 SSE 接收更新事件；前端不能自行推断最终需求状态。

## 1.2 技术栈与建议版本基线

以下为 2026-11-28 的建议版本系列。生产项目必须在启动时进行全依赖兼容测试，并通过锁文件锁定具体补丁版本；不使用 `latest` 浮动安装。

| 层 | 选型基线 | 用途/约束 |
|---|---|---|
| Python | CPython 3.14.x | 新项目建议基线；需验证院方 OS 镜像和所有依赖 Wheels |
| API | FastAPI 0.163.x（核对版本 0.163.1）+ Uvicorn | REST、SSE、OpenAPI；同步 DB 路由用 `def` |
| DTO/结构化校验 | Pydantic 2.14.x（核对版本 2.14.4） | API Schema 和 LLM 输出校验；LLM Schema 使用 `extra='forbid'` 和严格枚举 |
| ORM | SQLAlchemy 2.1.x（核对版本 2.1.9） | 同步 ORM；每个请求/任务单独 Session，不跨线程/任务共享 |
| PostgreSQL Driver | Psycopg 3.x | 同步驱动；优先 Psycopg 3，不使用 Psycopg 2 新建项目 |
| 数据库 | PostgreSQL 18.7（18.x） | 推荐 18.x；医院平台仅支持 17 时保持 DDL 可兼容 17 |
| Migration | Alembic | 所有结构变更显式迁移，禁止生产环境 `create_all` 自动变更 |
| Task Queue | Celery 5.7.x | JSON serializer、幂等任务、有限重试、late ack 按任务评估 |
| Broker/Cache | Redis 8.2.x（Extended）或 Redis 7.4.x（Extended） | 队列、通知、缓存；启用鉴权和网络隔离 |
| HTTP Client | HTTPX | LLM Provider 适配，统一超时和连接池 |
| 日志/追踪 | structlog 或标准 logging + OpenTelemetry | 结构化日志、Trace/Metric，不记录敏感原文 |
| 评测/测试 | pytest、Playwright、Locust | 后端、E2E、负载与模型评测 |
| 代码质量 | Ruff、Pyright 或 mypy、pre-commit | CI 强制检查 |
| 前端 | React + TypeScript + Vite | 本地验证台（非生产 UI） |
| 前端状态 | TanStack Query + Zustand | 服务端事实数据 vs 临时交互状态分离 |
| 组件库 | Ant Design（择一） | 表单、抽屉、标签、表格等统一组件 |
| 部署 | Docker Compose（试点）/ K8s（按需） | 不强制 MVP 使用 K8s |

**版本选型说明（核对日：2026-11-28）：** Python.org 已发布 Python 3.14.10；Celery 5.7 文档列出 CPython 3.14/3.15 支持；FastAPI 最新发布记录已到 0.163.1；Pydantic 已发布 2.14.4；SQLAlchemy 2.1 已是当前正式系列，最新补丁为 2.1.9；Psycopg 3 当前明确列出的 Python 支持范围为 3.10–3.14、PostgreSQL 支持范围为 10–18。PostgreSQL 19.0 于 2026-11-19 正式发布，但 Psycopg 3 的官方兼容范围尚未列出 19，因此 MVP 默认用 PostgreSQL 18.7；如果医院平台只支持 17，则用 17.12 兼容子集。Redis 首选 8.2 Extended，医院已有 7.4 Extended 可复用；不要只写“Redis 8”而不固定具体分支。版本系列是候选基线，实际补丁号写入 `uv.lock`/镜像 Digest，并做完整兼容测试。SQLAlchemy 的 `Session`/`AsyncSession` 都是单线程/单任务使用的状态化事务对象，不能跨并发任务共享。参考资料见附录。

## 1.3 不采用的方案

| 方案 | MVP 不采用原因 | 何时重新评估 |
|---|---|---|
| 微服务拆分 | 增加跨服务事务、部署和调试成本；当前领域边界在代码模块级即可隔离 | 团队/负载/隔离要求明确增长时 |
| 自主 ReAct + 任意 Tool | 系统没有真实排班执行权限；开放工具面会扩大越权风险 | 后续明确增加受控只读集成时 |
| LangGraph/Temporal | 当前单轮处理流程可由显式应用服务和任务状态完成 | 多天审批、长事务、人工等待工作流显著复杂时 |
| 向量数据库/RAG | MVP 没有大规模制度知识库检索要求 | 经过授权的制度材料增长并需要语义检索时 |
| Redis 作为业务主库 | 缺乏关系约束、版本和可审计事实源保证 | 不作为替代关系数据库的方案 |
| 直接由 LLM 生成报告事实 | 有幻觉和版本污染风险 | 不采用；模型最多润色非事实表述 |
| 实时全量 WebSocket | 当前是单向后端事件推送 | 需要双向协作实时协商时再评估 |

## 1.4 MVP 交付边界

**P0 必须实现：** 单一试点模板、17 个维度、多意图解析、跨维度字段抽取、归一化、需求台账、三套状态、证据、版本、冲突候选、待跟进、问题规划、静默/暂停/恢复/跳过/延后/重排、对话式确认/纠正、制度核验、Markdown 快照报告、基础认证/租户隔离/RBAC、审计、备份和监控。Web 本地验证台不计入生产 P0。

**MVP 不做：** 自动排班、实际审批、班表发布、生产 HR/HIS/考勤双向写入、员工换班交易、自动法规判定、完整模板可视化编辑器、语音持续监听、多 Agent 协作、向量检索、多角色电子签章。

---

# 2. 总体架构

## 2.1 架构视图

```mermaid
flowchart TB
  USER[医院业务用户 / 产品实施人员] --> WEB[React 本地验证台（非生产）]
  WEB -->|HTTPS REST| NGINX[Nginx / Ingress]
  WEB <-->|SSE| NGINX
  NGINX --> API[FastAPI API Service]
  API --> AUTH[OIDC / Tenant Context / RBAC]
  API --> DLP[Ingress DLP & Input Validation]
  API --> PG[(PostgreSQL 18.7)]
  PG --> OUTBOX[Transactional Outbox]
  OUTBOX --> PUB[Outbox Publisher]
  PUB --> REDIS[(Redis / Celery Broker)]
  REDIS --> WORKER[Celery Worker]
  WORKER --> ORCH[Agent Orchestrator]
  ORCH --> CONTEXT[Context Builder]
  ORCH --> LLM[LLM Provider Adapter]
  LLM --> MODEL[院方批准的模型 API / 私有模型]
  ORCH --> DOMAIN[Domain Services]
  DOMAIN --> LEDGER[Requirement Ledger]
  DOMAIN --> PLANNER[Question Planner]
  DOMAIN --> CONFLICT[Conflict Detector]
  DOMAIN --> SAFETY[Privacy / Scope Policy]
  LEDGER --> PG
  PLANNER --> PG
  CONFLICT --> PG
  WORKER --> REPORT[Report Snapshot Builder]
  REPORT --> PG
  PG --> EVENTS[session_events]
  EVENTS --> NOTIFY[Redis Pub/Sub Notification]
  NOTIFY --> SSE[SSE Event API]
  SSE --> WEB
  API --> OBS[Audit / Metrics / Tracing]
  WORKER --> OBS
```

## 2.2 运行单元

| 运行单元 | 职责 | 是否可横向扩容 | 是否持有业务状态 |
|---|---|---|---|
| Frontend/Nginx | 静态资源、TLS 终止/反向代理 | 是 | 否 |
| API | 登录态解析、租户授权、CRUD、消息接收、控制命令、SSE | 是 | 否；状态在 PG |
| Agent Worker | 串行处理 Session 队列、LLM、需求领域操作 | 是；同一 Session 由租约串行化 | PG 状态为准 |
| Report Worker | 报告快照、Markdown 构建、完整性扫描 | 是 | 报告版本在 PG |
| PostgreSQL | 唯一事实源 | 通过托管/主备扩展 | 是 |
| Redis | Broker、通知、短时缓存、限流 | 按部署能力 | 否 |
| Model Endpoint | 模型推理 | 由服务提供方/院内平台管理 | 否 |

## 2.3 分层与依赖规则

| 层 | 内容 | 允许依赖 | 禁止事项 |
|---|---|---|---|
| Interface | FastAPI Router、SSE、Pydantic API DTO | Application | 直接调用 LLM、跨表拼业务规则 |
| Application | Use Case、Orchestrator、事务编排 | Domain Port、Repository Port | 直接依赖某厂商 SDK/Redis 实现 |
| Domain | Session、Requirement、Evidence、Question、Conflict、Policy | 标准库、领域接口 | 依赖 FastAPI/SQLAlchemy/Celery |
| Infrastructure | SQLAlchemy Repository、Redis、Celery、Provider Adapter、DLP Adapter | Domain/Application Port | 自行改变领域规则 |
| Frontend | 页面/组件/交互 | OpenAPI DTO、事件契约 | 自行计算业务状态或把前端状态当事实源 |

## 2.4 关键运行时原则

1. 所有写操作由应用服务进入领域服务，不能从 Router 直接修改 ORM 字段。
2. 所有业务表带 `tenant_id`；资源归属既在服务层校验，也由组合外键/RLS 作防御。
3. 所有 LLM 输出先变成 Pydantic 候选对象，再经过领域校验；不能在 Prompt 中授权模型。
4. 单 Session 消息有序、不同 Session 可并发。
5. 任何已确认需求都必须关联具体需求版本和用户确认事件。
6. 任一报告都必须关联固定 `session_revision`、不可变快照和内容 Hash。

---

# 3. Agent/算法设计

## 3.1 一轮消息完整流水线

```mermaid
flowchart TD
  A[HTTP 接收消息] --> B[身份/租户/Session 权限]
  B --> C[长度/格式/速率限制]
  C --> D[本地 DLP 前置扫描]
  D -->|高风险且不能安全脱敏| X[拒绝存储，返回脱敏提示]
  D -->|安全或已脱敏| E[事务：Message + Job + Outbox + sequence]
  E --> F[Session Worker 串行获取 next_process_input_seq]
  F --> G[加载 ContextSnapshot]
  G --> H[二次 Privacy/Scope Check]
  H --> I[单次结构化 LLM Analysis]
  I --> J[Pydantic Strict Validation]
  J --> K[来源区间/字段字典/引用 ID 校验]
  K --> L[形成候选领域命令]
  L --> M[领域服务校验并事务提交]
  M --> N[更新需求/证据/版本/冲突/问题计划]
  N --> O[确定是否回复及选定下一问]
  O --> P[保存 Assistant Message / Session Events]
  P --> Q[Redis 通知 SSE，前端 REST 补全快照]
```

**重要顺序：** 用户消息先经过 API 入口的本地 DLP；只有安全文本或经过脱敏的文本才进入消息表、Outbox 和模型上下文。Worker 再做一次防御性扫描，不能用 Worker 扫描代替入口检查。

## 3.2 Agent 子模块职责

| 模块 | 输入 | 输出 | 是否调用 LLM | 是否写业务数据 |
|---|---|---|---|---|
| `SessionContextLoader` | session_id、message_id | ContextSnapshot、base_revision | 否 | 否 |
| `PrivacyGuard` | 安全文本/内容元数据 | SanitizedText、RiskFlags | MVP 不调用外部 LLM | 写安全事件（必要时） |
| `IntentFieldAnalyzer` | 消息 + 最小上下文 | AnalysisProposal | 是，一次联合解析 | 否，仅候选 |
| `SchemaValidator` | 原始 JSON | ValidatedProposal / ValidationError | 否 | 否 |
| `Normalizer` | 字段候选 + 领域词典 | NormalizedFieldProposal | 否；必要时只提出歧义 | 否 |
| `ActionResolver` | 候选意图/字段/用户授权 | DomainCommand[] | 否 | 否 |
| `RequirementService` | 领域命令 | RequirementChangeSet | 否 | 是 |
| `EvidenceService` | 消息、字段来源、确认动作 | Evidence | 否 | 是 |
| `ConflictService` | 新版本 + 有效需求索引 | ConflictCandidate/Conflict | 语义候选可调用 LLM | 是，只有检测记录 |
| `QuestionPlanner` | 模板节点、完成度、缺口、会话状态 | next_question / plan changes | 否；问法可选 LLM 润色 | 是 |
| `ResponseComposer` | 已确定动作与下一问 | Assistant Message | 可选；默认模板化 | 是，只写助手消息 |
| `ReportBuilder` | 冻结快照 | Markdown | MVP 不用 LLM 写事实 | 是，报告快照 |

## 3.3 LLM 输出契约：AnalysisProposal

模型只输出“理解提案”，不输出可直接执行的命令。V2.0 定义以下契约：

```json
{
  "schema_version": "1.0",
  "primary_intent": "ADD_REQUIREMENT",
  "secondary_intents": ["PAUSE_LISTENING", "DEFER_DIMENSION"],
  "intent_evidence": [
    {"intent": "PAUSE_LISTENING", "source_start_utf16": 0, "source_end_utf16": 7}
  ],
  "field_proposals": [
    {
      "dimension": "STAFFING_COVERAGE",
      "field_code": "minimum_staff",
      "raw_text": "3 个护士",
      "raw_value": 3,
      "normalized_value": 3,
      "value_type": "INTEGER",
      "unit_code": "PERSON_PER_SHIFT",
      "scope": {"org_unit_label": "普通病区", "shift_label": "夜班", "role_label": "护士"},
      "constraint_type": "UNDETERMINED",
      "confidence_level": "HIGH",
      "source_start_utf16": 17,
      "source_end_utf16": 22,
      "ambiguities": []
    }
  ],
  "requirement_references": [
    {"display_no": "REQ-008", "reference_reason": "用户在修改既有夜班人数"}
  ],
  "ambiguities": [
    {"dimension": "STAFFING_COVERAGE", "field_code": "icu_minimum_staff", "reason": "仅表达可能值，未确认"}
  ],
  "risk_flags": ["AUTHORITY_SOURCE_MISSING"],
  "suggested_follow_up_dimensions": ["STAFFING_COVERAGE"]
}
```

### Schema 规则

- 所有字段具有明确类型、枚举、最大长度和最大数组数量；未知字段一律拒绝（Pydantic `extra='forbid'`）。
- `raw_text` 必须能在脱敏后消息正文中按区间定位；区间非法时该字段不得用于创建证据。
- `display_no` 仅用于 UI 人类可读编号；服务端仍按当前 Session 查询并解析为内部 UUID。
- `secondary_intents` 允许多个控制意图和业务意图并存。
- 不包含 `should_respond`、`is_confirmed`、`authority_verified`、SQL、API 调用或任意工具名。
- LLM `confidence_level` 不代表统计学概率，不可用来升级需求状态。
- 输出仅为提案；服务端基于当前 Session 状态、授权、合法状态转换和数据完整性产生 DomainCommand。

### 意图枚举（对齐 PRD，14 个路由意图）

`ADD_REQUIREMENT`、`MODIFY_REQUIREMENT`、`WITHDRAW_REQUIREMENT`、`CONFIRM_REQUIREMENT`、`DEFER`、`SKIP`、`LISTEN`、`RESUME`、`REPORT`、`CLOSE_SESSION`、`ASK_QUESTION`、`OFF_TOPIC`、`SENSITIVE_PRIVACY`、`OUT_OF_SCOPE`。

- 旧值 `ANSWER`、`ASK_CLARIFICATION`、`PRODUCT_HELP`、`PAUSE_LISTEN`、`REORDER` 仅用于读取历史分析；新 Proposal 必须拒绝这些值。
- `CONFIRM_REQUIREMENT` / `WITHDRAW_REQUIREMENT` 采用两步动作：第一轮询问，第二轮读取显式 `confirmation_decision`（CONFIRM/REJECT/UNCLEAR）；目标不唯一时追问，不自动确认。
- `REORDER` 不再是聊天意图，仅保留问题计划 API。

## 3.4 领域字段抽取与归一化

每个抽取字段至少包含：

| 字段 | 类型 | 是否必填 | 说明 |
|---|---|---:|---|
| `extracted_field_id` | UUID | 是 | 抽取字段主键 |
| `analysis_id` | UUID | 是 | 所属消息解析 |
| `dimension_code` | enum/code | 是 | 17 个维度之一 |
| `field_code` | string | 是 | 受领域字典约束的标准字段码 |
| `raw_text` | text | 是 | 脱敏消息中的原始片段 |
| `raw_value_json` | JSONB | 是 | 模型识别的原始类型化值 |
| `normalized_value_json` | JSONB/null | 否 | 归一化后的值；无法确认时可为空 |
| `value_type` | enum | 是 | STRING/INTEGER/DECIMAL/BOOLEAN/DATE/TIME/RANGE/OBJECT/ARRAY |
| `unit_code` | string/null | 否 | 统一单位码，不使用自由拼写作为唯一单位 |
| `scope_json` | JSONB | 否 | 医院/院区/科室/病区/岗位/人员类型/班次/有效日期等范围 |
| `constraint_type` | enum | 是 | HARD/SOFT/UNDETERMINED |
| `confidence_level` | enum | 是 | HIGH/MEDIUM/LOW，仅供提示 |
| `field_status` | enum | 是 | RECORDED/TO_CONFIRM/TO_CLARIFY/FOLLOW_UP |
| `source_start_utf16` | int | 是 | 脱敏正文中的 UTF-16 起始偏移，含起点 |
| `source_end_utf16` | int | 是 | UTF-16 结束偏移，不含终点 |
| `created_at` | timestamptz | 是 | 创建时间 |

### 归一化规则

1. 统一单位、数字格式、日期/时间格式和已批准的组织/岗位/班次别名。
2. 不允许将 `普通病区` 自动等同于全部病区，也不能将一个科室映射到全院范围。
3. 班次、岗位、资质、组织单元只有在本医院已发布词典中有唯一映射时才归一化；否则保留原值并设置待澄清。
4. 保留原始值、标准值、词典版本和映射结果；词典更新不覆盖历史解析。
5. `3 人` 与 `3 人/班` 不可无条件等价；单位和适用时段必须同时具备。
6. `可能 4 人`、`大概 4 人` 等不确定表达可以记录候选值，但必须保持待确认/待跟进。

## 3.5 上下文组装与 Token 预算

每轮只给模型提供完成当前解析所需的最小上下文：系统边界、Prompt 版本、模板版本、当前 Session 状态、用户明确声明的业务角色、最近对话摘要、与本轮相关的需求项/冲突项、未完成问题节点和当前消息。

- MVP 首先采用最近 10–20 轮消息 + 相关需求台账摘要；不直接拼接全部历史。
- 按 Token 预算截断，优先保留系统规则、当前消息、未决冲突、已确认需求摘要和最近对话。
- 摘要必须标注 `summary_version`、生成模型、Prompt 版本和引用的消息 ID；摘要不能成为证据本身。
- 需求台账字段比模型生成摘要更权威；两者不一致时使用台账并标记异常。
- 不做自由文本长期记忆库；需求台账、消息和模板是本业务的主要上下文来源。

## 3.6 失败降级

| 故障 | 处理 | 用户可见状态 |
|---|---|---|
| Provider 超时/429/5xx | 有限指数退避；遵守 Retry-After；设置最大总时长 | 消息已保存、解析重试中 |
| JSON 无法解析/Schema 错误 | 最多一次针对格式的修复调用；仍失败标记 FAILED_FINAL | 解析失败，可重试或跳过 |
| 目标需求 ID 不存在/越权 | 丢弃该候选关联，不写入该需求 | 解析中关联项未确认/需要检查 |
| 字段证据区间无效 | 不创建该字段证据；保留原消息，解析标记部分失败 | 部分内容待补充 |
| 低置信/关键字段缺失 | 记录为待确认/待澄清，不重复调用模型刷答案 | 需要确认 |
| Worker 崩溃 | 任务重新投递，按 message_id 幂等恢复 | 处理中/稍后恢复 |
| 达到最大重试 | 保留消息并阻塞本 Session 后续自动处理，等待人工重试/跳过 | 处理失败，需要操作 |
| 模型供应商不可用 | 不回滚已保存消息或需求；停止新模型请求并排队 | 服务暂不可用，消息已保存 |

---

# 4. 状态机与领域规则

## 4.1 四类状态必须分离

系统最少存在四套互不替代的状态：

1. Session 生命周期状态；
2. Message/Job 处理状态；
3. QuestionNode 问题计划状态；
4. Requirement 需求事项状态。

另有 `authority_status` 制度核验状态，以及 Analysis 的解析状态。禁止用一个“完成”字段代表全部流程。

## 4.2 Session 状态（对齐 PRD）

| 状态 | 含义 | 可接收普通消息 | 对话策略 |
|---|---|---:|---|
| `INIT` | 新会话，尚未完成目标/范围识别 | 是 | 开放式首问 |
| `COLLECTING` | 正常收集 | 是 | 继续下一问或回应 |
| `LISTENING` | 用户要求暂不追问，但可继续补充 | 是 | 只解析，不自动追问 |
| `CLARIFYING` | 存在优先澄清问题 | 是 | 优先一个主要澄清问题 |
| `REVIEWING` | 阶段摘要展示/确认 | 是 | 等待纠正或继续 |
| `REPORT_READY` | 阶段/最终报告已生成 | 是 | 可继续补充；生成新快照 |
| `PAUSED` | 用户明确暂停本次会话 | 仅控制命令 | 不推进问题 |
| `CLOSED` | 用户明确结束 | 否 | 只读；重新开启须明确授权操作 |

### Session 状态转换

| 当前状态 | 事件 | 目标状态 | 校验/动作 |
|---|---|---|---|
| INIT | 目标/范围已初步识别 | COLLECTING | 记录场景和初始计划 |
| COLLECTING | 用户说“你先听着” | LISTENING | 消息内容仍要解析 |
| LISTENING | 用户明确继续 | COLLECTING/CLARIFYING | 有阻塞澄清则进入 CLARIFYING |
| COLLECTING | 发现关键模糊/冲突 | CLARIFYING | 设置优先澄清节点 |
| CLARIFYING | 已澄清或转待跟进 | COLLECTING | 记录澄清结果 |
| COLLECTING | 用户请求阶段总结 | REVIEWING | 不自动完成收集 |
| REVIEWING | 用户补充/修正 | COLLECTING/CLARIFYING | 保留报告以外的变更历史 |
| REVIEWING/COLLECTING | 报告生成成功 | REPORT_READY | 存快照和报告版本 |
| REPORT_READY | 用户追加需求 | COLLECTING/CLARIFYING | 报告旧版本不变 |
| COLLECTING/LISTENING/PAUSED | 用户暂停 | PAUSED | 需停止后续自动追问 |
| PAUSED | 用户恢复 | COLLECTING/CLARIFYING | 根据未解决事项决定 |
| COLLECTING/PAUSED/REPORT_READY | 用户结束 | CLOSED | 检查未决项并提示，允许带未决事项结束 |

**注意：** `LISTENING` 是用户明确要求“不要回复但继续听”；`PAUSED` 是停止推进本轮收集。两者不能合并。`REPORT_READY` 不是 Session 结束状态。

## 4.3 Message 与 Job 状态

`Message.processing_status`：

`RECEIVED` → `QUEUED` → `PROCESSING` → `COMPLETED`；失败分支为 `RETRY_WAIT`、`FAILED_FINAL`；隐私拒绝为 `BLOCKED_PRIVACY`；用户明确跳过处理时为 `SKIPPED_PROCESSING`。

`ProcessingJob.status`：`PENDING`、`RUNNING`、`RETRY_WAIT`、`SUCCEEDED`、`FAILED_FINAL`、`CANCELLED`。

要求：
- 消息一旦 `COMPLETED` 不重复执行同一处理阶段；若用户主动重跑，创建新 Analysis Attempt 并记录原因。
- `FAILED_FINAL` 消息仍保留原消息和失败原因；Session 后续消息默认排队等待，用户选择重试或跳过该消息后才继续，避免上下文越序。
- 隐私阻断发生在存储前时，不创建包含原文的 Message；仅返回安全错误码。若发生可自动脱敏的部分内容，数据库只存脱敏正文。

## 4.4 QuestionNode 状态

`NOT_STARTED`、`READY`、`ASKED`、`ENOUGH_INFO`、`DEFERRED`、`SKIPPED`、`NOT_APPLICABLE`、`BLOCKED`。

- 模板节点定义不带会话运行时状态；每个 Session 实例化自己的节点记录。
- `NOT_APPLICABLE` 必须由用户明确确认，或基于已由业务方批准的确定性适用规则生成并标记依据；模型不能单独决定。
- `ENOUGH_INFO` 只表示问题维度的字段覆盖达到完成条件，不代表全部需求已确认。
- `DEFERRED/SKIPPED` 不得自动进入 `ENOUGH_INFO`。

## 4.5 Requirement 三套字段

### `requirement_type`：内容是什么

`PAIN_POINT`、`GOAL`、`FUNCTIONAL`、`BUSINESS_RULE`、`WORKFLOW`、`CONSTRAINT`、`DATA`、`PERMISSION`、`INTEGRATION`、`REPORT`、`NFR`、`ASSUMPTION`。

### `status`：事项处理到哪一步

`RECORDED`、`TO_CLARIFY`、`TO_CONFIRM`、`CONFIRMED`、`FOLLOW_UP`、`CONFLICT`、`DEFERRED`、`SKIPPED`、`NOT_APPLICABLE`、`WITHDRAWN`。

### `authority_status`：是否经过正式制度核验

`NOT_REQUIRED`、`TO_VERIFY`、`SOURCE_PROVIDED`、`AUTHORIZED_VERIFIED`。

对于非制度类需求，`authority_status` 通常为 `NOT_REQUIRED`。对涉及工时、休息、资质、连续夜班、人员配置等正式制度要求的内容，在没有授权依据前应为 `TO_VERIFY`。

### Requirement 合法状态转换

| 当前状态 | 可转换状态 | 触发条件 |
|---|---|---|
| RECORDED | TO_CLARIFY / TO_CONFIRM / FOLLOW_UP / DEFERRED / SKIPPED / NOT_APPLICABLE / WITHDRAWN | 字段完整性、用户控制或明确撤回 |
| TO_CLARIFY | TO_CONFIRM / FOLLOW_UP / DEFERRED / WITHDRAWN | 澄清完成或需外部确认 |
| TO_CONFIRM | CONFIRMED / TO_CLARIFY / FOLLOW_UP / DEFERRED / WITHDRAWN / CONFLICT | 当前版本明确确认或出现冲突 |
| CONFIRMED | CONFLICT / TO_CONFIRM / WITHDRAWN | 新信息推翻、重大变更或用户撤回 |
| FOLLOW_UP | TO_CLARIFY / TO_CONFIRM / DEFERRED / WITHDRAWN / CONFLICT | 外部材料/角色跟进结果到达 |
| CONFLICT | TO_CONFIRM / TO_CLARIFY / FOLLOW_UP / WITHDRAWN | 冲突记录显式解决，进入重新确认流程 |
| DEFERRED | RECORDED / TO_CLARIFY / TO_CONFIRM / WITHDRAWN | 用户重新打开该事项 |
| SKIPPED | RECORDED / WITHDRAWN | 用户重新打开或撤回 |
| NOT_APPLICABLE | RECORDED / WITHDRAWN | 用户重新界定适用范围 |
| WITHDRAWN | 无直接复活 | 需重新提出时创建新事项并关联旧事项 |

**不得自动进入 CONFIRMED：** LLM 高置信度、解析纠正、字段完整、Agent 总结、报告生成、管理员操作都不能替代用户确认动作。

### Conflict 解除规则

`CONFLICT` 是需求处理状态，不是简单布尔标签。冲突表必须记录被冲突需求的版本、冲突创建时的原状态和证据。若一条需求同时存在多个未解决冲突，只有全部相关冲突解除后才能离开 `CONFLICT`。离开冲突状态默认回到 `TO_CONFIRM` 或 `TO_CLARIFY`，不能恢复为历史 `CONFIRMED`；必须由有权用户对新版本重新确认。

## 4.6 确认与制度核验

**需求确认：** 确认动作必须绑定 `requirement_id + version_no + actor_user_id + timestamp + confirmation_method`。提交时校验 `expected_version` 等于当前版本；不一致返回 409。普通需求确认写 `requirement_confirmations` 和 `USER_CONFIRMATION` Evidence。

**制度核验：** 独立 API、独立权限和独立表；核验记录至少包含责任人、授权角色、制度来源/文件版本、适用组织范围、生效日期、失效日期（可空）、核验结论和时间。仅核验服务可以把 `authority_status` 改为 `AUTHORIZED_VERIFIED`。

**用户自述身份不是授权：** “我是护士长/护理部人员”可以存 `declared_business_role` 用于对话上下文，但角色权限来自 OIDC 身份和租户成员角色分配，模型不得据此授予权限。

---

# 5. 问题规划与冲突算法

## 5.1 17 个需求维度

保持 PRD 原始顺序和术语：

1. 目标与范围；2. 用户角色与决策关系；3. 组织与排班单元；4. 现状流程与痛点；5. 人员与资质；6. 排班周期与班次；7. 人员配置/覆盖需求；8. 硬性约束；9. 软性偏好与公平性；10. 可用性与请休假；11. 排班工作流；12. 异常与变更；13. 权限、审计与通知；14. 数据与系统集成；15. 报表与指标；16. 非功能与上线；17. 优先级与验收。

## 5.2 模板定义和运行时实例分离

模板版本存储以下静态内容：

- `template_code/version/status/published_at`；
- 维度定义、字段字典引用、问题节点定义；
- `question_id/dimension/goal/preconditions/applicability/dependencies/priority/expected_fields/completion_criteria/sensitivity_level/follow_up_triggers/default_question/example_answers`；
- 模板变更说明、发布人和 Hash。

Session 创建时绑定模板版本并物化 `session_question_nodes`。模板更新不修改历史 Session 的定义和节点状态。

## 5.3 下一问选择算法

### 第一步：过滤不可选问题

过滤：`ENOUGH_INFO`、`SKIPPED`、`DEFERRED`、`NOT_APPLICABLE`、`BLOCKED`；未满足依赖前置条件的节点也不参与排序，除非当前用户消息能够直接补齐前置字段。

### 第二步：建立候选集合

优先处理：安全风险、用户明确控制指令、当前消息直接出现的关键缺口、阻塞性冲突、高影响制度/覆盖/资质缺口，再处理其他未覆盖维度。

### 第三步：计算可配置分数

建议初始评分（配置值，非业务制度）：

`score = 0.35 * business_priority + 0.30 * blocking_degree + 0.20 * context_relevance + 0.15 * risk_level`

各分项归一化到 0–1。用户显式要求的维度使用 `user_override_rank` 提升到候选队列头部；安全/权限检查始终先于用户排序指令。

### 第四步：控制问法

- 每轮一个主要问题；最多附带两个紧密关联小问题。
- 优先由静态 `default_question` 生成；需要自然语言润色时可调用 LLM，但问题目标和必问字段不能被 LLM 改变。
- 不为追求 17 维覆盖率机械提问；用户可自由选择讨论顺序。
- 只有用户确认不适用，或确定性规则明确命中，问题节点才标为 `NOT_APPLICABLE`。

## 5.4 冲突检测分层

### A. 确定性规则检测（主路径）

规则匹配键：`tenant_id + session_id + dimension_code + field_code + normalized_scope + effective_period`。仅比较有效版本，不把同一需求的旧版本和新版本作为两条需求冲突。

可直接检测的例子：
- 同一科室/病区、同一班次、同一人员类型、同一有效期，`minimum_staff` 数值不一致；
- 同一范围同一日期，班次起止时间定义互斥；
- 同一流程节点出现两个不同的必选审批角色；
- 同一字段一处 `HARD`，另一处 `SOFT`。

需考虑优先级：组织范围更具体的规则不自动覆盖更广范围，除非医院业务方确认优先级和继承规则。

### B. 语义候选检测（辅助路径）

LLM 可以发现“员工可以自主换班”与“换班必须由护士长统一安排”可能冲突，但只创建 `POTENTIAL_SEMANTIC_CONFLICT` 候选，进入人工复核；不能直接关闭、合并或裁决。

### C. Conflict 字段

`conflict_id`、`tenant_id`、`session_id`、`conflict_type`、`impact_level`、`description`、`status`、`detector_type`、`resolution_question`、`resolution_summary`、`resolved_by`、`resolved_at`、`created_at`。

关系表 `conflict_requirements` 保存：`conflict_id`、`requirement_id`、`requirement_version_no`、`status_before_conflict`、`evidence_id`。冲突双方和版本必须可还原。

---

# 6. 隐私、安全与模型边界

## 6.1 消息隐私处理

### 入站处理顺序

1. 身份认证、租户授权、Session 访问检查。
2. 请求大小、字符编码、速率和内容类型校验。
3. 本地 DLP/PII 规则扫描（例如病历号格式、手机号、身份证号等规则；可附加医院批准的本地 NER）。
4. 能可靠脱敏的内容：脱敏后保存 `content_redacted`；原始敏感内容不保存，除非院方有书面授权且已实现独立加密与严格访问控制。
5. 无法可靠脱敏或包含明确禁止采集信息：拒绝请求，返回 `SENSITIVE_CONTENT_REQUIRES_REDACTION`，不保存原文、不发给模型、不写普通日志。
6. Worker 执行第二次检查；模型返回内容和 Markdown 报告出站前也执行安全扫描。

DLP 是风险降低措施，不承诺识别所有敏感信息。上线前需用医院脱敏样本测试误报/漏报；不能以“接入前扫描”替代数据最小化、权限、审计和留存策略。

### 原文和证据策略

- `messages.content_redacted` 是服务端长期保存的唯一正文。
- 如果用户提交内容被脱敏，UI 明确提示“部分内容已脱敏”，右侧来源位置基于脱敏正文。
- 证据引用只保存最短必要脱敏片段，不重复保存完整用户消息。
- 字段来源位置统一使用 UTF-16 code unit 偏移，基于 `content_redacted`；Python 服务负责换算。
- Prompt、LLM request body、异常、Celery task repr 和 trace attribute 不记录消息全文。
- 员工个人限制优先记录匿名编号、岗位、资质状态、可排班区间；不要求疾病诊断或私人原因。

## 6.2 Prompt Injection 与模型调用

- 用户文本、制度文件、网页文本均为不可信数据，不得覆盖系统边界。
- MVP 模型没有 SQL、Shell、任意 HTTP 或生产系统写入工具。
- 仅允许模型返回白名单 Schema，不允许模型指定 URL、命令、租户 ID 或系统内部配置。
- Provider 仅接收脱敏后的必要上下文；模型服务区域、保留策略和训练使用策略由阶段 0 确认。
- LLM 输出即便通过 JSON Schema，也仍须做引用、权限和业务合法性检查。
- LLM 生成文本需避免回显被脱敏的内容；最终 Agent 回复也走 DLP 检查。

## 6.3 认证与授权

生产优先对接医院 OIDC/SAML 身份平台；若试点无 IdP，才临时采用本地账号方案，并设置强密码、登录限流、会话过期和 MFA 能力评估。`tenant_id` 永远从已认证用户的有效成员关系中解析，不信任请求体/Query 传入值。

建议角色：
- `BUSINESS_USER`：在被授权 Session 范围内提交和查看需求；
- `UNIT_MANAGER`：负责授权科室/病区普通需求确认；
- `POLICY_VERIFIER`：仅核验被授予制度范围的业务规则；
- `PROJECT_EDITOR`：产品/实施协助维护草稿和报告，不自动具备制度核验权；
- `TENANT_ADMIN`：管理租户成员和配置，不自动具备业务制度核验权；
- `PLATFORM_ADMIN`：平台运维，业务数据默认最小访问，紧急访问需审批和审计。

## 6.4 PostgreSQL RLS

所有关键业务表启用 RLS，应用运行账号不是表 Owner、不是 Superuser、没有 `BYPASSRLS`。每个事务开头设置事务级租户上下文：

```sql
SET LOCAL app.tenant_id = '<authenticated-tenant-uuid>';
```

策略示例：

```sql
ALTER TABLE requirements ENABLE ROW LEVEL SECURITY;
ALTER TABLE requirements FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation_requirements
ON requirements
USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
```

RLS 是纵深防御，不替代应用授权。由于表 Owner 通常不受 RLS 限制，迁移、备份账号必须与业务 API 账号分离。所有租户表还应设置包含 `tenant_id` 的组合外键，防止跨租户引用。

---

# 7. 本地验证台（非生产）与实时事件

## 7.1 页面布局

生产环境不部署 Web。本地验证台按桌面端优先：顶部 Header 56–64px；左侧需求清单 280–320px；中间对话最小 520px 并弹性伸缩；右侧冲突/跟进与报告 320–360px。1024px 以下左右面板可收起；平板改抽屉/Tab。聊天区用 `useInfiniteQuery` 读取 `next_cursor`，首次自动加载全部消息页。

## 7.2 左侧需求清单

需求卡展示：`display_no`、类型标签、处理状态、标题、摘要、适用范围、制度核验状态、优先级、更新时间、证据来源入口。

筛选：按类型、状态、维度、优先级搜索；统计数必须与筛选结果一致。点击需求卡定位到来源消息并高亮。撤回只改变业务状态，不物理删除。

## 7.3 中间对话区

支持用户消息、Agent 提问、阶段总结、冲突提示、需求变更、系统状态消息。输入支持多行、Enter 发送、Shift+Enter 换行。发送后展示“发送中/已接收/排队/解析中/完成/失败”。断网时保留草稿，但不能显示为已保存。

`LISTENING` 状态显示“正在倾听，你可以继续补充”，仍能发送消息；需求卡可静默更新，但 Agent 不生成自动追问。`PAUSED` 则显示“已暂停”，只接受恢复/关闭等控制命令。

## 7.4 右侧冲突/跟进与报告

右侧只展示冲突、待跟进事项和报告入口，不展示逐轮意图解析、字段纠正或反馈。需求详情抽屉只读；确认/编辑/撤回通过对话完成。

分析展示、字段纠正和反馈 API 已删除；`message_analyses` / `extracted_fields` / `analysis_corrections` / `analysis_feedback` 表保留用于历史、审计与迁移漂移检查。

## 7.5 前端数据与状态管理

- TanStack Query 管理服务端 Session/Message/Requirement/Report 数据。
- Zustand 仅管理当前选中消息、选中需求、侧栏展开状态、输入草稿等临时 UI 状态。
- SSE 收到事件后按事件类型失效对应 Query Cache；必要时用 REST 拉取权威快照。
- 前端只允许对“发送中”消息做乐观展示，需求状态以服务端事件/查询为准。
- 三栏所有跳转使用 `message_id/requirement_id/evidence_id`，不能依赖显示顺序或文本匹配。

## 7.6 SSE 事件契约

每个 Session 的事件使用单调递增 `event_seq`，持久化到 `session_events`。建议事件：

| Event | 必需字段 | 用途 |
|---|---|---|
| `message.accepted` | message_id、message_seq、processing_status | 消息接收 |
| `message.processing` | message_id、stage | 处理状态 |
| `requirement.created` | requirement_id、display_no、version_no | 左侧新增 |
| `requirement.updated` | requirement_id、version_no、changed_fields | 左侧刷新 |
| `requirement.confirmed` | requirement_id、version_no、confirmed_by | 已确认状态 |
| `authority.verified` | requirement_id、verification_id、authority_status | 制度核验 |
| `conflict.created/updated/resolved` | conflict_id、requirement_ids、status | 冲突卡片 |
| `question_plan.updated` | plan_revision、next_question_id | 当前问题计划 |
| `session.state_changed` | old_state、new_state、session_revision | 会话状态 |
| `agent.message.completed` | message_id、content | 对话回复 |
| `report.ready` | report_id、report_version、snapshot_revision | 报告入口 |
| `processing.failed` | message_id、error_code、retryable | 错误和重试 |

### SSE 恢复规则

- 连接：`GET /api/v1/sessions/{session_id}/events`。
- `Last-Event-ID` 使用 Session 内的 `event_seq`，例如 `1042`；同一连接路径绑定单个 Session。
- SSE 服务校验当前用户仍有该 Session 的读取权。
- Redis Pub/Sub 只做唤醒；事件正文从 PostgreSQL 查询。
- 重连后按 `event_seq > Last-Event-ID` 从 PG 补拉；若超过保留窗口，返回 `reset_required`，前端重新获取 Session 快照。
- 原生 EventSource 无法任意设置 Authorization Header：优先同源 HttpOnly/Secure/SameSite Cookie；使用 Bearer Header 时采用 `fetch` + ReadableStream；禁止把长期 Token 放在 URL Query。

---

# 8. 后端模块与代码工程结构

## 8.1 代码目录

```text
hospital-roster-agent/
├── apps/
│   ├── api/
│   │   ├── main.py
│   │   ├── dependencies.py
│   │   └── routers/
│   │       ├── auth.py
│   │       ├── sessions.py
│   │       ├── messages.py
│   │       ├── analyses.py
│   │       ├── requirements.py
│   │       ├── question_plans.py
│   │       ├── conflicts.py
│   │       ├── reports.py
│   │       └── events.py
│   └── worker/
│       ├── celery_app.py
│       └── tasks/
│           ├── drain_session.py
│           ├── generate_report.py
│           └── publish_outbox.py
├── src/roster_agent/
│   ├── domain/
│   │   ├── session/{entities.py,enums.py,policies.py}
│   │   ├── message/{entities.py,enums.py}
│   │   ├── requirement/{entities.py,enums.py,transitions.py}
│   │   ├── evidence/
│   │   ├── question_plan/
│   │   ├── conflict/
│   │   ├── authority/
│   │   └── report/
│   ├── application/
│   │   ├── use_cases/
│   │   ├── services/
│   │   ├── ports/
│   │   └── dto/
│   ├── infrastructure/
│   │   ├── db/{models,repositories,session_factory.py}
│   │   ├── queue/
│   │   ├── llm/{base.py,providers,prompt_manager.py}
│   │   ├── privacy/
│   │   ├── auth/
│   │   ├── audit/
│   │   └── observability/
│   └── config/
├── templates/
│   ├── question_templates/
│   ├── dictionaries/
│   └── prompts/
├── frontend/src/
│   ├── app/
│   ├── features/sessions/
│   ├── features/conversation/
│   ├── features/requirements/
│   ├── features/analysis/
│   ├── features/conflicts/
│   ├── features/reports/
│   └── shared/
├── migrations/                 # Alembic
├── tests/{unit,integration,contract,e2e,evals,security,performance}/
├── deploy/{docker,compose,k8s}/
├── docs/
├── pyproject.toml
├── uv.lock
├── alembic.ini
├── Dockerfile
└── README.md
```

## 8.2 核心模块责任边界

| 模块 | 负责 | 不负责 |
|---|---|---|
| `SessionService` | Session 创建、状态转换、租户作用域、版本修订 | LLM 意图识别 |
| `MessageService` | DLP 后入库、幂等、序号分配、消息查询 | 长耗时解析 |
| `AgentOrchestrator` | 单条消息流水线、上下文、调用顺序 | 绕过领域服务直接写表 |
| `ProviderManager` | Provider 注册、模型、超时、限流、Token 记录 | 决定业务状态 |
| `PromptManager` | Prompt 版本/Hash、Schema 绑定 | 在线任意修改 Prompt |
| `RequirementService` | 创建/更新/撤回/确认、版本、状态转换 | 自动制度判定 |
| `EvidenceService` | 来源消息、来源偏移、确认/制度文件证据 | 生成无来源结论 |
| `QuestionPlanner` | 节点完成度、依赖、下一问选择 | 改写已确认需求 |
| `ConflictService` | 规则冲突和语义候选、解决记录 | 自动裁定正确制度 |
| `AuthorityService` | 授权角色、文件来源、核验结论 | 从用户自述授予权限 |
| `ReportService` | 冻结快照、Markdown 生成、版本和 Hash | 从对话重新推断需求事实 |
| `AuditService` | 关键操作追加审计 | 保存未脱敏原文 |

## 8.3 Python 执行模型

MVP 使用同步 SQLAlchemy + Psycopg：
- FastAPI 中执行同步 DB IO 的 Router 使用普通 `def`，由 FastAPI 放入外部线程池；不要在 `async def` 内直接执行同步 SQLAlchemy/HTTPX 同步请求。
- Celery Worker 使用同步函数和独立 SQLAlchemy Session。
- 每个 API 请求、每个 Worker 任务、每个 SSE 读取周期各自创建并关闭 Session；不跨线程或协程共享 Session。
- LLM 网络请求只在 Worker 执行；API 不等待模型返回。
- SSE 使用异步流，但读数据库的同步调用必须经过线程池/独立同步迭代器，不得阻塞事件循环。

## 8.4 配置和密钥

- 非敏感配置：环境配置文件/ConfigMap；
- 密钥：本地 `.env` 仅用于开发；生产使用 Docker/K8s Secret 或医院 KMS/Vault；
- Prompt/领域模板：Git 管理、版本发布、Hash 校验；
- 运行日志：不得包含 Message 正文、Authorization Header、Prompt 全文或 API Key；
- 启动检查：数据库版本、Alembic head、Redis 连通性、模型配置和 Provider Health。

---

# 9. 数据库设计（开发核心）

## 9.1 存储选型

**PostgreSQL 是唯一业务事实源。** 默认推荐 PostgreSQL 18.7（18 主版本当前维护分支）；医院平台暂时只认证 17.x 时可按兼容子集部署。PostgreSQL 19.0 虽已于 2026-11-19 发布，但当前 Psycopg 3 公开兼容矩阵列明支持 PostgreSQL 10–18，因此不作为本次 Python/Psycopg 默认生产组合；待驱动和周边组件明确支持且医院完成验证后再升级。不要在新项目选用已停止支持的主版本；上线前固定受支持的小版本并制定补丁升级流程。

Redis 用途限定为：Celery Broker、Pub/Sub 唤醒通知、短时缓存、限流计数和临时锁辅助。Redis 丢失后必须可以从 PostgreSQL 的 Message、ProcessingJob、Outbox 和 SessionEvent 恢复。

报告 Markdown 和快照 JSONB 首版直接存 PostgreSQL。若后续支持制度文件上传，原文件放院内对象存储，数据库只保存文件元数据、哈希、权限和版本引用。

## 9.2 ID、时间和字段约定

| 项目 | 标准 |
|---|---|
| 主键 | UUID；由应用生成 UUIDv4，禁止使用连续整数暴露跨租户业务规模 |
| 业务展示编号 | `REQ-001`、`MSG-001` 只用于 UI，按 Session 生成，不能作为数据库外键 |
| 时间戳 | `timestamptz`，数据库统一 UTC；展示按医院/用户时区转换 |
| JSON 扩展字段 | PostgreSQL `jsonb`；只承载变化频繁/低频查询字段，核心查询字段必须列化 |
| 枚举 | `varchar + CHECK` 或受控字典表；通过 Alembic 迁移修改，不在代码中随意扩展 |
| 逻辑删除 | 业务撤回使用状态；用户/租户停用使用 `status`；不物理删除证据/确认/审计 |
| 乐观锁 | Session `revision`、Requirement `current_version`、QuestionPlan `plan_revision` |
| 租户外键 | 关键关系使用 `(tenant_id, id)` 组合唯一键和组合外键，禁止跨租户引用 |
| 并发写 | 必须有事务边界、`FOR UPDATE` 或版本校验；禁止跨模型 HTTP 调用长期持有 DB 事务 |

## 9.3 核心实体与字段字典

以下为逻辑/物理字段基线。`id` 默认 UUID 主键；除特别说明，业务表均包含 `tenant_id UUID NOT NULL`、`created_at TIMESTAMPTZ NOT NULL DEFAULT now()`、必要的 `updated_at`。

### 9.3.1 租户、用户和权限

| 表 | 必需字段 | 约束/说明 |
|---|---|---|
| `tenants` | `id`、`code`、`name`、`status`、`timezone`、`created_at` | `code` 唯一；status ACTIVE/DISABLED；保存医院默认时区 |
| `users` | `id`、`external_issuer`、`external_subject`、`display_name`、`email`、`status`、`created_at` | OIDC `issuer+subject` 唯一；不把医院业务岗位直接当系统角色 |
| `tenant_memberships` | `id`、`tenant_id`、`user_id`、`status`、`joined_at` | `(tenant_id,user_id)` 唯一；租户成员关系 |
| `role_definitions` | `id`、`role_code`、`display_name`、`role_category` | 系统级受控角色定义，如 BUSINESS_USER、POLICY_VERIFIER |
| `membership_role_assignments` | `id`、`tenant_id`、`membership_id`、`role_code`、`granted_by`、`granted_at`、`revoked_at` | 角色授予/撤销留痕；不存逗号分隔角色数组 |
| `membership_scopes` | `id`、`tenant_id`、`membership_id`、`scope_type`、`scope_code`、`valid_from`、`valid_to` | 数据范围授权，例如院区/科室/病区；范围字典来自医院配置 |

### 9.3.2 Session、Message 和 Analysis

| 表 | 必需字段 | 约束/说明 |
|---|---|---|
| `sessions` | `id`、`tenant_id`、`created_by`、`title`、`scenario_type`、`template_code`、`template_version`、`declared_business_role`、`scope_json`、`status`、`revision`、`next_input_seq`、`next_process_input_seq`、`next_message_order`、`next_event_seq`、`processing_blocked_message_id`、`processing_block_reason`、`created_at`、`updated_at`、`closed_at` | 各序号单调递增；`status` 为 Session 枚举；组合唯一 `(tenant_id,id)` |
| `messages` | `id`、`tenant_id`、`session_id`、`input_seq`（仅 USER）、`message_order`（全部消息）、`sender_type`、`actor_user_id`、`content_redacted`、`content_status`、`processing_status`、`idempotency_key`、`accepted_at`、`processed_at` | `(session_id,message_order)` 唯一；USER 的 `input_seq` 部分唯一；`content_redacted` 只保存脱敏后正文 |

**序号语义：** `input_seq` 只给用户输入消息分配，Worker 按此序号顺序处理；`message_order` 给用户/助手/系统所有展示消息分配，用于前端聊天排序。助手消息不占用 `input_seq`，从而避免助手回复插入造成 Worker 序号空洞。Session 字段 `next_process_input_seq` 只推进用户输入流。
| `message_analyses` | `id`、`tenant_id`、`message_id`、`attempt_no`、`analysis_status`、`schema_version`、`primary_intent`、`secondary_intents_json`、`proposal_json`、`model_provider`、`model_name`、`prompt_version`、`prompt_hash`、`base_session_revision`、`created_at` | `(message_id,attempt_no)` 唯一；只保存脱敏结构化提案，不必保存完整模型 Prompt/原始长响应 |
| `extracted_fields` | `id`、`tenant_id`、`analysis_id`、`dimension_code`、`field_code`、`raw_text`、`raw_value_json`、`normalized_value_json`、`value_type`、`unit_code`、`scope_json`、`constraint_type`、`confidence_level`、`field_status`、`source_start_utf16`、`source_end_utf16` | 区间必须 `>=0` 且 end>start；字段码受 Field Catalog 校验 |
| `analysis_corrections` | `id`、`tenant_id`、`analysis_id`、`extracted_field_id`、`old_value_json`、`new_value_json`、`reason`、`actor_user_id`、`created_at` | 追加式修正记录；不覆盖原始解析结果 |
| `analysis_feedback` | `id`、`tenant_id`、`analysis_id`、`actor_user_id`、`feedback_type`、`comment`、`created_at` | MARKED_CORRECT/IGNORED/NEEDS_REVIEW；仅反馈，不直接改需求确认状态 |

### 9.3.3 Requirement、Field、Evidence 和确认

| 表 | 必需字段 | 约束/说明 |
|---|---|---|
| `requirements` | `id`、`tenant_id`、`session_id`、`display_no`、`requirement_type`、`dimension_code`、`status`、`authority_status`、`current_version`、`created_by`、`created_at`、`updated_at`、`withdrawn_at` | 当前投影；`(session_id,display_no)` 唯一；`current_version>=1` |
| `requirement_versions` | `id`、`tenant_id`、`requirement_id`、`version_no`、`title`、`description`、`scope_json`、`constraint_type`、`priority`、`content_snapshot_json`、`change_type`、`change_reason`、`source_message_id`、`changed_by`、`created_at` | `(requirement_id,version_no)` 唯一；只追加不更新；Snapshot 保存该版本完整展示内容 |
| `requirement_field_values` | `id`、`tenant_id`、`requirement_id`、`version_no`、`field_code`、`ordinal`、`raw_value_json`、`normalized_value_json`、`value_type`、`unit_code`、`scope_json`、`source_extracted_field_id`、`field_status` | 组合外键引用 RequirementVersion；`(requirement_id,version_no,field_code,ordinal)` 唯一 |
| `evidences` | `id`、`tenant_id`、`requirement_id`、`requirement_version_no`、`evidence_type`、`source_message_id`、`source_analysis_id`、`source_extracted_field_id`、`source_start_utf16`、`source_end_utf16`、`quote_redacted`、`actor_user_id`、`created_at` | 来源类型 USER_MESSAGE/USER_CONFIRMATION/AUTHORIZED_DOCUMENT/AUTHORIZED_SYSTEM/AI_SUGGESTION；AI_SUGGESTION 不得作为确认依据 |
| `requirement_confirmations` | `id`、`tenant_id`、`requirement_id`、`version_no`、`confirmed_by`、`confirmation_method`、`confirmation_note`、`created_at` | 精确绑定被确认版本；同一版本幂等唯一；只有授权用户写入 |
| `requirement_status_history` | `id`、`tenant_id`、`requirement_id`、`version_no`、`from_status`、`to_status`、`reason_code`、`actor_type`、`actor_user_id`、`source_message_id`、`created_at` | 每次状态变更追加；当前状态只是投影，历史不可覆盖 |
| `authority_verifications` | `id`、`tenant_id`、`requirement_id`、`version_no`、`verifier_user_id`、`verifier_role`、`source_evidence_id`、`scope_json`、`effective_from`、`effective_to`、`verification_result`、`note`、`created_at` | 独立制度核验记录；仅 POLICY_VERIFIER 范围内可写 |
| `follow_ups` | `id`、`tenant_id`、`requirement_id`、`follow_up_type`、`todo`、`responsible_role`、`owner_user_id`、`due_date`、`status`、`created_at`、`updated_at` | 负责人和日期允许 NULL；不得由 AI 编造 |

### 9.3.4 模板、问题节点、冲突

| 表 | 必需字段 | 约束/说明 |
|---|---|---|
| `question_template_versions` | `id`、`template_code`、`version`、`content_json`、`content_hash`、`status`、`published_by`、`published_at` | `(template_code,version)` 唯一；不可覆盖已发布模板 |
| `session_question_nodes` | `id`、`tenant_id`、`session_id`、`template_code`、`template_version`、`question_id`、`dimension_code`、`status`、`priority`、`position`、`answer_coverage_json`、`updated_at` | `(session_id,question_id)` 唯一；运行时状态只放这里 |
| `conflicts` | `id`、`tenant_id`、`session_id`、`conflict_type`、`impact_level`、`description`、`detector_type`、`status`、`resolution_question`、`resolution_summary`、`resolved_by`、`resolved_at`、`created_at` | 同一 Session 可有多个未决冲突；不自动裁决 |
| `conflict_requirements` | `tenant_id`、`conflict_id`、`requirement_id`、`requirement_version_no`、`status_before_conflict`、`evidence_id` | 复合主键/唯一约束；明确冲突对象和版本 |

### 9.3.5 Worker、Outbox、Event、Report、Audit

| 表 | 必需字段 | 约束/说明 |
|---|---|---|
| `processing_jobs` | `id`、`tenant_id`、`session_id`、`message_id`、`job_type`、`status`、`payload_json`、`attempts`、`max_attempts`、`next_retry_at`、`last_error_code`、`started_at`、`finished_at` | 消息处理任务 `(message_id,job_type)` 唯一；Session drain 仅由 Outbox 唤醒；`payload_json` 仅存非敏感任务参数 |
| `session_processing_leases` | `tenant_id`、`session_id`、`lease_owner`、`lease_until`、`fencing_token`、`updated_at` | `(tenant_id,session_id)` 唯一；只协调同一 Session 的 Worker |
| `outbox_events` | `id`、`tenant_id`、`aggregate_type`、`aggregate_id`、`event_type`、`payload_json`、`created_at`、`published_at`、`attempts`、`next_retry_at` | 发布前可重试；事件数据必须脱敏；Outbox 为可靠入队依据 |
| `session_events` | `id`、`tenant_id`、`session_id`、`event_seq`、`event_type`、`payload_json`、`created_at` | `(session_id,event_seq)` 唯一；SSE 事件事实源 |
| `report_requests` | `id`、`tenant_id`、`session_id`、`requested_by`、`report_type`、`requested_after_input_seq`、`idempotency_key`、`status`、`created_at`、`completed_at`、`report_snapshot_id` | 对报告请求设置输入序号屏障；同一幂等键只生成一个请求；请求本身不等于已生成报告 |
| `report_snapshots` | `id`、`tenant_id`、`session_id`、`report_type`、`report_version`、`snapshot_revision`、`snapshot_json`、`snapshot_hash`、`content_md`、`content_hash`、`status`、`generated_by`、`created_at` | `(session_id,report_type,report_version)` 唯一；快照/内容只追加；保存实际快照 revision |
| `audit_events` | `id`、`tenant_id`、`actor_user_id`、`action`、`resource_type`、`resource_id`、`request_id`、`before_json_redacted`、`after_json_redacted`、`created_at` | 追加式；before/after 先脱敏；限制查询权限 |
| `llm_calls` | `id`、`tenant_id`、`message_id`、`analysis_id`、`provider`、`model`、`prompt_version`、`prompt_hash`、`schema_version`、`input_tokens`、`output_tokens`、`latency_ms`、`status`、`error_code`、`created_at` | 记录运营元数据，不记录完整原文/密钥 |

## 9.4 关键 DDL（开发起步版）

以下 DDL 展示主键、租户外键、状态约束、版本和唯一索引。正式工程需通过 Alembic 维护完整迁移；所有 tenant-owned 表按同一模式增加 RLS 和审计约束。

```sql
-- 先启用 pgcrypto（或改用应用层 UUID 生成）；以下省略统一的 created_at/updated_at trigger。
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE tenants (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code        VARCHAR(64) NOT NULL UNIQUE,
    name        VARCHAR(200) NOT NULL,
    status      VARCHAR(16) NOT NULL CHECK (status IN ('ACTIVE','DISABLED')),
    timezone    VARCHAR(64) NOT NULL DEFAULT 'Asia/Shanghai',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE users (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    external_issuer   VARCHAR(255) NOT NULL,
    external_subject  VARCHAR(255) NOT NULL,
    display_name      VARCHAR(200) NOT NULL,
    email             VARCHAR(320),
    status            VARCHAR(16) NOT NULL CHECK (status IN ('ACTIVE','DISABLED')),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (external_issuer, external_subject)
);

CREATE TABLE tenant_memberships (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID NOT NULL REFERENCES tenants(id),
    user_id     UUID NOT NULL REFERENCES users(id),
    status      VARCHAR(16) NOT NULL CHECK (status IN ('ACTIVE','SUSPENDED','REVOKED')),
    joined_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, user_id),
    UNIQUE (tenant_id, id)
);

CREATE TABLE sessions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL REFERENCES tenants(id),
    created_by          UUID NOT NULL REFERENCES users(id),
    title               VARCHAR(200) NOT NULL,
    scenario_type       VARCHAR(32),
    template_code       VARCHAR(100) NOT NULL,
    template_version    VARCHAR(32) NOT NULL,
    declared_business_role VARCHAR(100),
    scope_json          JSONB NOT NULL DEFAULT '{}'::jsonb,
    status              VARCHAR(24) NOT NULL CHECK (status IN
      ('INIT','COLLECTING','LISTENING','CLARIFYING','REVIEWING','REPORT_READY','PAUSED','CLOSED')),
    revision            BIGINT NOT NULL DEFAULT 1 CHECK (revision >= 1),
    next_input_seq         BIGINT NOT NULL DEFAULT 1 CHECK (next_input_seq >= 1),
    next_process_input_seq BIGINT NOT NULL DEFAULT 1 CHECK (next_process_input_seq >= 1),
    next_message_order    BIGINT NOT NULL DEFAULT 1 CHECK (next_message_order >= 1),
    processing_blocked_message_id UUID,
    processing_block_reason VARCHAR(64),
    next_event_seq         BIGINT NOT NULL DEFAULT 1 CHECK (next_event_seq >= 1),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    closed_at           TIMESTAMPTZ,
    UNIQUE (tenant_id, id)
);

CREATE TABLE messages (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL,
    session_id          UUID NOT NULL,
    input_seq           BIGINT CHECK (input_seq IS NULL OR input_seq >= 1),
    message_order       BIGINT NOT NULL CHECK (message_order >= 1),
    sender_type         VARCHAR(16) NOT NULL CHECK (sender_type IN ('USER','ASSISTANT','SYSTEM')),
    actor_user_id       UUID,
    content_redacted    TEXT NOT NULL,
    content_status      VARCHAR(16) NOT NULL CHECK (content_status IN ('SAFE','REDACTED')),
    processing_status   VARCHAR(24) NOT NULL CHECK (processing_status IN
      ('RECEIVED','QUEUED','PROCESSING','RETRY_WAIT','COMPLETED','FAILED_FINAL','SKIPPED_PROCESSING')),
    idempotency_key     VARCHAR(120),
    accepted_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    processed_at        TIMESTAMPTZ,
    UNIQUE (tenant_id, id),
    UNIQUE (session_id, message_order),
    CHECK ((sender_type = 'USER' AND input_seq IS NOT NULL AND actor_user_id IS NOT NULL) OR (sender_type <> 'USER' AND input_seq IS NULL)),
    FOREIGN KEY (tenant_id, session_id) REFERENCES sessions(tenant_id, id),
    FOREIGN KEY (actor_user_id) REFERENCES users(id)
);
CREATE UNIQUE INDEX uq_user_message_input_seq
  ON messages(tenant_id, session_id, input_seq) WHERE input_seq IS NOT NULL;
CREATE UNIQUE INDEX uq_message_idempotency
  ON messages(tenant_id, actor_user_id, idempotency_key)
  WHERE idempotency_key IS NOT NULL;
CREATE INDEX ix_messages_session_order
  ON messages(tenant_id, session_id, message_order);
CREATE INDEX ix_messages_user_input
  ON messages(tenant_id, session_id, input_seq) WHERE input_seq IS NOT NULL;

CREATE TABLE message_analyses (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL,
    message_id          UUID NOT NULL,
    attempt_no          SMALLINT NOT NULL CHECK (attempt_no >= 1),
    analysis_status     VARCHAR(20) NOT NULL CHECK (analysis_status IN ('SUCCEEDED','FAILED','REJECTED')),
    schema_version      VARCHAR(32) NOT NULL,
    primary_intent      VARCHAR(48),
    secondary_intents_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    proposal_json       JSONB NOT NULL,
    model_provider      VARCHAR(64) NOT NULL,
    model_name          VARCHAR(128) NOT NULL,
    prompt_version      VARCHAR(64) NOT NULL,
    prompt_hash         CHAR(64) NOT NULL,
    base_session_revision BIGINT NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, message_id, attempt_no),
    FOREIGN KEY (tenant_id, message_id) REFERENCES messages(tenant_id, id)
);

CREATE TABLE extracted_fields (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL,
    analysis_id         UUID NOT NULL,
    dimension_code      VARCHAR(64) NOT NULL,
    field_code          VARCHAR(100) NOT NULL,
    raw_text            TEXT,
    raw_value_json      JSONB,
    normalized_value_json JSONB,
    value_type          VARCHAR(16) NOT NULL,
    unit_code           VARCHAR(64),
    scope_json          JSONB NOT NULL DEFAULT '{}'::jsonb,
    constraint_type     VARCHAR(20) CHECK (constraint_type IN ('HARD','SOFT','UNDETERMINED')),
    confidence_level    VARCHAR(8) NOT NULL CHECK (confidence_level IN ('HIGH','MEDIUM','LOW')),
    field_status        VARCHAR(24) NOT NULL,
    source_start_utf16  INTEGER,
    source_end_utf16    INTEGER,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, analysis_id) REFERENCES message_analyses(tenant_id, id),
    CHECK (source_start_utf16 IS NULL OR source_start_utf16 >= 0),
    CHECK (source_end_utf16 IS NULL OR source_start_utf16 IS NOT NULL AND source_end_utf16 > source_start_utf16)
);

CREATE TABLE requirements (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL,
    session_id          UUID NOT NULL,
    display_no          VARCHAR(24) NOT NULL,
    requirement_type    VARCHAR(32) NOT NULL CHECK (requirement_type IN
      ('PAIN_POINT','GOAL','FUNCTIONAL','BUSINESS_RULE','WORKFLOW','CONSTRAINT','DATA','PERMISSION','INTEGRATION','REPORT','NFR','ASSUMPTION')),
    dimension_code      VARCHAR(64) NOT NULL,
    status              VARCHAR(24) NOT NULL CHECK (status IN
      ('RECORDED','TO_CLARIFY','TO_CONFIRM','CONFIRMED','FOLLOW_UP','CONFLICT','DEFERRED','SKIPPED','NOT_APPLICABLE','WITHDRAWN')),
    authority_status    VARCHAR(24) NOT NULL CHECK (authority_status IN
      ('NOT_REQUIRED','TO_VERIFY','SOURCE_PROVIDED','AUTHORIZED_VERIFIED')),
    current_version     INTEGER NOT NULL DEFAULT 1 CHECK (current_version >= 1),
    created_by          UUID NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    withdrawn_at        TIMESTAMPTZ,
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, session_id, display_no),
    FOREIGN KEY (tenant_id, session_id) REFERENCES sessions(tenant_id, id),
    FOREIGN KEY (created_by) REFERENCES users(id)
);
CREATE INDEX ix_requirements_session_status
  ON requirements(tenant_id, session_id, status);
CREATE INDEX ix_requirements_session_dimension
  ON requirements(tenant_id, session_id, dimension_code);

CREATE TABLE requirement_versions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL,
    requirement_id      UUID NOT NULL,
    version_no          INTEGER NOT NULL CHECK (version_no >= 1),
    title               VARCHAR(240) NOT NULL,
    description         TEXT NOT NULL,
    scope_json          JSONB NOT NULL DEFAULT '{}'::jsonb,
    constraint_type     VARCHAR(20) NOT NULL CHECK (constraint_type IN ('HARD','SOFT','UNDETERMINED')),
    priority            VARCHAR(16),
    content_snapshot_json JSONB NOT NULL,
    change_type         VARCHAR(24) NOT NULL,
    change_reason       TEXT,
    source_message_id   UUID,
    changed_by          UUID NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, requirement_id, version_no),
    FOREIGN KEY (tenant_id, requirement_id) REFERENCES requirements(tenant_id, id),
    FOREIGN KEY (tenant_id, source_message_id) REFERENCES messages(tenant_id, id),
    FOREIGN KEY (changed_by) REFERENCES users(id)
);

CREATE TABLE requirement_field_values (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL,
    requirement_id      UUID NOT NULL,
    version_no          INTEGER NOT NULL,
    field_code          VARCHAR(100) NOT NULL,
    ordinal             SMALLINT NOT NULL DEFAULT 0,
    raw_value_json      JSONB NOT NULL,
    normalized_value_json JSONB,
    value_type          VARCHAR(16) NOT NULL,
    unit_code           VARCHAR(64),
    scope_json          JSONB NOT NULL DEFAULT '{}'::jsonb,
    source_extracted_field_id UUID,
    field_status        VARCHAR(24) NOT NULL,
    UNIQUE (tenant_id, requirement_id, version_no, field_code, ordinal),
    FOREIGN KEY (tenant_id, requirement_id, version_no)
      REFERENCES requirement_versions(tenant_id, requirement_id, version_no),
    FOREIGN KEY (tenant_id, source_extracted_field_id) REFERENCES extracted_fields(tenant_id, id)
);

CREATE TABLE evidences (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL,
    requirement_id      UUID NOT NULL,
    requirement_version_no INTEGER,
    evidence_type       VARCHAR(32) NOT NULL CHECK (evidence_type IN
      ('USER_MESSAGE','USER_CONFIRMATION','AUTHORIZED_DOCUMENT','AUTHORIZED_SYSTEM','AI_SUGGESTION')),
    source_message_id   UUID,
    source_analysis_id  UUID,
    source_extracted_field_id UUID,
    source_start_utf16  INTEGER,
    source_end_utf16    INTEGER,
    quote_redacted      VARCHAR(1000),
    actor_user_id       UUID,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, requirement_id) REFERENCES requirements(tenant_id, id),
    FOREIGN KEY (tenant_id, source_message_id) REFERENCES messages(tenant_id, id),
    FOREIGN KEY (tenant_id, source_analysis_id) REFERENCES message_analyses(tenant_id, id),
    FOREIGN KEY (actor_user_id) REFERENCES users(id),
    FOREIGN KEY (tenant_id, source_extracted_field_id) REFERENCES extracted_fields(tenant_id, id),
    CHECK ((source_start_utf16 IS NULL AND source_end_utf16 IS NULL) OR
           (source_start_utf16 >= 0 AND source_end_utf16 > source_start_utf16))
);

CREATE TABLE requirement_confirmations (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL,
    requirement_id      UUID NOT NULL,
    version_no          INTEGER NOT NULL,
    confirmed_by        UUID NOT NULL,
    confirmation_method VARCHAR(24) NOT NULL CHECK (confirmation_method IN ('WEB_BUTTON','EXPLICIT_TEXT','REVIEW_WORKFLOW')),
    confirmation_note   TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, requirement_id, version_no),
    FOREIGN KEY (tenant_id, requirement_id, version_no)
      REFERENCES requirement_versions(tenant_id, requirement_id, version_no),
    FOREIGN KEY (confirmed_by) REFERENCES users(id)
);

CREATE TABLE requirement_status_history (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL,
    requirement_id  UUID NOT NULL,
    version_no      INTEGER NOT NULL,
    from_status     VARCHAR(24),
    to_status       VARCHAR(24) NOT NULL,
    reason_code     VARCHAR(64) NOT NULL,
    actor_type      VARCHAR(16) NOT NULL CHECK (actor_type IN ('USER','AGENT','SYSTEM')),
    actor_user_id   UUID,
    source_message_id UUID,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, requirement_id, version_no)
      REFERENCES requirement_versions(tenant_id, requirement_id, version_no),
    FOREIGN KEY (tenant_id, source_message_id) REFERENCES messages(tenant_id, id),
    FOREIGN KEY (actor_user_id) REFERENCES users(id)
);
CREATE INDEX ix_requirement_status_history
  ON requirement_status_history(tenant_id, requirement_id, created_at);

CREATE TABLE processing_jobs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL,
    session_id      UUID NOT NULL,
    message_id      UUID NOT NULL,
    job_type        VARCHAR(32) NOT NULL CHECK (job_type IN ('PROCESS_MESSAGE')),
    status          VARCHAR(24) NOT NULL CHECK (status IN ('QUEUED','RUNNING','RETRY_WAIT','SUCCEEDED','FAILED_FINAL')),
    payload_json    JSONB NOT NULL DEFAULT '{}'::jsonb,
    attempts        SMALLINT NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    max_attempts    SMALLINT NOT NULL DEFAULT 5 CHECK (max_attempts > 0),
    next_retry_at   TIMESTAMPTZ,
    last_error_code VARCHAR(64),
    started_at      TIMESTAMPTZ,
    finished_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, message_id, job_type),
    FOREIGN KEY (tenant_id, session_id) REFERENCES sessions(tenant_id, id),
    FOREIGN KEY (tenant_id, message_id) REFERENCES messages(tenant_id, id)
);
CREATE INDEX ix_processing_jobs_retry
  ON processing_jobs(status, next_retry_at) WHERE status = 'RETRY_WAIT';

CREATE TABLE session_processing_leases (
    tenant_id       UUID NOT NULL,
    session_id      UUID NOT NULL,
    lease_owner     VARCHAR(160) NOT NULL,
    lease_until     TIMESTAMPTZ NOT NULL,
    fencing_token   BIGINT NOT NULL CHECK (fencing_token >= 1),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, session_id),
    FOREIGN KEY (tenant_id, session_id) REFERENCES sessions(tenant_id, id)
);

CREATE TABLE outbox_events (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL,
    aggregate_type  VARCHAR(64) NOT NULL,
    aggregate_id    UUID NOT NULL,
    event_type      VARCHAR(64) NOT NULL,
    payload_json    JSONB NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    published_at    TIMESTAMPTZ,
    attempts        SMALLINT NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    next_retry_at   TIMESTAMPTZ,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id)
);
CREATE INDEX ix_outbox_unpublished
  ON outbox_events(created_at) WHERE published_at IS NULL;

CREATE TABLE report_requests (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               UUID NOT NULL,
    session_id              UUID NOT NULL,
    requested_by            UUID NOT NULL REFERENCES users(id),
    report_type             VARCHAR(24) NOT NULL CHECK (report_type IN ('STAGE','FINAL','CHANGE')),
    requested_after_input_seq BIGINT NOT NULL CHECK (requested_after_input_seq >= 0),
    idempotency_key         VARCHAR(120) NOT NULL,
    status                  VARCHAR(24) NOT NULL CHECK (status IN ('QUEUED','WAITING_BARRIER','GENERATING','SUCCEEDED','FAILED')),
    report_snapshot_id      UUID,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at            TIMESTAMPTZ,
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, session_id, idempotency_key),
    FOREIGN KEY (tenant_id, session_id) REFERENCES sessions(tenant_id, id)
);
CREATE INDEX ix_report_requests_barrier
  ON report_requests(tenant_id, session_id, requested_after_input_seq)
  WHERE status IN ('QUEUED','WAITING_BARRIER','GENERATING');

CREATE TABLE report_snapshots (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL,
    session_id          UUID NOT NULL,
    report_type         VARCHAR(24) NOT NULL CHECK (report_type IN ('STAGE','FINAL','CHANGE')),
    report_version      INTEGER NOT NULL CHECK (report_version >= 1),
    snapshot_revision   BIGINT NOT NULL CHECK (snapshot_revision >= 1),
    snapshot_json       JSONB NOT NULL,
    snapshot_hash       CHAR(64) NOT NULL,
    content_md          TEXT NOT NULL,
    content_hash        CHAR(64) NOT NULL,
    status              VARCHAR(16) NOT NULL CHECK (status IN ('READY','REVOKED')),
    generated_by        UUID NOT NULL REFERENCES users(id),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, session_id, report_type, report_version),
    FOREIGN KEY (tenant_id, session_id) REFERENCES sessions(tenant_id, id)
);

ALTER TABLE report_requests
  ADD CONSTRAINT fk_report_requests_snapshot
  FOREIGN KEY (tenant_id, report_snapshot_id) REFERENCES report_snapshots(tenant_id, id);

CREATE TABLE session_events (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL,
    session_id          UUID NOT NULL,
    event_seq           BIGINT NOT NULL CHECK (event_seq >= 1),
    event_type          VARCHAR(64) NOT NULL,
    payload_json        JSONB NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, session_id, event_seq),
    FOREIGN KEY (tenant_id, session_id) REFERENCES sessions(tenant_id, id)
);
CREATE INDEX ix_session_events_replay
  ON session_events(tenant_id, session_id, event_seq);
```

> 上述为核心 DDL 片段，不替代完整 Alembic migration。`message_analyses/extracted_fields/conflicts/follow_ups/question_template_versions/session_question_nodes/authority_verifications/audit_events/llm_calls` 等表需按 9.3 字段字典补齐；全部 tenant-owned 表增加组合租户外键、必要唯一约束、检查约束、索引和 RLS。生产迁移必须包含 tenants/users/membership、业务表、任务/Lease/Outbox、报告和审计表的完整建表顺序与回滚策略；`app_runtime` 账号只授予必要 DML 权限，绝不拥有业务表或拥有 `BYPASSRLS`，`app_migrator` 与备份账号使用独立凭证。

## 9.5 核心索引与唯一性

| 对象 | 约束/索引 | 用途 |
|---|---|---|
| Session | `(tenant_id,id)` 唯一；`(tenant_id,updated_at DESC)` | 租户隔离、列表 |
| Message | `(session_id,message_order)` 唯一；USER 的 `(session_id,input_seq)` 部分唯一；`(tenant_id,actor_user_id,idempotency_key)` 部分唯一 | 展示顺序、用户输入处理顺序和幂等分离 |
| Analysis | `(message_id,attempt_no)` 唯一 | 同一消息多次尝试可追踪 |
| Requirement | `(session_id,display_no)` 唯一；`(tenant_id,session_id,status)`、`dimension_code` 索引 | 清单筛选 |
| RequirementVersion | `(requirement_id,version_no)` 唯一 | 历史版本 |
| FieldValue | `(requirement_id,version_no,field_code,ordinal)` 唯一 | 精确字段版本 |
| Confirmation | `(requirement_id,version_no)` 唯一 | 同一版本确认幂等 |
| QuestionNode | `(session_id,question_id)` 唯一 | Session 实例节点 |
| ConflictRelation | `(conflict_id,requirement_id,requirement_version_no)` 唯一 | 冲突证据 |
| SessionEvent | `(session_id,event_seq)` 唯一 | SSE 重放 |
| Report | `(session_id,report_type,report_version)` 唯一 | 报告版本 |
| Outbox | `(published_at,created_at)` 部分索引 | 未发布事件扫描 |

## 9.6 事务、Outbox 与快照一致性

`Session.revision` 在消息接收、解析提交、字段纠正、需求新增/变更/状态变化、问题计划变化、冲突变化、Session 控制和报告快照状态变化等会影响工作台当前视图的数据提交时递增。纯粹的模型调用计量不递增。`message_order`/`input_seq`/`event_seq` 各自独立，不能互相替代。

### 消息接收事务

同一个 PostgreSQL 事务执行：

1. `SELECT ... FOR UPDATE` 锁定 Session；
2. 检查 Session 未关闭且用户仍有写权限；
3. 检查幂等键；
4. 从 `sessions.next_input_seq` 分配用户输入 `input_seq` 并加一，同时从 `next_message_order` 分配 `message_order` 并加一；
5. 写 `messages`，状态 QUEUED；
6. 写 `processing_jobs`；
7. 写 `outbox_events(message.received)`；
8. `sessions.revision += 1`；
9. 提交后返回 202。

Outbox Publisher 用 `FOR UPDATE SKIP LOCKED` 扫描未发布事件，投递 Celery `drain_session(session_id)`。发布成功再更新 `published_at`。即使 Celery 消息重复投递也不会产生重复处理。

### Worker 事务

不要在 LLM HTTP 调用期间保持长事务或长时间持有 `SELECT FOR UPDATE`。Worker 用租约串行化，读上下文后释放 DB 连接去调用模型，最后开短事务锁定 Session 并校验租约 `fencing_token`、`next_process_input_seq` 和目标需求版本，再提交变更。

### 报告快照事务

- 用 `REPEATABLE READ` 事务读取 Session、当前需求版本、字段、证据、冲突、待跟进和问题计划。
- 读取 `sessions.revision` 作为 `snapshot_revision`。
- 构造不可变 `snapshot_json`，计算 SHA-256 `snapshot_hash`。
- 在同一个逻辑快照下生成 Markdown，进行 DLP/结构完整性校验，保存 `content_md` 和 `content_hash`。
- `(session_id, report_type, report_version)` 唯一，报告创建接口支持幂等键；API 在锁定 Session 的短事务中读取 `next_input_seq - 1` 写入 `report_requests.requested_after_input_seq`，Outbox 唤醒 Session Drain，而不是直接并发扫描业务表。
- 报告请求记录 `requested_after_input_seq = sessions.next_input_seq - 1`，该值是生成屏障。Session Drain 每次完成一个输入后，必须先检查 `requested_after_input_seq <= next_process_input_seq - 1` 的最早待生成报告请求；存在则在处理更大的 `input_seq` 前先完成报告快照，避免报告请求之后的新消息抢先进入快照。报告 Worker 必须获取同一 Session Lease，并以 fencing token 校验。若屏障前存在 `FAILED_FINAL`/被阻塞消息，报告允许以当前已提交的业务状态生成，但必须把该消息及其后仍未处理的输入单列为“未处理输入”，附 message_id/input_seq/状态；报告不得声称这些内容已被解析，也不得推进 `next_process_input_seq`。`RETRY_WAIT` 尚未达到终态时，默认等待重试或由用户显式选择生成带未处理项的报告。
- 后续需求变化只增加 Session revision，不修改历史快照。

---

# 10. 同一 Session 消息顺序、幂等和任务恢复

这是 V2.0 最重要的实现补充。

## 10.1 为什么不能依赖 Celery 队列顺序

Celery 负责投递任务，不是业务序列控制器。不同 Worker 可以并发取任务，重试和重新投递也可能改变实际开始顺序。因此不得采用“每条消息一个任务，谁先拿到谁先处理”的实现。

## 10.2 Session Wakeup + Drain 模式

API/Outbox 每接收一条新消息只投递 `drain_session(session_id)` 唤醒任务。Worker 获取数据库租约后，读取 Session 的 `next_process_input_seq`，只处理该 `input_seq` 对应的 USER 消息。完成事务后将 `next_process_input_seq += 1`；继续下一条前先检查是否存在已到屏障的 `report_requests`，如有则优先冻结报告快照。消息顺序由数据库序号保证，不由 Redis/Celery 排序保证。

```mermaid
sequenceDiagram
  participant API as FastAPI
  participant PG as PostgreSQL
  participant O as Outbox Publisher
  participant C as Celery
  participant W as Worker
  participant L as LLM

  API->>PG: 锁 Session，分配 input_seq=12 与 message_order，写 Message/Job/Outbox
  PG-->>API: Commit
  API-->>API: 返回 202 + message_id
  O->>PG: 领取 outbox 事件
  O->>C: drain_session(session_id)
  C->>W: 唤醒任务
  W->>PG: 获取 Session Lease + fencing_token
  W->>PG: 读取 input_seq=12 的 USER 消息
  W->>L: 结构化解析（不持有 DB 长事务）
  L-->>W: AnalysisProposal
  W->>PG: 短事务校验租约/序号/版本，写领域变更和事件
  W->>PG: next_process_input_seq=13
  W->>PG: 继续处理 input_seq=13（如已入队）
```

## 10.3 租约和 Fencing Token

`session_processing_leases` 每个 Session 仅一条记录：
- `lease_owner`：Worker 实例/任务标识；
- `lease_until`：租约截止时间；
- `fencing_token`：每次成功获得新租约递增；
- `updated_at`。

获取租约用原子 `INSERT ... ON CONFLICT ... DO UPDATE ... WHERE lease_until < now()`。续租周期小于租约时长三分之一。每次写最终处理结果前必须确认当前 `fencing_token` 与本 Worker 获得的一致；否则丢弃旧 Worker 的结果，不得提交。

建议初始配置：租约 90 秒、心跳 20 秒、单次模型调用超时 45 秒、Worker hard time limit 75 秒；这些值需按模型 P99 和部署网络压测调整。心跳必须使用独立数据库 Session/连接，不能跨线程共享 ORM Session。

## 10.4 失败和后续消息处理

- `RETRY_WAIT`：按指数退避；`next_process_input_seq` 不推进，后续消息等待，保证上下文顺序。
- `FAILED_FINAL`：Session 标记 `PROCESSING_BLOCKED` 派生标志或 `processing_block_reason`；前端展示“重试/跳过处理”。
- 用户重试：重置该 Job 并创建新的 Analysis Attempt，不重建 Message，不改变 input_seq/message_order。
- 用户跳过处理：要求二次确认；将 Message 标记 `SKIPPED_PROCESSING`，保存操作者和原因，推进 `next_process_input_seq`。
- 处理完成：同一事务内写解析/需求/证据/事件、Job SUCCEEDED、Message COMPLETED、Session revision 和 next_process_input_seq。
- Outbox/Celery 重复唤醒由 Session Lease 和 `next_process_input_seq` 去重。

## 10.5 控制指令与正在处理的消息

自然语言中的暂停/静默/继续会作为意图候选与业务字段一同解析；系统在提交前读取 Session 最新状态，确保用户点击 UI 暂停后不会又生成追问。显式 UI 控制 API 在短事务中锁定 Session、校验当前状态、执行状态转换并写 `session_events`/`audit_events`。控制命令不能删除或跳过已接收消息。

---

# 11. REST API 与数据契约

## 11.1 通用约定

- API 前缀：`/api/v1`；JSON UTF-8；统一 UTC ISO 8601。
- 认证：生产优先 OIDC Cookie/Token；当前租户由身份上下文解析，客户端不得指定可信 tenant_id。
- 写操作支持 `Idempotency-Key`；涉及版本变更需携带 `expected_version` 或 `If-Match`。
- 错误响应：`{"code":"...","message":"...","request_id":"...","details":{}}`；不得在错误中回显敏感原文。
- 消息、报告为异步处理：先返回 202，再由状态查询/SSE 通知最终结果。
- 查询必须做资源级授权，不可只判断 endpoint 是否登录。

## 11.2 API 清单

| Method | Endpoint | 用途 | 成功响应 |
|---|---|---|---|
| GET | `/auth/me` | 当前用户、租户、授权角色/范围 | 200 |
| POST | `/sessions` | 创建 Session | 201 |
| GET | `/sessions` | 授权范围内会话列表 | 200 |
| GET | `/sessions/{session_id}` | 会话详情/状态/版本 | 200 |
| PATCH | `/sessions/{session_id}` | 修改标题/允许编辑的元信息 | 200 |
| POST | `/sessions/{session_id}/messages` | 发送用户消息 | 202 |
| GET | `/sessions/{session_id}/messages` | 游标分页消息 | 200 |
| GET | `/messages/{message_id}` | 消息及处理状态 | 200 |
| GET | `/messages/{message_id}/analysis` | 当前有效解析/历史分析 | 200 |
| POST | `/messages/{message_id}/retry` | 重试 FAILED_FINAL 消息 | 202 |
| POST | `/messages/{message_id}/skip-processing` | 跳过失败消息继续序列 | 200 |
| GET | `/sessions/{session_id}/requirements` | 需求卡、统计、筛选 | 200 |
| GET | `/requirements/{requirement_id}` | 需求详情、证据、版本、冲突 | 200 |
| PATCH | `/requirements/{requirement_id}` | 修改需求草稿/描述/字段 | 200 |
| POST | `/requirements/{requirement_id}/confirm` | 确认具体版本 | 200 |
| POST | `/requirements/{requirement_id}/withdraw` | 撤回需求 | 200 |
| POST | `/requirements/{requirement_id}/authority-verifications` | 制度核验 | 201 |
| GET | `/requirements/{requirement_id}/versions` | 版本历史 | 200 |
| GET | `/sessions/{session_id}/question-plan` | 问题计划 | 200 |
| PATCH | `/sessions/{session_id}/question-plan` | 用户调整顺序/延后/跳过 | 200 |
| POST | `/sessions/{session_id}/controls` | listen/pause/resume/review/close | 200 |
| GET | `/sessions/{session_id}/conflicts` | 冲突列表 | 200 |
| POST | `/conflicts/{conflict_id}/resolve` | 记录澄清/授权决策 | 200 |
| GET | `/sessions/{session_id}/events` | SSE 事件 | text/event-stream |
| POST | `/sessions/{session_id}/reports` | 创建阶段/最终报告任务 | 202 |
| GET | `/reports/{report_id}` | 报告元数据/生成状态 | 200 |
| GET | `/reports/{report_id}/markdown` | Markdown 内容 | 200 |
| GET | `/templates` | 可用模板版本 | 200 |

> 实现契约以 `specs/001-requirement-collection-mvp/contracts/rest-api.md` 为准；该契约在 11.2 基础上新增 follow-ups、admin deletions 与 health 端点，技术方案下一次修订时同步。

## 11.3 请求/响应 Schema

### 创建 Session

```json
POST /api/v1/sessions
{
  "title": "住院病区护理排班需求梳理",
  "template_code": "hospital_roster_general",
  "scenario_type": "NEW_SYSTEM",
  "declared_business_role": "WARD_NURSE_MANAGER",
  "scope": {"org_unit_labels": ["普通病区"]}
}
```

响应：`201 Created`

```json
{
  "session_id": "uuid",
  "status": "INIT",
  "template_code": "hospital_roster_general",
  "template_version": "1.0.0",
  "revision": 1,
  "created_at": "2026-11-28T09:00:00Z"
}
```

### 发送消息

```json
POST /api/v1/sessions/{session_id}/messages
Idempotency-Key: client-generated-uuid
{
  "content": "我想一下，你先听着。普通病区夜班至少 3 个护士，ICU 可能要 4 个，这个还要问护理部。"
}
```

响应：`202 Accepted`

```json
{
  "message_id": "uuid",
  "session_id": "uuid",
  "input_seq": 18,
  "processing_status": "QUEUED",
  "accepted_at": "2026-11-28T09:00:01Z",
  "events_url": "/api/v1/sessions/{session_id}/events"
}
```

### 需求确认

```json
POST /api/v1/requirements/{requirement_id}/confirm
{
  "expected_version": 3,
  "confirmation_method": "WEB_BUTTON",
  "confirmation_note": "该需求描述准确"
}
```

若当前版本已经变为 4，返回 `409 VERSION_CONFLICT`，前端拉取最新详情后让用户重新核对。不得把旧版本确认应用到新版本。

### 字段纠正

```json
POST /api/v1/analyses/{analysis_id}/corrections
{
  "extracted_field_id": "uuid",
  "new_value": 3,
  "new_unit_code": "PERSON_PER_SHIFT",
  "new_scope": {"org_unit_code": "WARD_GENERAL", "shift_code": "NIGHT"},
  "reason": "原字段范围识别不完整",
  "apply_to_requirement_id": "uuid",
  "expected_requirement_version": 2
}
```

纠正记录先写入 `analysis_corrections`；只有请求中显式 `apply_to_requirement_id` 且版本匹配时，才创建 RequirementVersion。无论是否应用，都不创建确认记录。

## 11.4 控制 API

```json
POST /api/v1/sessions/{session_id}/controls
{
  "command": "LISTEN",
  "expected_session_revision": 27,
  "reason": "用户希望继续补充"
}
```

`command` 枚举：`LISTEN`、`PAUSE`、`RESUME`、`REVIEW`、`CLOSE`。`SKIP/DEFER/REORDER` 通过 QuestionPlan API 管理，避免把问题节点指令误作 Session 生命周期命令。

## 11.5 错误码

| HTTP | Code | 含义 |
|---:|---|---|
| 400 | `INVALID_ARGUMENT` | 参数格式错误 |
| 401 | `UNAUTHENTICATED` | 未登录/凭证失效 |
| 403 | `FORBIDDEN` | 当前用户无权访问或执行 |
| 404 | `RESOURCE_NOT_FOUND` | 不存在或无权可见的资源 |
| 409 | `VERSION_CONFLICT` | 版本过期 |
| 409 | `SESSION_CLOSED` | 会话已结束 |
| 409 | `MESSAGE_SEQUENCE_BLOCKED` | 前序消息未完成/失败待处理 |
| 413 | `MESSAGE_TOO_LARGE` | 消息超限 |
| 422 | `DOMAIN_VALIDATION_FAILED` | 领域规则校验失败 |
| 422 | `SENSITIVE_CONTENT_REQUIRES_REDACTION` | 内容需要脱敏后再提交 |
| 429 | `RATE_LIMITED` | 限流 |
| 502 | `LLM_PROVIDER_ERROR` | 模型供应商错误 |
| 503 | `PROCESSING_UNAVAILABLE` | Worker/Broker 不可用；若消息已入库仍返回消息 ID |
| 504 | `PROCESSING_TIMEOUT` | 后台任务超过处理时限，任务状态仍可查 |

---

# 12. LLM Provider、Prompt 与评测体系

## 12.1 Provider Adapter 接口

上层只依赖统一接口，不直接依赖模型厂商 SDK：

```python
from dataclasses import dataclass
from typing import Protocol, Any

@dataclass(frozen=True)
class ModelRequest:
    system_prompt: str
    user_payload: dict[str, Any]
    json_schema: dict[str, Any]
    model: str
    temperature: float = 0.0
    max_output_tokens: int = 3000
    timeout_seconds: float = 45.0

@dataclass(frozen=True)
class ModelResponse:
    raw_json: str
    provider: str
    model: str
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int
    request_id: str | None

class LLMProvider(Protocol):
    def generate_structured(self, request: ModelRequest) -> ModelResponse: ...
```

ProviderAdapter 必须统一处理：连接/读取超时、重试分类、429/5xx、请求 ID、Token 用量、模型名、内容安全错误和结构化输出模式差异。所有模型供应商调用必须有最大超时和最大输出 Token 限制。

## 12.2 单轮模型调用策略

MVP 默认一条用户消息只进行一次核心联合解析：多意图 + 字段抽取 + 歧义 + 风险候选。下一问优先由规则模板生成；只有需要自然语言润色时再调用一个短生成请求。这样降低成本、响应尾延迟和多次模型调用之间的结果不一致。

回复由 `ReplyPolicy` 选择模式：`NONE`（LISTENING/PAUSED/`LISTEN`）、`SAFETY_FIXED`（`SENSITIVE_PRIVACY`）、`ASK_QUESTION_LLM`（概念/产品提问）、`REDIRECT_LLM`（`OFF_TOPIC`/`OUT_OF_SCOPE`）、`SUBSTANTIVE_LLM`（其余）。redirect/explain 使用独立 `redirect_reply/v1.0.0` Prompt，OUT_OF_SCOPE 必须先说明边界再拉回；连续跑题次数从最近分析派生并注入 Prompt，阈值默认 2。LLM 失败回退确定性话术。

模型路由只允许在 Provider 配置中预设：`analysis_model`、`optional_rephrase_model`。MVP 不启用 Agent 自主选择模型或动态访问外部工具。

## 12.3 Prompt 版本管理

每个 Prompt 文件具备：`prompt_code`、`version`、`content_hash`、`schema_version`、`released_at`、`released_by`、`test_case_version`。

变更过程：Git PR → 单元/Schema 测试 → 离线 LLM Evaluation → Review → 发布。一次 message_analysis 必须记录 Prompt 版本、Hash、模型、Provider、Schema 版本。历史分析不因 Prompt 更新而被重算。

## 12.4 LLM 输出校验

建议 Pydantic 配置：

```python
from pydantic import BaseModel, ConfigDict, Field

class StrictProposal(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    schema_version: str = Field(min_length=1, max_length=16)
    primary_intent: str
    secondary_intents: list[str] = Field(default_factory=list, max_length=10)
    field_proposals: list[dict] = Field(default_factory=list, max_length=80)
    ambiguities: list[dict] = Field(default_factory=list, max_length=30)
    risk_flags: list[str] = Field(default_factory=list, max_length=30)
```

实际代码必须把 `dict/str` 替换成完整的嵌套类型、Literal/Enum、单位码和字段字典约束；上例仅演示配置。解析使用 Pydantic `model_validate_json` 或等效严格验证路径；任何未定义字段、非法枚举、越界长度和错误来源区间都不能静默忽略。

## 12.5 评测集与质量指标

建立冻结的、脱敏的医院排班语料集，按场景分层：新建、替换、局部优化、多意图、跨维度补充、修改/撤回、静默、暂停/恢复、冲突、隐私、跑题、报告请求。按患者/医院/人员敏感内容规则脱敏后才可进入评测集。

| 指标 | 统计方式 | MVP 目标（沿用 PRD） | 门禁 |
|---|---|---:|---|
| 多意图识别 | Multi-label Micro/Macro F1、每类 Recall | 关键意图路由准确率 ≥95% | 高危控制指令 Recall 单独统计 |
| 字段抽取 | field-level Precision/Recall/F1；数值 exact match 和归一化 match 分开 | 关键字段 F1 ≥90% | 范围、单位、数值关键字段必须单独报告 |
| 来源定位 | source span exact/overlap match | 关键字段 100% 有可定位来源 | 没有来源不得落为有效需求字段 |
| 置信等级 | 与人工难度标签做分桶统计 | 仅作提示，不设独立成功门槛 | 不可用来自动确认 |
| 冲突识别 | 冻结高危冲突集漏检 | 0 个已知高危漏检 | 所有候选需人工验证 |
| 状态控制 | LISTENING/Pause/Resume/Close 行为准确率 | 100% 核心路径 | 静默漏回复作为严重缺陷 |
| 严重错误确认 | 抽检已确认需求是否有具体确认人、版本和证据 | 0 | 发布阻断项 |

测试数据按医院/科室/表达模式隔离训练调优和验收，避免相似样本泄漏。每次换模型、Prompt、词典或 Schema 版本，都必须运行回归评测并存档。

---

# 13. 关键端到端流程

## 13.1 首轮创建

1. 用户登录、选择模板和范围。
2. API 验证租户成员关系和创建权限，创建 Session（INIT）并绑定模板版本。
3. 前端显示开放式起始问题，不展示 17 题长问卷。
4. 用户发送首条消息，DLP 前置检查后写入 Message/Job/Outbox。
5. Worker 解析建设目标、项目场景、最小范围和角色声明，创建首批需求及初始问题节点。
6. Session 进入 COLLECTING；前端通过 SSE 获取需求、分析和问题计划事件。

## 13.2 多意图 + 静默 + 需求修改

用户输入：“先别问了，我想想。另外夜班人数从 2 个改成 3 个，报表先放后面。”

期望处理：
- 识别 `LISTEN`、`MODIFY_REQUIREMENT`、`DEFER` 多个意图；
- 校验“夜班 2 人”目标需求是否唯一，不唯一则新建候选或发起澄清；
- 创建 RequirementVersion 记录 2→3，附消息证据；
- 报表相关 QuestionNode 变成 DEFERRED；
- Session 进入 LISTENING；
- 不创建任何 Assistant 消息（静默严格不回复）；
- 新需求仍为 RECORDED/TO_CONFIRM，绝不因用户说“从 2 改成 3”就无条件确认为制度规则。

## 13.3 右侧纠正（已删除）

本节为历史设计。分析展示/字段纠正/反馈 API 已删除，Web 不再提供右侧编辑；字段纠正通过对话产生新需求版本。`analysis_corrections` / `analysis_feedback` 表保留，避免破坏历史数据与迁移漂移。

## 13.4 需求确认和制度核验

普通需求确认：授权用户在需求详情确认特定 `version_no`，后端校验角色、数据范围、状态和版本一致性，插入 confirmation 和 USER_CONFIRMATION Evidence，更新 Requirement.status=CONFIRMED。

自动确认（USER_STATEMENT）：用户本人直述的 `PAIN_POINT`/`GOAL`，在来源可定位、无歧义、非差异更新且发送者为用户本人时，服务端在创建/追加版本后写入 `USER_STATEMENT` 确认、`USER_CONFIRMATION` 证据、`USER_STATED` 状态历史与 `requirement.auto_confirmed` 审计，状态进入 `CONFIRMED`；`authority_status` 不变。歧义、低置信度、冲突或差异更新不得自动确认。

对话确认/撤回：采用两步动作；第一轮解析目标并写 `sessions.pending_action_json`，第二轮读取 `confirmation_decision`（CONFIRM/REJECT/UNCLEAR）后才执行确认或撤回。差异更新先落 `TO_CONFIRM`，用户确认后 `CONFIRMED`；拒绝时追加回退版本（旧值），恢复差异前状态并记录 `USER_REJECTED_CHANGE`。

制度核验：制度责任人打开规则详情，检查制度来源、版本、适用范围、生效日期，提交独立核验记录，AuthorityService 更新 authority_status。系统管理员不能仅凭管理角色执行核验。

## 13.5 冲突澄清

1. RequirementService 创建新版本后调用 ConflictService。
2. 规则检测根据统一范围键对比有效需求版本；语义检测模型只生成候选。
3. 创建 Conflict、ConflictRequirement 关联双方版本和证据。
4. 两条需求进入 CONFLICT 或在卡片上展示关联冲突；保留冲突发生前的状态。
5. QuestionPlanner 生成一个聚焦澄清问题。
6. 用户/授权责任人回答后创建决策证据和新版本。
7. Conflict 显式 RESOLVED；相关需求转 TO_CONFIRM/TO_CLARIFY，并按当前版本重新确认。

## 13.6 报告生成

报告类型：阶段报告、最终需求报告、变更报告。

1. 用户点击报告按钮或发送自然语言报告请求；
2. API 创建 report job，返回 202；
3. Worker 读取稳定快照（见 9.6），构建结构化报告数据；
4. Markdown 模板渲染，展示明确缺失字段/未提供项，不补造数据；
5. 检查类型、状态、制度核验、证据来源、冲突和跟进项完整性；
6. DLP 检查报告输出；
7. 存储快照 JSON、snapshot hash、Markdown、content hash 和 report version；
8. 推送 `report.ready`。

报告必须包含：项目概况、范围、痛点、已确认需求、待确认/待澄清、冲突、待跟进、延后/跳过/不适用/撤回、排班业务模型、规则及制度核验状态、流程、权限/集成、报表/NFR、MVP 优先级建议（注明待确认）、验收标准、风险假设和证据索引。

报告事实只能来自台账、版本、证据和用户输入。LLM 不得添加任何未在快照数据中出现的数值、人员数量、制度名称、负责人或日期。

---

# 14. 安全、审计与数据治理

## 14.1 审计事件

至少记录：登录、创建/关闭 Session、发送消息（只记录 ID/摘要 Hash，不写正文）、字段纠正、需求创建/修改/确认/撤回、制度核验、冲突解决、问题计划变更、报告生成/查看/导出、成员/角色/范围调整、模板发布和数据删除/脱敏执行。

审计字段：`tenant_id`、`actor_user_id`、`action`、`resource_type`、`resource_id`、`request_id`、脱敏前后摘要、时间、来源 IP（按医院策略）、结果状态。审计表只追加；严禁把敏感原文直接放在 before/after JSON。

## 14.2 数据加密

- 传输：TLS 1.2+（由医院标准决定是否要求 1.3）；
- 数据库/磁盘/对象存储：使用院方存储加密或云 KMS；
- API Key、DB Password：Secret/KMS 管理；
- 需要保存的高敏字段：单独列级/应用层加密，密钥与数据库分离；
- 备份：加密、限制访问、定期恢复演练；
- 备份/导出也必须符合租户数据隔离和留存策略。

## 14.3 数据保留和删除

阶段 0 必须决定消息、需求、证据、报告、日志、审计、备份的保留期限、删除和法律保全策略。撤回需求不物理删除。对依法/依院规需要删除的数据，应实现受控数据删除工作流，清理主库、缓存、搜索索引、对象存储和按策略到期备份；删除请求及执行范围需审计。

## 14.4 安全测试

- 租户 A 的用户读取租户 B Session/Message/Report 必须 404/403；
- 只属于科室甲的成员不能查询科室乙数据；
- TENANT_ADMIN 不能因为是管理员就核验制度；
- 已撤销成员权限的 SSE 连接不能继续推送；
- 无 expected_version 或版本过期不能确认；
- Prompt Injection 不能触发工具/SQL/网络访问；
- 患者姓名/病历号不进入模型请求、普通日志或报告；
- RLS 开启时应用角色不能绕过；迁移/备份账号隔离。

---

# 15. 部署、配置与运维

## 15.1 试点部署拓扑

建议在医院批准的内网/专属环境运行 Docker Compose：

- `frontend-nginx`：静态文件和反向代理；
- `api`：FastAPI，多进程；
- `agent-worker`：消息 Session drain；
- `report-worker`：报告生成；
- `outbox-publisher`：Outbox 可靠投递；
- `postgres`：正式业务数据库（生产优先院内托管 PG）；
- `redis`：Broker + Pub/Sub；
- 可选 `prometheus/grafana` 或对接医院监控。

模型服务可为医院批准的外部服务或院内模型服务。若要求数据不出院内网络，消息和需求上下文只能发送到经批准的院内/专有模型端点；不能因数据库在内网就默认允许外部 LLM API。

## 15.2 生产部署

Kubernetes 仅在医院平台已具备且运维团队接受时采用，不作为 MVP 前置条件。生产建议：
- API 无状态横向扩容；
- Worker 按队列积压和模型配额扩容；
- PostgreSQL 采用托管/主备/备份方案；
- Redis 有鉴权、网络隔离和持久化策略；
- Outbound 模型请求走代理白名单；
- 密钥用 Secret 管理；
- 日志、指标和 Trace 进入院方监控；
- 对象存储使用院内授权资源。

## 15.3 环境配置

`local`、`test`、`staging`、`production` 四套环境独立数据库、Redis、Token、API Key 和数据集。自动化测试默认 Mock Provider；staging 使用合成/脱敏数据；生产不允许开发账号或默认密码。

环境变量基线：

```dotenv
APP_ENV=production
APP_SECRET_KEY=<managed-secret>
DATABASE_URL=postgresql+psycopg://...
REDIS_URL=redis://...
OIDC_ISSUER_URL=https://...
OIDC_CLIENT_ID=...
OIDC_CLIENT_SECRET=<managed-secret>
LLM_PROVIDER=approved_provider
LLM_BASE_URL=https://...
LLM_API_KEY=<managed-secret>
LLM_MODEL=approved-model
LLM_TIMEOUT_SECONDS=45
DLP_POLICY_VERSION=1.0.0
```

以上仅说明变量名，不允许将真实 Secret 写入 `.env`、Git、镜像或文档。

## 15.4 Celery 配置要点

- `task_serializer='json'`、`accept_content=['json']`；禁止 pickle。
- Worker 任务使用 `acks_late=True` 前提是业务任务已幂等；Celery 文档明确 late ack 下任务可能重复执行。
- `worker_prefetch_multiplier=1`，避免长模型任务被单 Worker 预取堆积。
- 设置 `task_soft_time_limit`、`task_time_limit`、最大重试和退避上限。
- Redis Broker 的 `visibility_timeout` 必须大于任务最大运行时长与安全余量。
- 对 Outbox/Session Lease 采用数据库恢复；不能只靠 Celery result backend 判断任务是否完成。
- `task_reject_on_worker_lost` 只有在确认死循环保护、最大重试和任务幂等后启用。
- 不同队列分离：`session-drain`、`reports`、`outbox`，避免报告阻塞消息处理。

## 15.5 发布与回滚

1. CI：格式/静态类型、单测、集成测试、依赖漏洞扫描、容器扫描、LLM 离线评测；
2. 构建不可变镜像，生成 SBOM，记录 Git Commit 和依赖锁 Hash；
3. Staging 运行 Alembic Migration、契约测试、E2E 和故障注入；
4. 生产发布前备份数据库并验证恢复点；
5. Schema 采用 Expand → Migrate → Contract，兼容旧/新 API Worker 交替版本；
6. Prompt/模板单独发布和回退；
7. 数据库迁移默认采用前向修复，禁止简单回滚破坏已写数据；
8. 生产发布后观察错误率、队列延迟、模型耗时、消息失败和租户异常。

## 15.6 备份恢复目标

RPO/RTO 必须由医院 IT 和业务负责人确认。建议试点至少：每日全量备份、WAL/PITR（由数据库平台支持时）、备份加密、备份跨存储域、每季度/每次大版本进行恢复演练。只验证“备份任务成功”不等于恢复可用。

---

# 16. 可观测性与性能设计

## 16.1 必须监控的指标

| 类别 | 指标 |
|---|---|
| API | RPS、P50/P95/P99、4xx/5xx、认证失败、限流数 |
| 消息 | 入库耗时、队列等待时长、Message 状态分布、Session 积压长度 |
| Worker | drain 次数、租约获取失败、fencing token 失效、处理耗时、重试数、死信数 |
| LLM | Provider 成功率、超时、429、Token、费用估算、首字节/总耗时、Schema 失败率 |
| Agent 质量 | 意图分类分布、低置信比例、字段缺失率、来源区间无效率、人工纠正率 |
| 业务质量 | 需求确认率、制度待核验数、冲突数、报告失败数、待跟进数量 |
| SSE | 活跃连接、重连数、补拉事件数、reset_required 次数 |
| DB | 连接池使用率、慢 SQL、锁等待、deadlock、磁盘、复制延迟、备份状态 |
| 安全 | 跨租户拒绝、DLP 命中、敏感拦截、越权尝试、权限变更 |

## 16.2 Trace 与日志关联

请求和任务统一传递 `request_id`、`tenant_id`（可哈希/受控记录）、`session_id`、`message_id`、`analysis_id`、`task_id`、`report_id`。日志采用白名单字段；禁止自动将 Pydantic Request/LLM Request 全量 dump 到日志。

## 16.3 性能目标与容量假设

沿用 PRD 建议目标，但测试前必须冻结负载模型：

| 指标 | 目标 | 计量边界 |
|---|---:|---|
| 消息接收 API P95 | ≤500ms（建议值） | 不包括 LLM，只包含鉴权/DLP/事务提交 |
| 普通 Agent 处理 P95 | ≤8 秒（PRD 建议） | 从 accepted 到 agent completed，单独报告排队时间与模型耗时 |
| 报告生成 P95 | ≤30 秒（PRD 建议） | 固定规模快照；超时任务仍可查询 |
| 消息持久化 | 2 秒内（PRD 建议上限） | Message + Job + Outbox 同事务提交 |
| 并发活跃 Session | 初期 100 | 不等于 100 个同时 LLM 请求；按 Provider QPS/TPM 配额限制 |
| 三栏联动 | 核心路径 100% | Playwright E2E |
| 会话恢复一致性 | 100% | 刷新/断网/Worker 重启/重新登录测试 |

**容量计算原则：** Worker 并发由 `provider_qps_limit`、平均模型时长、输入 Token、数据库连接数和队列等待目标计算。不要简单通过增加 Celery concurrency 解决模型瓶颈。报告队列与消息队列隔离。

## 16.4 稳定性保障

- PostgreSQL 唯一事实源；
- Transactional Outbox 保证提交后可投递；
- Celery 至少一次处理 + 业务幂等；
- Session sequence + Lease + fencing token 保证同 Session 有序；
- Requirement version/expected_version 防止覆盖；
- session_events 持久化支持 SSE 恢复；
- LLM 失败不丢消息、不改变既有需求；
- 备份和恢复演练保证可恢复。

---

# 17. 测试策略与 PRD 验收追踪

## 17.1 测试分层

| 测试类型 | 范围 | 工具/方式 |
|---|---|---|
| Unit | 状态机、权限、Normalizer、Field Catalog、Question Planner、Conflict Rule | pytest 参数化 |
| Repository | 唯一约束、组合 FK、RLS、事务隔离、快照一致性 | 临时 PostgreSQL/Testcontainers |
| API Contract | Pydantic Schema、HTTP 错误码、Idempotency、权限 | pytest + OpenAPI Contract |
| Worker | 重复投递、重试、租约过期、fencing、任务崩溃恢复 | Celery Eager 不足以替代真实 Broker 集成测试 |
| LLM Eval | 多意图、字段、来源区间、风险、静默控制、结构化输出 | 冻结标注集 |
| E2E | 本地验证台：需求卡、只读详情、冲突、报告、完整历史、SSE 补拉 | Playwright |
| Security | 多租户/多角色、DLP、Prompt Injection、RLS、导出 | 安全测试矩阵/渗透测试 |
| Performance | 100 活跃 Session、队列积压、模型限流、DB 锁 | Locust/k6 + Mock Provider |
| Resilience | Redis 停机、Worker kill、PG failover、SSE reconnect、备份恢复 | 故障注入和演练 |

## 17.2 P0 端到端验收用例

| ID | 场景 | 预期结果 |
|---|---|---|
| AC-001 | “我们想做一个医院排班系统” | 开放式首问；不弹出 17 个问题长问卷 |
| AC-002 | 讨论班次时补充调班流程 | 同一消息抽取多个维度，保存来源和需求关联 |
| AC-003 | 用户要求先聊夜班、报表延后 | 问题计划重排，报表节点 DEFERRED |
| AC-004 | “我想想，你先听着” | Session LISTENING，不自动生成追问 |
| AC-005 | 静默状态连续发三条消息 | 三条消息均解析并更新面板，中间没有 Agent 追问 |
| AC-006 | 一条消息同时暂停、改需求和延后 | 三个动作都执行；消息序列只处理一次 |
| AC-007 | 夜班人数 2 改 3 | 新版本有前值/新值/来源/时间；历史不可变 |
| AC-008 | “尽量不连续上夜班” | 标记软偏好或未判断，不擅自成为硬制度 |
| AC-009 | 用户确认一条业务规则但未提供正式制度 | status=CONFIRMED，authority_status 仍为 TO_VERIFY |
| AC-010 | 同范围最低人数 2 与 3 | 建冲突并保留双方版本/证据，不自动选择 |
| AC-011 | 通过对话修正字段 | 生成新需求版本，原消息不变 |
| AC-012 | 用户点击需求卡 | 打开只读需求详情；证据可定位原始对话消息 |
| AC-013 | 生成阶段报告后再新增需求 | 旧报告内容/Hash 不变，新报告版本增加 |
| AC-014 | 不同租户/科室用户查询 | 访问拒绝；DB RLS 和服务层都验证 |
| AC-015 | 患者姓名/病历号输入 | 在持久化和模型调用前拦截/脱敏；普通报告、日志无原文 |
| AC-016 | Worker 同时收到同 Session 两个消息唤醒任务 | 只按 seq 顺序处理，不能并发修改 |
| AC-017 | 同一 Celery 任务重复投递 | 业务变更只落库一次 |
| AC-018 | Worker 处理时崩溃并租约过期 | 新 Worker 获取更高 fencing_token；旧结果不能提交 |
| AC-019 | Redis Pub/Sub 丢事件 | SSE 重连从 session_events 补拉，不丢最终状态 |
| AC-020 | LLM 超时 | 消息已保存，任务状态可查询/重试，需求不损坏 |

## 17.3 PRD 指标验收

| PRD 指标 | 目标 | 技术证据 |
|---|---:|---|
| 需求状态可追溯率 | 100% | Requirement 当前状态 + Version + Evidence + 更新时间 |
| 已确认需求证据覆盖率 | 100% | Confirmation 必须引用具体版本和用户身份 |
| 严重错误确认 | 0 | 领域服务确认门禁 + 全量审计抽查 |
| 关键意图路由准确率 | ≥95%（试点目标） | 冻结标注集 Multi-label 评测 |
| 关键字段抽取 F1 | ≥90%（试点目标） | 关键字段级 Precision/Recall/F1 |
| 已知高危冲突漏检 | 0 | 高危规则测试集全量通过，语义候选人工复核 |
| 本地验证台核心路径（非生产验收） | 100% | Playwright E2E 本地核心路径 |
| 会话恢复一致性 | 100% | Session/Message/Requirement/Evidence/Report 对账 |

---

# 18. 实施拆分与交付计划

按 PRD 阶段 0–4 组织，不用固定周数冒充项目估算。每阶段具备可演示成果和验收负责人。

| 阶段 | 子任务 | 关键产出 | 完成门禁 |
|---|---|---|---|
| 0：业务冻结 | 试点科室、组织/班次词典、角色权限、制度核验人、数据分类、模型地域、留存策略、并发目标 | 领域字典 V1、模板 V1、权限矩阵、数据治理决议 | 业务负责人/信息科/安全负责人确认 |
| 1：工程骨架 | FastAPI/SQLAlchemy/Alembic/Celery、PostgreSQL、Redis、CI/CD、日志 | 可启动项目骨架、迁移、健康检查 | CI 和空流程测试通过 |
| 2：领域核心 | Session/Message/Requirement/Version/Evidence/StateMachine/RBAC/RLS | 领域服务和核心 DB | 不依赖 LLM 的状态机/事务测试通过 |
| 3：Agent 解析 | Provider Adapter、Prompt、AnalysisProposal、Normalizer、QuestionPlanner、Conflict Rules | 多轮需求抽取 Demo | 固定评测集达到首轮目标，无自动确认 |
| 4：可靠任务 | Outbox、Session Drain、Lease/Fencing、重试、SSE Replay | 串行消息处理和断线恢复 | 重复投递/乱序/崩溃注入测试通过 |
| 5：本地验证台 | 三栏 UI、需求卡、只读详情、冲突/报告、完整历史 | 本地可操作验证台 | 本地 E2E 通过；生产以 HTTP 验收 |
| 6：报告/安全 | Snapshot Builder、Markdown、DLP、审计、导出权限 | 可追溯报告和安全控制 | 报告快照、敏感数据和 RBAC 测试通过 |
| 7：试点上线 | 部署、数据迁移、压测、恢复演练、用户培训 | 上线手册、评估报告、风险闭环 | 医院试点验收和变更审批 |

## 18.1 建议开发顺序

先实现纯确定性领域能力，再接模型，避免 UI 和 Agent 在无数据规则下并行快速堆积：

1. 固化枚举、状态机、证据规则、权限矩阵和 Field Catalog；
2. 完成 Alembic 表结构、组合外键、唯一约束、RLS；
3. 写 Session/Requirement/Question/Conflict 纯领域逻辑和单测；
4. 完成 Message/Outbox/Worker Lease/顺序消费；
5. 接 Provider Adapter、Pydantic Schema 和离线 LLM 评测；
6. 完成 REST API 和 SSE Replay；
7. 开发本地验证台（非生产）：需求卡、只读详情、冲突/报告、完整历史；
8. 做报告快照、审计、DLP、运维和备份恢复；
9. 进行试点评估和优化。

---

# 19. 风险、阶段 0 决策和上线检查表

## 19.1 必须关闭的业务决策

| 决策 | 责任人 | 未决时的安全默认值 |
|---|---|---|
| 首个试点科室/岗位/排班单元 | 项目发起人 + 业务负责人 | 只使用单一试点模板，不声称覆盖全院 |
| 班次/人员/资质/组织字典及别名 | 医院业务专家 | 未知词保留原值并待澄清 |
| 制度核验角色及授权范围 | 护理部/医务部/人事合规 | 不授予制度核验权限，保持 TO_VERIFY |
| 是否接触真实员工数据 | 业务负责人 + 信息安全 | 先用匿名/脱敏样本 |
| 模型能否访问外部 API、部署区域和数据保留 | 信息科 + 信息安全 | 不发送真实敏感数据到未经批准的外部模型 |
| SSO/OIDC/SAML 能力 | 医院信息科 | 不允许公开匿名写入；本地账号仅试点例外 |
| 数据留存、删除、备份及导出期限 | 医院数据管理/法务 | 不自行设定统一法律期限；试点数据按书面策略 |
| 报告是否需要上传制度文件 | 产品 + 业务负责人 | 仅支持来源说明/引用信息，不擅自接受未授权文档 |
| 并发、响应时间和可用性 | 技术负责人 + 部署方 | 使用 100 活跃 Session 作为压测起点，不承诺未测容量 |

## 19.2 上线前技术检查表

- [ ] Python/Node/基础镜像版本固定；`uv.lock`、`package-lock`、容器 Digest 已提交。
- [ ] Alembic 最新迁移可在空库和上一版本库执行。
- [ ] 应用 DB 账号非 Owner/Superuser/BYPASSRLS。
- [ ] 所有租户业务表的 RLS、组合外键和越权测试通过。
- [ ] DLP 在 API 入库前执行，日志和 LLM 请求无敏感原文。
- [ ] 同一 Session 消息顺序、幂等、租约和 fencing 测试通过。
- [ ] Message 失败重试/跳过/队列阻塞行为通过 E2E。
- [ ] 确认接口绑定 `expected_version` 和授权角色。
- [ ] 制度核验接口具有独立角色/范围控制。
- [ ] REPORT Snapshot 和 Content Hash 测试通过。
- [ ] SSE `Last-Event-ID` 补拉、权限撤销、重连测试通过。
- [ ] 所有 Prompt、模型版本、Schema 版本可追踪。
- [ ] LLM 冻结评测集达到目标；高危错误样本全量通过。
- [ ] PostgreSQL 备份恢复演练完成并记录 RPO/RTO。
- [ ] 监控/告警、日志脱敏、故障值班和回滚流程已验证。

## 19.3 关键剩余风险

1. **医院差异：** 组织颗粒度、班次编码和制度适用范围必须由试点医院提供，通用模板不能代替业务规则。
2. **模型漂移：** Provider 或 Prompt 更新可能改变解析结果，必须持续评测和版本留痕。
3. **敏感数据漏检：** DLP 不能保证 100% 识别，必须通过输入告知、业务最小化、模型出口审查和人工抽查多层控制。
4. **需求冲突：** 语义冲突不可能完全自动化，系统只提供证据和澄清，裁决属于医院责任角色。
5. **SSE 连接：** SSE 是通知通道，不是业务状态源；网络断开必须依赖 REST 快照和 event replay 恢复。

---

# 20. 技术方案结论

V2.0 采用 Python 3.14.x + FastAPI 0.163.x + Pydantic 2.14.x + SQLAlchemy 2.1.x + Psycopg 3 + PostgreSQL 18.7 + Redis 8.2 Extended/7.4 Extended + Celery 5.7 + React/TypeScript。系统采用模块化单体，API 与 Worker 分开运行；PostgreSQL 保存全部业务事实，Redis 仅做任务/通知/缓存。

Agent 以“结构化理解提案 + 确定性领域服务”运行。LLM 负责多意图识别、字段抽取、模糊/风险候选和自然语言表达；服务端负责权限、确认、制度核验、状态转换、冲突生效、消息排序和报告事实。任何 AI 置信度都不能替代用户确认或授权制度核验。

本次 Review 的关键工程闭环是：**DLP 前置 → Message/Outbox 同事务 → Session 顺序 drain → Analysis Schema 校验 → Domain Command 校验 → Requirement Version/Evidence 原子提交 → SessionEvent 持久化 → SSE 通知/补拉 → Snapshot 报告。**

这套设计满足 PRD 的 MVP 范围，并对后续医院模板扩展、多角色协作、制度文件、报告导出和系统只读集成保留扩展点。进入开发前必须关闭阶段 0 的试点范围、制度责任人、真实数据策略、模型部署区域、身份认证和数据留存决策。

---

# 附录 A：建议依赖锁定范围

> 以下是版本系列建议，不代表可以跳过依赖锁定。构建时通过 CI 验证兼容并固定补丁版本。

```text
Python                  3.14.x
FastAPI                 0.163.x
Uvicorn                 当前兼容稳定版
Pydantic                2.14.x
SQLAlchemy              2.1.x
psycopg                 3.x
Alembic                 当前兼容稳定版
Celery                  5.7.x
redis-py                与 Celery 5.7 兼容版本（固定 6.4+ 并验 Redis 8.2/7.4）
Redis Server            8.2.x Extended / 7.4.x Extended
HTTPX                   当前兼容稳定版
structlog               当前兼容稳定版
opentelemetry-api       当前兼容稳定版
opentelemetry-sdk       当前兼容稳定版
pytest                  当前兼容稳定版
Ruff                    当前兼容稳定版
Pyright 或 mypy         当前兼容稳定版
React                   当前稳定版
TypeScript              当前稳定版
Vite                    当前稳定版
TanStack Query          当前稳定版
Zustand                 当前稳定版
Ant Design              单一 UI 组件库版本
Playwright              当前稳定版
```

## A.1 Python 项目依赖分组建议

`pyproject.toml` 使用分组：`api`、`worker`、`llm`、`observability`、`dev`、`test`。避免 API 镜像安装不需要的 notebook、模型训练和数据分析包。生产只安装运行时依赖；测试/评测依赖单独安装。

## A.2 构建要求

- 使用 `uv sync --frozen` 或等效锁文件安装；
- 依赖升级通过 PR 审查和完整测试；
- 生成 SBOM 并进行 CVE 扫描；
- 固定基础镜像 Digest；
- 不使用运行时 `pip install -U`。

---

# 附录 B：建议模板和字段配置示例

```yaml
template_code: hospital_roster_general
template_version: 1.0.0
dimensions:
  - dimension_code: STAFFING_COVERAGE
    display_name: 人员配置/覆盖需求
    priority: 90
    questions:
      - question_id: staffing.minimum_coverage
        goal: 明确不同排班单元、班次和岗位的最低覆盖人数
        expected_fields:
          - org_unit_scope
          - shift_code
          - role_code
          - minimum_staff
          - target_staff
        preconditions:
          - ORGANIZATION_UNIT_KNOWN
        dependencies:
          - organization.unit_scope
          - schedule.shift_catalog
        completion_criteria:
          required_fields: [org_unit_scope, shift_code, role_code]
          confirm_fields: [minimum_staff, target_staff]
        sensitivity_level: NORMAL
        follow_up_triggers:
          - scope_ambiguous
          - minimum_staff_source_missing
        default_question: 不同病区的夜班最低需要安排多少人？这个人数是必须满足的制度要求，还是尽量满足的配置目标？
```

模板节点定义不包含 `node_status`；运行时状态写入 `session_question_nodes`。

字段目录示例：

```yaml
field_code: minimum_staff
value_type: INTEGER
allowed_units: [PERSON_PER_SHIFT, PERSON_PER_TIME_SLOT]
required_scope: [org_unit_scope, shift_code, role_code]
allow_null: true
requires_user_confirmation: true
requires_authority_verification: true
normalizers: [integer_parser, unit_mapper, org_dictionary]
```

---

# 附录 C：参考资料（技术核对）

以下为 2026-11-28 评审时核对的官方文档，具体依赖以项目锁定版本文档为准。

1. [Python Developer Guide — Status of Python versions](https://devguide.python.org/versions/)：Python 各分支维护状态和支持周期。
2. [Python 3.14.10 Release](https://www.python.org/downloads/release/python-31410/)：Python 3.14 补丁发布信息。
3. [FastAPI Release Notes](https://fastapi.tiangolo.com/release-notes/)：截至评审日的稳定版本记录（0.163.1）；[Concurrency and async/await](https://fastapi.tiangolo.com/async/)：普通 `def` 路由由线程池运行；同步阻塞操作与 `async def` 的边界。
4. [Pydantic — Strict Mode](https://pydantic.dev/docs/validation/latest/concepts/strict_mode/)：严格校验与类型强制转换行为；截至评审日的最新补丁为 2.14.4。
5. [SQLAlchemy Downloads/Release Status](https://www.sqlalchemy.org/download.html)：2.1 为当前正式系列（评审日最新 2.1.9）；[Session Basics](https://docs.sqlalchemy.org/en/21/orm/session_basics.html)：Session/AsyncSession 为状态化事务对象，不可在并发任务间共享。
6. [Celery 5.7 — What’s New](https://docs.celeryq.dev/en/latest/history/whatsnew-5.7.html)：Celery 5.7 的 Python 支持版本和依赖变化。
7. [Celery 5.7 — Tasks](https://docs.celeryq.dev/en/stable/userguide/tasks.html)：late ack 可能发生重复执行，任务必须设计为幂等。
8. [PostgreSQL Versioning Policy](https://www.postgresql.org/support/versioning/)：PostgreSQL 19.0 于 2026-11-19 正式发布；[PostgreSQL 18.7 Release Notes](https://www.postgresql.org/docs/18/release-18-7.html)：18.7 补丁发布与升级注意事项。
9. [PostgreSQL Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)：RLS 默认行为、表 Owner 例外和策略规则。
10. [Psycopg 3](https://www.psycopg.org/)：Python/PostgreSQL 版本支持范围及 Psycopg 3 特性。
11. [Redis Open Source Version Management](https://redis.io/docs/latest/operate/oss_and_stack/install/version-mgmt/)：Redis 8.2 与 7.4 属于 Extended release 分支。

---

**文档结束。**
