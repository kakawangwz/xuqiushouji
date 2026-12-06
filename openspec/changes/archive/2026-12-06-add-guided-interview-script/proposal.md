# Proposal: 有序访谈脚本与混合推进

## Why

当前 `hospital_roster_general@1.0.1` 只有 17 个维度、20 个高层问题，无法覆盖《医院医生、护士排班系统需求访谈手册（最终版）》中约 200 条访谈要点；同时问题节点只能靠 `expected_fields` 覆盖完成，流程复盘、职责划分、特殊科室差异等开放式问题即使被用户完整回答，也会因抽不到目录字段而被重复追问最多 2 次。医院调研需要一条按手册顺序推进、能自然翻页、又能保留结构化字段校验的访谈脚本。

## What Changes

- 新增模板版本 `hospital_roster_general@2.0.0`：按手册第 4.1 节推荐顺序提炼为 11 个阶段、约 60 个主问题，仍映射到既有 17 个维度，作为**单一通用脚本**。
- 模板问题新增可选字段 `completion_mode`（`FIELDS` | `ANSWER`，默认 `FIELDS`）：
  - `FIELDS`：沿用现有行为，`required_fields` ⊆ `expected_fields`，按字段覆盖完成并定向追问缺失字段。
  - `ANSWER`：开放式问题，用户给出实质回答后节点直接置为 `ENOUGH_INFO`；字段抽取仍作为附加记录，不阻塞翻页。
- `QuestionPlanner` / `QuestionPlanService` / `AgentOrchestrator` 支持混合推进；回答驱动的推进只发生在当前 `ASKED` 节点为 `ANSWER` 模式时，`FIELDS` 节点行为不变。
- 新增模板加载/物化校验：问题 ID 唯一、`required_fields` 非空且为 `expected_fields` 子集、字段属于该问题维度且存在于 Field Catalog、`completion_mode` 合法。
- 更新种子、CI 与文档到 `2.0.0`；把硬编码 `1.0.1` 的测试改为校验“最新 PUBLISHED 模板”。

**新增需求标注**：本 change 新增“有序访谈脚本”与“回答驱动推进”两类行为，分别对应模板能力与 `question-planning` 能力的增量；其余为既有 FR-023~FR-027 的延续。

## Capabilities

### New Capabilities

- `interview-script`：有序访谈脚本的编写、校验、版本发布与种子选择；定义阶段/问题顺序、问题字段、`completion_mode` 和模板校验规则。

### Modified Capabilities

- `question-planning`：`Required and expected fields are distinct`、`Missing fields drive targeted follow-up`、`Follow-up cap and partial advancement` 三条要求收窄为仅适用于 `FIELDS` 模式；新增 `ANSWER` 模式的回答驱动完成、顺序推进与部分信息记录。

## Impact

- 模板与数据：新增 `templates/question_templates/hospital_roster_general/2.0.0.json`；`question_template_versions` 新增一行 PUBLISHED 记录，不改表结构。
- 代码：`domain/question_plan/planner.py`、`application/services/question_plan_service.py`、`application/services/agent_orchestrator.py`；新增模板校验函数。
- 测试：模板校验、问题计划服务、规划器顺序、orchestrator 回答推进、会话级集成、种子/最新版本契约测试。
- 运维：`README.md`、`.github/workflows/ci.yml` 的种子版本；无需数据库迁移、无新增运行时依赖。
- 契约：REST/SSE 不变；分析/回复 Prompt 不变，无需冻结评测集回归。
- 兼容性：`1.0.0` / `1.0.1` 模板与既有会话保持可读；旧节点默认按 `FIELDS` 模式解释。

## Non-goals

- 不做角色/科室分模板，不做会话创建时的模板选择 UI；医生、护士、专科段落仍在一份通用脚本中，由用户跳过不适用项。
- 不做会话创建后助手自动开场消息；首问仍在用户发送第一条消息后提出，问题计划面板继续展示下一问。
- 不扩展 17 个维度或 56 个字段目录；门诊号源、手术间、护理级别等无法映射的细节不进入结构化台账。
- 不新增“访谈回答”持久化模型，不改造报告结构；开放题细节保留在消息记录与问题计划部分字段中。
- 不改 Prompt 版本，不改 REST/SSE 契约，不改数据库结构，不新增依赖。
