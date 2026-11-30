# Research: 医院排班需求收集 Agent MVP

**Feature**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md) | **Date**: 2026-11-29

**Sources**:
- [PRD V2.0](../../docs/医院排班系统需求收集Agent_PRD_V2.0.md)
- [技术方案 V2.0](../../docs/医院排班系统需求收集Agent_技术方案_V2.0.md)
- [项目宪章 v1.0.1](../../.specify/memory/constitution.md)
- [2026-11-29 澄清记录](./spec.md#clarifications)

本阶段不引入新的外部技术调研；技术方案 V2.0 已给出可执行的架构、版本基线与取舍。以下记录“最终决策 / 理由 / 被拒替代方案”，供 tasks 与实现阶段引用。

---

## D-01 架构：模块化单体 + 独立 API/Worker + PostgreSQL 唯一事实源

- **Decision**: 后端为一个模块化单体代码库，API 与 Agent/Report Worker 作为独立进程运行，共享同一套领域代码；PostgreSQL 保存全部业务事实、版本、事件、任务与审计；Redis 仅承担 Celery Broker、Pub/Sub 唤醒、短时缓存与限流。
- **Rationale**: 当前团队与负载未证明需要分布式事务；模块边界可在代码层隔离，API/Worker 可独立扩缩容，同时保持事务与状态一致。符合宪章 III、VII。
- **Alternatives considered**: 微服务拆分（跨服务事务、部署与调试成本高，MVP 无收益）；Redis 作为业务主库（缺少关系约束、版本与审计能力）；单体单进程（API 等待 LLM 会拖垮交互，Worker 无法独立扩容）。

## D-02 运行时单元：API、Agent Worker、Report Worker、Outbox Publisher

- **Decision**: 四类进程职责分离：API 负责认证/授权/DLP/写入与查询；Agent Worker 负责单 Session 消息串行处理与 LLM；Report Worker 负责快照与 Markdown；Outbox Publisher 负责可靠投递。
- **Rationale**: 报告生成耗时长，不能阻塞消息处理；Outbox 保证“提交后必投递”，避免业务写入与队列投递不一致。
- **Alternatives considered**: 报告在 API 内同步生成（P95 30s 不可接受）；直接用 Celery 投递业务消息（丢失事务一致性）；单个 Worker 处理全部队列（报告会阻塞对话）。

## D-03 LLM 契约：单次联合解析 `AnalysisProposal` + 严格 Schema + 领域裁决

- **Decision**: 每条用户消息最多做一次核心联合解析（多意图 + 字段抽取 + 歧义/风险候选）；输出仅作为 `AnalysisProposal` 候选，经 Pydantic 严格校验、来源区间校验、Field Catalog 校验后，由 `ActionResolver` 生成 `DomainCommand`，再由领域服务提交。模型不输出可直接执行的命令，不拥有工具。
- **Rationale**: 降低尾延迟、成本与多次调用不一致；把状态、权限、确认与核验留给确定性代码，满足宪章 IV。
- **Alternatives considered**: 自由文本解析（不可校验）；多次串行 LLM 调用（延迟与不一致）；ReAct + 工具调用（无真实执行权限，扩大越权面）；让模型直接生成报告事实（幻觉与版本污染）。

## D-04 消息顺序、幂等与恢复：数据库序号 + Session Drain + Lease/Fencing

- **Decision**: 用户消息在同一事务内分配 `input_seq`（仅 USER）与 `message_order`（全部消息），写 Message/Job/Outbox；Celery 只投递 `drain_session(session_id)` 唤醒；Worker 获取 `session_processing_leases` 租约与递增 `fencing_token`，只处理 `next_process_input_seq` 对应的消息；提交前校验租约与序号。同 Session 串行，不同 Session 并发。重复投递由序号与业务幂等去重。
- **Rationale**: Celery 不保证业务顺序，重试/重投可能乱序；数据库序号是唯一可靠排序源。租约 + fencing 防止旧 Worker 覆盖新结果。
- **Alternatives considered**: 每条消息一个 Celery 任务依赖队列顺序（乱序、重复）；Redis 分布式锁（Redis 丢失后无事实源）；数据库行锁跨 LLM 调用（长事务，连接耗尽）。

## D-05 状态模型：四套生命周期 + Requirement 三套独立属性

- **Decision**: 分别建模 Session 状态、Message/Job 状态、QuestionNode 状态、Requirement 处理状态；`authority_status` 独立于 Requirement `status`；`requirement_type` 也是独立属性。数据库用独立列 + CHECK，UI 与报告不得合并为单一标签。
- **Rationale**: 混用状态会制造“已确认=已核验”等虚假事实，是产品最高风险；宪章 II 将其列为非协商原则。
- **Alternatives considered**: 单一 `status` 字段（无法表达“已确认但待制度核验”）；用 UI 标签代替业务状态（不可审计）；把制度核验并入确认动作（违反授权边界）。

## D-06 Requirement 生命周期与确认：版本绑定、只追加、不自动确认

- **Decision**: `requirements` 是当前投影，`requirement_versions` 只追加；确认记录绑定 `requirement_id + version_no + confirmed_by + method`，同一版本幂等唯一；`expected_version` 不匹配返回 409；`CONFIRMED` 因新信息发生重大变更时转 `TO_CONFIRM`/`CONFLICT`，不得静默保持确认。撤回仅改状态并保留审计与版本。
- **Rationale**: 需求会持续演化，只有版本链 + 确认事件 + 证据能支撑评审与追责；宪章 I、VI。
- **Alternatives considered**: 原地更新需求（历史丢失）；确认最新版本而非具体版本（确认对象漂移）；确认时自动写制度核验（越权）。

## D-07 模板与场景：单一通用模板 + 场景参数

- **Decision**: MVP 只内置一个 `hospital_roster_general` 通用模板，覆盖 17 个需求维度；Session 的 `scenario_type`（`NEW_SYSTEM` / `REPLACE_LEGACY` / `LOCAL_OPTIMIZATION`）只用于收窄初始问题计划与范围，不维护三套模板。Session 创建时绑定模板版本并物化 `session_question_nodes`；模板更新不影响历史 Session。
- **Rationale**: 与 PRD 13.1、技术方案 P0“单一试点模板”一致；避免三套种子数据与测试成本；仍支持不同场景的提问范围。来源：2026-11-29 Clarifications Q1。
- **Alternatives considered**: 三套独立场景模板（范围与维护成本高）；单专科模板（通用性差）；阶段 0 再定模板（阻塞问题规划任务）。

## D-08 证据与制度核验：文本引用、版本绑定、独立授权

- **Decision**: 证据类型保留 `USER_MESSAGE`、`USER_CONFIRMATION`、`AUTHORIZED_DOCUMENT`、`AUTHORIZED_SYSTEM`、`AI_SUGGESTION`；其中 `AUTHORIZED_DOCUMENT` 在本期仅表示制度依据的文本引用（名称/文号/版本/条款/院内链接），不存文件。制度核验使用独立表、独立 API、独立权限，仅 `POLICY_VERIFIER` 在授权范围内可写；用户确认不得改变 `authority_status`。
- **Rationale**: 技术方案开放决策表建议“仅支持来源说明/引用信息，不擅自接受未授权文档”；避免对象存储、病毒扫描、DLP 与文档解析范围。来源：Clarifications Q3。
- **Alternatives considered**: 文件上传 + 对象存储（超出 MVP）；纯文本无来源（证据链不足）；把制度核验并入需求确认（违反角色分离）。

## D-09 冲突检测：确定性规则为主，语义候选为辅

- **Decision**: 规则冲突按 `tenant_id + session_id + dimension_code + field_code + normalized_scope + effective_period` 比较有效版本；可检测数值不一致、班次时间互斥、审批角色冲突、`HARD` vs `SOFT` 等。LLM 只产生 `SEMANTIC_CONFLICT` 候选，进入人工复核，不自动裁决。冲突关系表保存双方版本、冲突前状态与证据。
- **Rationale**: 高影响冲突必须可复现、可解释；语义冲突无法完全自动化，裁决属于医院责任角色。
- **Alternatives considered**: 全量语义检测（漏检/误报不可控）；仅人工发现（高危漏检）；自动选择“更具体范围”（医院继承规则未确认）。

## D-10 报告：不可变快照 + 内容 Hash + 单人生成定稿

- **Decision**: 报告请求记录输入序号屏障 `requested_after_input_seq`；Worker 在 `REPEATABLE READ` 下读取 Session、需求版本、字段、证据、冲突、待跟进与问题计划，以当前 `session.revision` 为 `snapshot_revision`，生成 `snapshot_json`、`snapshot_hash`、`content_md`、`content_hash`；报告类型为 `STAGE`/`FINAL`/`CHANGE`；已生成报告不随后续对话变化。任一有权限用户可生成并定稿，无需多角色会签。
- **Rationale**: 报告是交付物，必须可复现、可追溯、不可被后续对话污染；会签/电子签章不在 MVP。来源：Clarifications Q5。
- **Alternatives considered**: 实时查询生成报告（同一请求两次结果可能不同）；LLM 写报告事实（幻觉）；多角色会签（流程与权限范围扩大）。

## D-11 认证、RBAC 与租户隔离

- **Decision**: 生产优先对接医院 OIDC/SAML；无 IdP 时允许本地账号过渡（强密码、登录限流、会话过期，评估 MFA）。角色至少包括 `BUSINESS_USER`、`UNIT_MANAGER`、`POLICY_VERIFIER`、`PROJECT_EDITOR`、`TENANT_ADMIN`、`PLATFORM_ADMIN`。会话按角色分工访问：业务用户/项目编辑可编辑确认，单元负责人按授权只读/编辑，制度核验人仅核验；不做实时协同。所有 tenant-owned 表启用 RLS + 组合外键，`tenant_id` 只从认证成员关系解析。系统级参考表由 `app_migrator`/受控种子写入，`app_runtime` 只读，变更写 `audit_events`。
- **Rationale**: 医院安全要求与宪章 V；角色分工满足 P0 RBAC 与制度核验，但避免多用户实时协同的复杂度。来源：Clarifications Q2。
- **Alternatives considered**: 创建者独占（制度核验人无法核验）；租户内全员可编辑（越权与冲突风险）；实时多人协同（超出 MVP）；仅应用层过滤（缺少 RLS 纵深防御）。

## D-12 前端数据流：REST 快照 + SSE 失效通知

- **Decision**: TanStack Query 管理 Session/Message/Requirement/Report 等服务端事实；Zustand 只管理选中项、面板展开、输入草稿等临时 UI 状态。SSE 事件只做缓存失效/局部更新提示，前端按 `event_seq` 补拉或重新获取 REST 快照；不把 SSE 当业务状态源。原生 EventSource 优先同源 HttpOnly Cookie；Bearer 场景用 `fetch` + ReadableStream。
- **Rationale**: 断线、丢事件、权限撤销时必须能恢复；避免前端自行推断状态。符合宪章 III。
- **Alternatives considered**: 全量 WebSocket（MVP 只需单向通知）；Redux 统一管理服务端与 UI 状态（边界模糊）；把 SSE payload 当最终状态（无法保证完整与顺序）。

## D-13 数据留存与删除

- **Decision**: 消息正文、需求台账、报告、审计日志的保留期限作为配置项；MVP 默认不自动清理；提供受控删除流程并审计删除请求与执行范围；撤回需求与审计记录不物理删除。来源：Clarifications Q4。
- **Rationale**: 阶段 0 尚未由院方/法务确认具体期限；擅自设定统一期限有合规风险；保留可配置能力与受控删除路径。
- **Alternatives considered**: 默认 24 个月自动清理（期限未经院方确认）；默认 12 个月清理会话（过早丢失证据）；本期不做删除（不符合受控删除要求）。

## D-14 技术栈版本与锁定

- **Decision**: 采用技术方案 1.2 的基线：Python 3.14.x、FastAPI 0.163.x、Pydantic 2.14.x、SQLAlchemy 2.1.x、Psycopg 3、PostgreSQL 18.7（兼容 17.x）、Redis 8.2/7.4 Extended、Celery 5.7.x、React/TypeScript/Vite/Ant Design。所有依赖通过 `uv.lock`、`package-lock.json` 和容器 Digest 固定；生产禁用 `create_all`，结构变更走 Alembic。
- **Rationale**: 版本兼容性已在技术方案中核对；锁定补丁版本避免漂移。宪章“技术栈与实现约束”要求。
- **Alternatives considered**: `latest` 浮动安装（不可复现）；PostgreSQL 19（Psycopg 3 兼容矩阵未列）；异步 SQLAlchemy（团队与事务模型未要求，增加复杂度）。

## D-15 测试与评测门禁

- **Decision**: 领域逻辑先写测试（状态机、冲突、权限、DLP、快照、幂等/顺序）；测试分层为 unit / repository / contract / worker / LLM eval / E2E / security / performance / resilience；冻结脱敏评测集按场景分层，调优与验收样本隔离；发布门禁沿用 SC-004/005/006/003 与核心状态路径 100%。
- **Rationale**: 产品核心风险是“错误被确认”，只有自动化门禁能防止回归；宪章 VIII。
- **Alternatives considered**: 只做端到端测试（定位困难、覆盖率低）；用线上反馈替代冻结评测（不可复现）；Mock 掉 Worker/事务（无法验证顺序与恢复）。

## D-16 关键后台能力：审计、可观测性与备份

- **Decision**: 关键操作追加 `audit_events`（登录、Session、消息 ID/摘要 Hash、纠正、确认、核验、冲突、报告、权限变更、删除）；日志/Trace 使用白名单字段与 `request_id` 关联；监控覆盖 API、消息、Worker/Lease、LLM、Agent 质量、业务质量、SSE、DB 与安全指标；试点至少每日全量备份 + WAL/PITR，按时演练恢复。
- **Rationale**: 医疗场景需要追责与运营可见性；备份“任务成功”不等于可恢复。
- **Alternatives considered**: 只记录应用日志（无法满足审计）；把正文写入 Trace（隐私违规）；只做数据库快照（RPO 不可控）。

---

## Open Decisions（阶段 0，业务/部署确认；不阻塞架构）

| 决策 | 责任人 | 未决时的安全默认值 | 影响 |
|---|---|---|---|
| 首个试点科室/岗位/排班单元 | 项目发起人 + 业务负责人 | 只使用单一通用模板，不声称覆盖全院 | 种子模板与验收样本 |
| 班次/人员/资质/组织字典及别名 | 医院业务专家 | 未知词保留原值并标记待澄清 | 归一化与字段字典 |
| 17 个维度代码与 Field Catalog | 产品 + 业务专家 | 使用 [data-model.md](./data-model.md) 的基线代码；未知字段保留原值并待澄清 | 模板、LLM Schema、评测 |
| 冲突类型/影响等级/跟进状态枚举 | 产品 + 业务专家 | 使用 data-model 基线（`OPEN`/`RESOLVED` 等） | 领域规则与 UI |
| 制度核验角色及授权范围 | 护理部/医务部/人事合规 | 不授予核验权限，保持 `TO_VERIFY` | 制度核验验收 |
| 是否接触真实员工数据 | 业务负责人 + 信息安全 | 先用匿名/脱敏样本 | 测试数据与上线 |
| 模型端点、部署区域与数据保留 | 信息科 + 信息安全 | 只使用院方批准端点，不发送真实敏感数据 | Provider 配置 |
| OIDC/SAML 能力 | 医院信息科 | 本地账号仅试点过渡，禁止匿名写入 | 认证实现 |
| 数据留存/删除/备份期限 | 医院数据管理/法务 | 可配置、默认不自动清理，按书面策略执行 | 运维与合规 |
| RPO/RTO | 医院 IT + 业务负责人 | 每日全量 + WAL/PITR，试点基线 | 备份与恢复 |
| Node.js 具体版本 | 技术负责人 | 当前 Active LTS，锁定到具体补丁版本 | 前端构建 |

## NEEDS CLARIFICATION 状态

**已全部关闭**：
- 场景模板策略 → D-07（Clarifications Q1）
- 会话访问与修改权限 → D-11（Clarifications Q2）
- 制度依据录入方式 → D-08（Clarifications Q3）
- 数据留存/删除策略 → D-13（Clarifications Q4）
- 最终报告定稿方式 → D-10（Clarifications Q5）

**未决项**均为阶段 0 业务/部署参数，已给出安全默认值，不影响 `tasks.md` 拆分与实现顺序。
