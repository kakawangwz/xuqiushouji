# Design: 有序访谈脚本与混合推进

## Context

参见 `proposal.md`。当前实现的关键约束：

- 模板 `hospital_roster_general@1.0.1` 有 17 个维度、20 个问题，会话创建时按 `dimensions[].questions[]` 物化为 `session_question_nodes`。
- `QuestionPlanner` 每轮只选一个主问题：先选 `ASKED` 节点，再按 `priority`、`coverage gap`、`critical field count` 排序；`depends_on` 未完成会阻塞节点。
- 节点完成条件只有字段覆盖（`expected_fields` 全部覆盖）或追问上限（2 次后强制 `ENOUGH_INFO`）。
- 助手回复由 LLM 基于计划主问题自然改写；问题计划 API 已返回 `next_question_text`。
- 17 个维度与 Field Catalog V1.0 的 56 个字段是冻结基线；本次不扩展。
- 宪章要求：领域逻辑测试先行；Prompt/模板版本化；不新增运行时依赖；不改 REST/SSE 契约；不新增数据库结构。

## Goals / Non-Goals

**Goals:**

- 用一份按手册顺序编排的 11 阶段 / 60 题脚本替代 20 题高层模板。
- 在不改数据库、Prompt、REST/SSE 的前提下，让开放题回答后自然翻页，结构化题继续按字段覆盖和定向追问。
- 模板可校验、可回滚；旧会话保持原模板版本可读。
- 优先选择规则保持确定性，不引入新的规划器模式或额外模型调用。

**Non-Goals:**

- 不做角色/科室分模板、会话创建时的模板选择、助手自动开场消息。
- 不扩展 17 维/56 字段，不新增访谈回答持久化模型，不改造报告结构。
- 不改变 FIELDS 问题的既有字段覆盖、追问上限、跳过/延后语义。
- 不新增 Prompt 版本，不触发评测门禁。

## Decisions

### D1. 模板布局：复用 `dimensions` 作为有序阶段分组

**选择**：`2.0.0.json` 继续使用现有 `dimensions[].questions[]` 结构，但把每个 `dimensions` 条目当作一个**阶段/小节分组**：`label_zh` 写阶段名（如“2.1 职责与决策”），`dimension_code` 写该组问题所属的既有维度。同一 `dimension_code` 可以在多个分组中重复出现。

**理由**：

- `materialize()` 按数组顺序遍历并递增 `position`，文件顺序天然成为节点顺序，无需新增模板 schema。
- 回滚时旧代码仍能物化 2.0.0 模板（只是忽略 `completion_mode`，全部按 FIELDS 处理），不会出现“零节点”故障。
- 分组标签让文件按访谈阶段可读；实际提问顺序由 `priority` 保证。
- `/templates` 返回的 dimension 列表按首次出现去重，避免阶段分组导致重复维度代码。

**已考虑并放弃**：

- 新增顶层 `phases` / `script` 扁平数组：文件更直观，但需要改 `materialize()`、模板摘要 API 和回滚兼容，收益不足以抵消复杂度。
- 按 17 个维度分组：文件顺序无法表达跨维度的访谈阶段。
- 长 `depends_on` 链：跳过/延后任一前置节点会阻塞后续，不适合可跳过的访谈脚本。

### D2. `completion_mode` 存入节点 JSON，不新增数据库列

**选择**：问题级可选字段 `completion_mode`，取值 `FIELDS`（默认）或 `ANSWER`。`materialize()` 把它写入 `SessionQuestionNode.answer_coverage_json`；`QuestionNodeView` 读取时缺省为 `FIELDS`。

**理由**：`answer_coverage_json` 是每节点 JSONB，已有 `text_zh`、`expected_fields` 等运行时信息；无需 Alembic 迁移、无需回填；旧节点自动按 FIELDS 解释。

**已考虑并放弃**：新增数据库列（需要迁移与回填）；独立完成模式表（过度设计）。

### D3. 回答驱动推进使用既有意图，不新增模型输出字段

**选择**：当 `selection_before.main` 是 `ASKED` 的 `ANSWER` 节点时，若本轮 `primary_intent`/`secondary_intents` 同时满足：

- 至少包含 `ADD_REQUIREMENT` 或 `MODIFY_REQUIREMENT`；
- 不包含 `SKIP`、`DEFER`、`LISTEN`、`OFF_TOPIC`、`OUT_OF_SCOPE`、`SENSITIVE_PRIVACY`、`ASK_QUESTION`、`REPORT`、`CLOSE_SESSION`；
- 没有待处理的差异/优先问题（`priority_question is None`）；

则在 `_compose_and_send()` 选下一问之前调用 `QuestionPlanService.mark_answered()`，把该节点置为 `ENOUGH_INFO`，并记录 `partial` / `missing_fields`。

**理由**：不新增 AnalysisProposal schema 字段、不改 Prompt、不触发评测回归；意图分类已有准确率门禁；行为确定、可测试。

**已考虑并放弃**：在 AnalysisProposal 增加 `answered_question_id`（Prompt/Schema 变更 + 评测门禁）；额外调用 LLM 判断“是否回答”（成本、延迟、不确定性）。

### D4. ANSWER 节点不被字段覆盖自动完成

**选择**：

- `update_coverage()` 对 `ANSWER` 节点只更新 `covered_fields`、`missing_fields`、`partial`，不因 `expected_fields` 覆盖而置 `ENOUGH_INFO`。
- `QuestionPlanner.select_next()` 对 `ASKED` 的 `ANSWER` 节点返回空 `missing_fields`、`is_follow_up=false`，使回复重新提出主问题，而不是追问字段。
- 问题计划 API / 报告仍从 coverage JSON 读取缺失字段，部分信息可见。

**理由**：脚本靠后的开放题可能共享前面的字段；若沿用“覆盖即完成”，它会在轮到之前被跳过。区分完成模式后，开放题按脚本顺序提出，结构化题仍可被前文答案提前满足并跳过。

**已考虑并放弃**：让 ANSWER 节点也按字段覆盖完成（失去混合推进意义）；把缺失字段清空（丢失报告中的部分信息）。

### D5. 模板校验放在 domain 纯函数，种子和物化都调用

**选择**：新增 `domain/question_plan/template.py::validate_template_content(content)`，校验：

- `question_id` 非空且唯一；
- `dimension_code` 属于 `DimensionCode`；
- `completion_mode` ∈ {`FIELDS`, `ANSWER`}；
- `expected_fields` 非空；`required_fields` 非空且为 `expected_fields` 子集；
- 每个字段在 Field Catalog 中存在，且其维度等于问题的 `dimension_code`；
- `depends_on` 引用的 ID 存在；
- `priority` 为整数。

`seed._seed_template()` 在写入前调用；`QuestionPlanService.materialize()` 在创建节点前调用，防止数据库中的坏模板生成半套节点。

**理由**：模板是 Git 管理的数据文件，错误应在发布/会话创建时立即失败，而不是运行时才暴露；`question-planning` 规格已要求“模板不满足条件时被拒绝”。

**已考虑并放弃**：只在测试中校验（生产坏模板仍可发布）；在数据库约束中表达（JSONB 内容约束复杂，且无法引用 Field Catalog）。

### D6. 顺序由大间隔 `priority` 保证，不使用依赖链

**选择**：60 个问题按文件顺序分配 `priority = 1000, 990, 980, ..., 410`（步长 10）。`depends_on` 全部为空（除非未来有真正的语义前置条件）。

**理由**：规划器评分中非优先级部分最大约 `coverage_gap(40) + critical_fields(15) = 55`；10 点优先级差在权重 10 下等于 100 分，足以压过覆盖度差异。跳过/延后节点被排除后，自然选择下一高优先级节点，不会被依赖链阻塞。问答完成或字段覆盖造成的跳过仍然允许，因为那表示信息已经得到。

**已考虑并放弃**：新增严格队列模式（改规划器状态机，超出必要范围）；用 `position` 排序（只作为同分时的微弱惩罚，不能压过覆盖度）。

### D7. 种子、CI 与测试改为“最新 PUBLISHED”，并保留旧版本

**选择**：

- CI 依次 seed `1.0.1` 与 `2.0.0`（同一 `template_code`），新会话自动使用 `2.0.0`。
- 断言模板版本的测试改为读取 `latest_template("hospital_roster_general")`，不再硬编码 `1.0.1`。
- 保留 `1.0.1` 模板文件与单元测试；新增 `2.0.0` 模板测试。
- README 种子示例改为 `2.0.0`（或同时列出两个版本）。

**理由**：既有规格要求“新会话使用最新 PUBLISHED”，测试应验证该行为而不是某个固定版本；旧版本仍用于兼容性测试和回滚演练。

## Interview Script (11 phases / 60 questions)

下图是脚本在文件与运行时中的形态：

```
2.0.0.json
  dimensions[]  (有序阶段分组)
    [1] GOAL_SCOPE            "1. 开场与范围"          Q-01-01..04
    [2] ROLES_DECISION        "2.1 职责与决策"         Q-02-01..03
    [3] CURRENT_PROCESS...    "2.2 现状流程复盘"       Q-02-04..05
    ...
         |
         v materialize(position = 文件顺序)
session_question_nodes(priority = 1000, 990, ...)
         |
         v
QuestionPlanner: ASKED -> 否则最高 priority
```

优先级按全表顺序连续递减；表中“模式”列即 `completion_mode`。`required` 为最低回答字段，`expected` 为理想完整字段；ANSWER 题两者仅作记录提示。

### 阶段 1：开场与范围（GOAL_SCOPE，4 题）

| 顺序 | ID | 模式 | 维度 | 问题（text_zh 草案） | required | expected |
|---:|---|---|---|---|---|---|
| 1 | Q-01-01 | ANSWER | GOAL_SCOPE | 这次需求收集最想解决排班中的什么问题？请举一个最近发生的真实例子，说明当时的困难和影响。 | goal_summary | goal_summary, success_criteria |
| 2 | Q-01-02 | ANSWER | GOAL_SCOPE | 这次要把哪些排班业务纳入范围？例如医生门诊出诊、医生病区/急诊值班、手术麻醉、护士病区轮班、特殊科室、医技值班；哪些本期不做，哪些以后再说？ | scope_org_unit | scope_org_unit, goal_summary |
| 3 | Q-01-03 | FIELDS | GOAL_SCOPE | 这次建设覆盖多长时间？一期计划什么时候上线？ | effective_period | effective_period, scope_org_unit |
| 4 | Q-01-04 | ANSWER | GOAL_SCOPE | 一期做到什么程度算成功？请给出可以判断的标准；另外有哪些内容明确不在本期范围？ | success_criteria | success_criteria, goal_summary |

### 阶段 2：职责与现状复盘（ROLES_DECISION + CURRENT_PROCESS_PAIN_POINTS，5 题）

| 顺序 | ID | 模式 | 维度 | 问题（text_zh 草案） | required | expected |
|---:|---|---|---|---|---|---|
| 5 | Q-02-01 | ANSWER | ROLES_DECISION | 医院目前谁统筹医生排班、谁统筹护士排班？医务处、护理部、科主任、护士长、排班员分别承担哪些职责？ | role_code | role_code, decision_actor, approver_role |
| 6 | Q-02-02 | ANSWER | ROLES_DECISION | 是全院统一排班，还是各科室独立排班？排班规则由谁制定、谁审批？科室能否自行调整？ | approver_role | approver_role, role_code |
| 7 | Q-02-03 | ANSWER | ROLES_DECISION | 排班出现争议或人员不足时，由谁作最终决策？升级处理的路径是什么？ | escalation_role | escalation_role, decision_actor |
| 8 | Q-02-04 | ANSWER | CURRENT_PROCESS_PAIN_POINTS | 请以最近一次已经完成的排班为例，从启动、收集需求、初排、审核、发布到发布后调整，完整走一遍。 | current_process_step | current_process_step, pain_point |
| 9 | Q-02-05 | ANSWER | CURRENT_PROCESS_PAIN_POINTS | 现在排班用什么工具？Excel、纸质、现有系统还是微信？最耗时或最容易出错的环节是什么？排班人员是否固定，一个人负责多少科室、多少名人员？ | pain_point | pain_point, current_process_step |

### 阶段 3：组织颗粒度、人员与资质（ORG_UNITS + STAFF_QUALIFICATIONS + AVAILABILITY_LEAVE，6 题）

| 顺序 | ID | 模式 | 维度 | 问题（text_zh 草案） | required | expected |
|---:|---|---|---|---|---|---|
| 10 | Q-03-01 | FIELDS | ORG_UNITS | 请描述要排班的组织单元（院区、科室、病区、护理单元、小组）及其层级关系；排班的最小单元是什么？ | org_unit_name | org_unit_name, org_unit_type, staffing_unit |
| 11 | Q-03-02 | ANSWER | ORG_UNITS | 排班颗粒度是“人—班次”，还是还要具体到“人—岗位—时段—地点—任务”？一个人一天是否可以有多个任务？是否允许跨科室、跨院区排班，需要什么审批？ | staffing_unit | staffing_unit, org_unit_type |
| 12 | Q-03-03 | FIELDS | STAFF_QUALIFICATIONS | 参与排班的人员有哪些岗位、职称、执业范围、院内授权和专科能力？请说明哪些岗位有硬性资质或授权要求，由哪个部门认定和维护。 | required_qualification | required_qualification, position_code, license_requirement |
| 13 | Q-03-04 | ANSWER | STAFF_QUALIFICATIONS | 证书到期、授权暂停、培训未完成时，如何影响排班？新入职、规培、实习、进修、返聘、兼职、派遣人员的排班规则有什么不同？ | license_requirement | license_requirement, required_qualification, position_code |
| 14 | Q-03-05 | FIELDS | AVAILABILITY_LEAVE | 请假、培训、会议、进修等信息在哪里维护？人员最晚什么时候提交？排班前何时截止收集？ | leave_request_deadline | leave_request_deadline, availability_window, leave_rule |
| 15 | Q-03-06 | ANSWER | AVAILABILITY_LEAVE | 哪些人员因休假、培训、会议、进修、体检或其他原因不可排班？这些信息如何进入排班可用性？请假是否先审批再影响排班？ | availability_window | availability_window, leave_rule |

### 阶段 4：班次与人员需求（SCHEDULE_CYCLE_SHIFTS + STAFFING_COVERAGE，7 题）

| 顺序 | ID | 模式 | 维度 | 问题（text_zh 草案） | required | expected |
|---:|---|---|---|---|---|---|
| 16 | Q-04-01 | FIELDS | SCHEDULE_CYCLE_SHIFTS | 排班周期是周、半月、月还是其他周期？是否存在不同科室使用不同周期？ | schedule_cycle | schedule_cycle |
| 17 | Q-04-02 | FIELDS | SCHEDULE_CYCLE_SHIFTS | 目前有哪些班次或任务？请说明每个班次的名称、开始时间、结束时间、是否跨午夜，以及交接班重叠时间。 | shift_code, shift_start_time, shift_end_time | shift_code, shift_start_time, shift_end_time, shift_duration_hours |
| 18 | Q-04-03 | ANSWER | SCHEDULE_CYCLE_SHIFTS | 是固定轮班、周期轮班、弹性排班还是混合模式？是否存在长班、待命/备班、机动班？夜班如何定义，哪些时段算夜班？ | night_shift_definition | night_shift_definition, shift_code, schedule_cycle |
| 19 | Q-04-04 | ANSWER | SCHEDULE_CYCLE_SHIFTS | 一个人同一天是否可以承担多个班次或任务？系统如何判断时间冲突？不同病区或科室是否允许配置自己的班次模板？ | shift_code | shift_code, shift_duration_hours |
| 20 | Q-04-05 | FIELDS | STAFFING_COVERAGE | 每个班次、每个岗位最低需要多少人？目标人数是多少？是否有建议人数或上限人数？ | minimum_staff, required_headcount | minimum_staff, required_headcount |
| 21 | Q-04-06 | ANSWER | STAFFING_COVERAGE | 人数需求依据什么确定？开放床位、实际占床、患者数量、护理级别、手术量、护理工作量，还是其他指标？ | staff_to_patient_ratio | staff_to_patient_ratio, minimum_staff |
| 22 | Q-04-07 | ANSWER | STAFFING_COVERAGE | 患者数量、床位使用率或护理级别变化时，谁决定增减人员？高峰、低峰、周末、节假日是否配置不同？人员不足时哪些岗位必须保障、哪些可以调整、谁批准？ | minimum_staff | minimum_staff, required_headcount |

### 阶段 5：硬约束、公平与偏好（HARD_CONSTRAINTS + SOFT_PREFERENCES_FAIRNESS，6 题）

| 顺序 | ID | 模式 | 维度 | 问题（text_zh 草案） | required | expected |
|---:|---|---|---|---|---|---|
| 23 | Q-05-01 | FIELDS | HARD_CONSTRAINTS | 最大连续工作天数或最大连续班次数是多少？最大连续夜班数是多少？ | max_consecutive_shifts, max_consecutive_nights | max_consecutive_shifts, max_consecutive_nights |
| 24 | Q-05-02 | FIELDS | HARD_CONSTRAINTS | 班次之间至少需要休息多少小时？夜班后休息要求是什么？ | min_rest_hours | min_rest_hours |
| 25 | Q-05-03 | FIELDS | HARD_CONSTRAINTS | 月最大工时是多少？法定休息和节假日规则是什么？这些要求依据哪份制度？ | max_monthly_hours | max_monthly_hours, statutory_rest_rule |
| 26 | Q-05-04 | ANSWER | SOFT_PREFERENCES_FAIRNESS | 夜班、周末和法定节假日如何轮转？是否有每月夜班次数目标、上限或间隔要求？ | night_rotation_rule | night_rotation_rule, fairness_rule |
| 27 | Q-05-05 | ANSWER | SOFT_PREFERENCES_FAIRNESS | 医院如何衡量排班公平？是比较夜班次数、节假日次数、总工时、工作量，还是综合考虑岗位难度？不同岗位是否需要折算工作量？ | fairness_rule | fairness_rule, preference_weight |
| 28 | Q-05-06 | ANSWER | SOFT_PREFERENCES_FAIRNESS | 个人排班偏好如何提交，何时截止？希望休息日期、班次偏好、避免连续夜班等，哪些可以优先考虑？公平性与资质、业务覆盖发生冲突时，优先保证什么？ | preference_weight | preference_weight, fairness_rule |

### 阶段 6：排班流程、审核、权限与通知（SCHEDULING_WORKFLOW + PERMISSIONS_AUDIT_NOTIFICATIONS，4 题）

| 顺序 | ID | 模式 | 维度 | 问题（text_zh 草案） | required | expected |
|---:|---|---|---|---|---|---|
| 29 | Q-06-01 | ANSWER | SCHEDULING_WORKFLOW | 排班表由谁初排、复核、审批和发布？审核重点是人员资格、人数、工时、休息，还是岗位组合？是否有不同层级的排班视图？ | schedule_generation_step | schedule_generation_step, approval_step |
| 30 | Q-06-02 | FIELDS | SCHEDULING_WORKFLOW | 排班通常提前多久发布？发布截止时间是什么时候？发布后是否冻结，冻结期内变更如何申请和审批？ | publish_deadline | publish_deadline, approval_step |
| 31 | Q-06-03 | ANSWER | PERMISSIONS_AUDIT_NOTIFICATIONS | 医务处、护理部、科主任、护士长、普通员工、人事和信息科分别能查看、修改哪些排班？是否需要按院区、科室和人员范围隔离数据？ | permission_rule | permission_rule, audit_requirement |
| 32 | Q-06-04 | ANSWER | PERMISSIONS_AUDIT_NOTIFICATIONS | 需要哪些操作审计、敏感字段脱敏、导出审批和日志留存？排班和变更通过什么渠道通知，是否需要人员确认收到？ | audit_requirement | audit_requirement, notification_channel, permission_rule |

### 阶段 7：异常、换班与应急补位（EXCEPTIONS_CHANGES，4 题）

| 顺序 | ID | 模式 | 维度 | 问题（text_zh 草案） | required | expected |
|---:|---|---|---|---|---|---|
| 33 | Q-07-01 | ANSWER | EXCEPTIONS_CHANGES | 最近一次临时请假或突发缺勤是什么情况？从发现到完成补位，具体经过了哪些步骤？ | urgent_change_rule | urgent_change_rule, exception_escalation_rule |
| 34 | Q-07-02 | ANSWER | EXCEPTIONS_CHANGES | 员工之间是否可以申请换班？换班双方需要满足哪些资质和休息规则？谁审批？ | swap_rule | swap_rule, exception_escalation_rule |
| 35 | Q-07-03 | ANSWER | EXCEPTIONS_CHANGES | 本科室无人可补时，是否有机动人员池或跨科室支援机制？谁批准调配？夜间、节假日和紧急情况下由谁启动？ | exception_escalation_rule | exception_escalation_rule, urgent_change_rule |
| 36 | Q-07-04 | ANSWER | EXCEPTIONS_CHANGES | 突发事件、患者量激增、床位开放或关闭时如何增减人员？临时变更是否有时限要求？系统无法自动找到合适人员时，是否需要给出候选人和不可用原因？ | urgent_change_rule | urgent_change_rule, swap_rule |

### 阶段 8：医生专项（GOAL_SCOPE + SCHEDULE_CYCLE_SHIFTS + STAFF_QUALIFICATIONS + HARD_CONSTRAINTS，6 题）

| 顺序 | ID | 模式 | 维度 | 问题（text_zh 草案） | required | expected |
|---:|---|---|---|---|---|---|
| 37 | Q-08-01 | ANSWER | GOAL_SCOPE | 医生排班具体纳入哪些业务：门诊出诊、住院/病区值班、急诊值班、手术或麻醉？哪些先做，哪些暂不纳入？ | scope_org_unit | scope_org_unit, goal_summary |
| 38 | Q-08-02 | ANSWER | SCHEDULE_CYCLE_SHIFTS | 门诊分为哪些类型（普通、专家、专病、特需、互联网）？出诊单元、上午/下午/晚间时段、诊室和号源如何安排？医生是否可以跨院区或多门诊单元出诊？ | shift_code | shift_code, shift_start_time, shift_end_time |
| 39 | Q-08-03 | ANSWER | STAFF_QUALIFICATIONS | 哪些专业、职称或资质的医生可以承担特定门诊？是否有授权或指定专家名单？停诊、替诊、加号和临时调整如何处理，是否需要通知已预约患者？ | required_qualification | required_qualification, position_code |
| 40 | Q-08-04 | ANSWER | SCHEDULE_CYCLE_SHIFTS | 住院/病区值班是否区分一线、二线、三线或其他层级？是否有医院总值班、医疗总值班、会诊值班或院内支援？ | shift_code | shift_code, night_shift_definition |
| 41 | Q-08-05 | ANSWER | STAFF_QUALIFICATIONS | 值班需要什么资质、专业背景、职称/年资或院内授权？到岗地点、响应时间、通讯要求和交接班记录有什么要求？规培或进修医师能否独立值班？ | required_qualification | required_qualification, position_code |
| 42 | Q-08-06 | ANSWER | HARD_CONSTRAINTS | 值班与白天门诊、手术、查房、教学、会议之间如何协调？值班次数、夜班次数和节假日值班是否需要均衡统计？ | max_consecutive_shifts | max_consecutive_shifts, statutory_rest_rule |

### 阶段 9：护士专项（SCHEDULE_CYCLE_SHIFTS + STAFFING_COVERAGE + STAFF_QUALIFICATIONS + SOFT_PREFERENCES_FAIRNESS + EXCEPTIONS_CHANGES，6 题）

| 顺序 | ID | 模式 | 维度 | 问题（text_zh 草案） | required | expected |
|---:|---|---|---|---|---|---|
| 43 | Q-09-01 | FIELDS | SCHEDULE_CYCLE_SHIFTS | 护理单元有哪些班次，例如白班、晚班、夜班、长白班、责任班、机动班？请说明名称、起止时间、是否跨午夜和交接重叠时间。 | shift_code, shift_start_time, shift_end_time | shift_code, shift_start_time, shift_end_time, night_shift_definition |
| 44 | Q-09-02 | ANSWER | STAFFING_COVERAGE | 各班次最低、常规和高峰配置分别是多少名护士？需求依据开放床位、实际占床、患者数量、护理级别、护理工作量，还是其他指标？ | minimum_staff | minimum_staff, required_headcount, staff_to_patient_ratio |
| 45 | Q-09-03 | ANSWER | STAFFING_COVERAGE | 患者数量、护理级别或床位使用率变化时，是否需要动态增减人员？由谁决定？特殊患者比例、危重患者数量、隔离或术后患者是否有额外人力要求？ | staff_to_patient_ratio | staff_to_patient_ratio, minimum_staff |
| 46 | Q-09-04 | ANSWER | STAFF_QUALIFICATIONS | 护士是否按层级、职级、岗位胜任力或专科能力分层管理？ICU、急诊、手术室、产房、血透等岗位需要哪些专项培训、资格或授权？新护士是否需要与有经验的护士搭班？ | required_qualification | required_qualification, position_code |
| 47 | Q-09-05 | ANSWER | SOFT_PREFERENCES_FAIRNESS | 护士夜班如何轮转？是否有每月夜班次数目标、上限或均衡要求？连续工作天数、连续夜班和夜班后休息如何规定，依据哪份制度？ | night_rotation_rule | night_rotation_rule, fairness_rule |
| 48 | Q-09-06 | ANSWER | EXCEPTIONS_CHANGES | 护理部是否有机动护士、护理支援中心或跨病区弹性调配？夜间、节假日和紧急情况下由谁启动？跨科室支援时如何确认资质、交接责任和工作量归属？ | urgent_change_rule | urgent_change_rule, exception_escalation_rule |

### 阶段 10：特殊科室（ORG_UNITS + STAFF_QUALIFICATIONS + EXCEPTIONS_CHANGES，3 题）

| 顺序 | ID | 模式 | 维度 | 问题（text_zh 草案） | required | expected |
|---:|---|---|---|---|---|---|
| 49 | Q-10-01 | ANSWER | ORG_UNITS | 哪些特殊科室需要单独考虑？例如 ICU、急诊、手术室、产房、血液透析、门诊护理、检验/影像等医技科室，以及多院区场景。 | org_unit_name | org_unit_name, org_unit_type |
| 50 | Q-10-02 | ANSWER | STAFF_QUALIFICATIONS | 对每个特殊科室，最特殊的岗位、班次和资质要求是什么？哪些任务不能由其他岗位代替？ | required_qualification | required_qualification, position_code |
| 51 | Q-10-03 | ANSWER | EXCEPTIONS_CHANGES | 特殊科室临时缺人时的应急方案是什么？是否需要独立的排班模板和独立规则集？ | exception_escalation_rule | exception_escalation_rule, urgent_change_rule |

### 阶段 11：数据、系统、验收与优先级（DATA_INTEGRATIONS + NON_FUNCTIONAL_ROLLOUT + REPORTS_METRICS + CURRENT_PROCESS_PAIN_POINTS + PRIORITY_ACCEPTANCE，9 题）

| 顺序 | ID | 模式 | 维度 | 问题（text_zh 草案） | required | expected |
|---:|---|---|---|---|---|---|
| 52 | Q-11-01 | ANSWER | DATA_INTEGRATIONS | 医院目前使用哪些相关系统？例如 HIS、HR、人事、考勤、OA、请假、门诊预约、手术麻醉、护理管理和消息平台。 | source_system | source_system, data_owner |
| 53 | Q-11-02 | ANSWER | DATA_INTEGRATIONS | 人员、科室、岗位、资质、请假和工作量数据分别在哪个系统维护？哪个系统是人员和组织主数据的权威来源？是否有统一人员唯一标识？ | data_owner | data_owner, source_system |
| 54 | Q-11-03 | ANSWER | DATA_INTEGRATIONS | 数据是实时同步、定时同步还是人工导入？是否有 API、数据库视图或文件接口？外部系统不可用或同步失败时如何处理？排班结果需要回写哪些系统？ | integration_direction | integration_direction, source_system, data_owner |
| 55 | Q-11-04 | ANSWER | NON_FUNCTIONAL_ROLLOUT | 系统部署要求是什么：院内部署、专有云还是其他模式？是否需要统一身份认证和单点登录？是否需要符合医院网络安全、等级保护、密码和采购要求？ | rollout_scope | rollout_scope, availability_target |
| 56 | Q-11-05 | ANSWER | NON_FUNCTIONAL_ROLLOUT | 系统可用性、备份、灾备、故障恢复和性能并发要求是什么？由哪个部门确认？ | availability_target | availability_target, performance_target, rollout_scope |
| 57 | Q-11-06 | ANSWER | REPORTS_METRICS | 需要哪些个人、科室、院区和全院报表？例如排班表、工时、夜班、节假日和工作量统计。每张报表的指标口径和查看频次是什么？ | report_name | report_name, metric_definition, report_frequency |
| 58 | Q-11-07 | ANSWER | CURRENT_PROCESS_PAIN_POINTS | 在排班效率、数据分散、人员匹配、岗位覆盖、排班冲突、公平性、变更通知、管理决策和业务连续性中，最痛的三个问题是什么？请说明发生频率、影响范围、后果和目前耗时。 | pain_point | pain_point, current_process_step |
| 59 | Q-11-08 | ANSWER | PRIORITY_ACCEPTANCE | 如果一期只能做 3–5 项能力，您选哪些？哪些可以继续人工处理，哪些必须与既有系统对接，哪些不允许系统自动决策、必须由管理人员审批？ | priority | priority, acceptance_criterion |
| 60 | Q-11-09 | ANSWER | PRIORITY_ACCEPTANCE | 一期验收指标选哪些？例如排班制作耗时、岗位覆盖率、硬约束违规数、资质匹配率、发布后变更率、临时补位时间、公平性和通知及时率。请说明基线和目标。 | acceptance_criterion | acceptance_criterion, priority |

**统计**：12 个 FIELDS 题（Q-01-03、Q-03-01、Q-03-03、Q-03-05、Q-04-01、Q-04-02、Q-04-05、Q-05-01、Q-05-02、Q-05-03、Q-06-02、Q-09-01），48 个 ANSWER 题。所有字段均属于对应维度且存在于 Field Catalog V1.0。

## Runtime Flow

```
用户回答当前 ASKED 节点
        |
        v
分析（既有 AnalysisProposal）
  primary/secondary intents + field proposals
        |
        v
handle_pending_action（差异确认优先）
        |
        +-- priority_question 非空 -> 不推进，先问差异
        |
        v
当前节点是 ASKED 且 completion_mode = ANSWER？
        |
        +-- 否 -> 保持现状（FIELDS 仍按 update_coverage 推进）
        |
        +-- 是 -> 本轮意图为实质回答？
                |
                +-- 否 -> 保持 ASKED；回复重新提出主问题
                |
                +-- 是 -> mark_answered -> ENOUGH_INFO(partial)
                            |
                            v
                  _compose_and_send 选下一问
                            |
                            v
                  next_question_text 回复用户
```

## Risks / Trade-offs

- **意图误判导致过早翻页** → 只接受 `ADD_REQUIREMENT` / `MODIFY_REQUIREMENT`，排除控制、跑题、隐私、澄清意图；`mark_answered` 记录 `partial=true` 与缺失字段，问题计划 API 仍可 `REOPEN`；既有意图准确率门禁覆盖回归。
- **FIELDS 题答案抽不到字段而重复追问** → 追问上限 2 次后强制前进；试点后可将过难的题改为 `ANSWER` 模式，只需新模板版本。
- **脚本跳题改变访谈顺序** → 前文已经覆盖某 FIELDS 题字段时跳过是有意行为；ANSWER 题不会被字段覆盖跳过（D4）。
- **60 题使问题计划/报告变长** → 报告仍按节点列出；本次不改报告结构。后续可另开 change 按阶段分组。
- **开放题细节不进入结构化台账** → 本次非目标；回答保留在消息记录，问题计划保留部分字段。后续可增加“访谈回答”存储。
- **模板文件较大、人工编辑易错** → 种子和物化都调用校验；新增 2.0.0 模板单元测试覆盖唯一 ID、字段维度、模式、优先级顺序。
- **CI 仅 seed 新版本会破坏旧断言** → 同时 seed 1.0.1 与 2.0.0；把硬编码 `1.0.1` 的断言改为读取最新 PUBLISHED。

## Migration Plan

1. 先合入代码与测试（`completion_mode`、校验、`mark_answered`），再合入 `2.0.0.json` 与种子/CI 更新；两者可在同一 PR，但部署时先保证代码兼容旧模板。
2. 执行 `python -m roster_agent.config.seed --template-code hospital_roster_general --template-version 2.0.0`；新会话自动使用 2.0.0，旧会话继续使用创建时版本。
3. 回滚代码：旧代码仍能按 `dimensions` 结构物化 2.0.0，只是把 ANSWER 当 FIELDS 处理（开放式问题会重复追问），不会崩溃。若需停止新会话使用 2.0.0，可由 DBA 按 runbook 将 `question_template_versions.status` 改为 `RETIRED`；本次不新增管理接口。
4. 无数据库迁移、无数据回填；`answer_coverage_json` 中新增键对旧代码透明。

## Open Questions

- 是否在问题计划 API 暴露 `completion_mode` 供 UI 标注“开放题/结构化题”？本次不需要，后续可加。
- 报告“问题计划覆盖”是否按阶段分组而不是逐节点列出？本次保持现状。
- 是否生成一份 Markdown 审阅稿（从 2.0.0.json 派生）？本次以模板 JSON 与本文档为源，避免双份内容漂移。
