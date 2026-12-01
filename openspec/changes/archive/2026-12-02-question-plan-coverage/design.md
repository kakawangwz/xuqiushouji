# Design

## Context

见 `proposal.md` 的 Why。当前实现的关键事实：

- 模板 `templates/question_templates/hospital_roster_general/1.0.0.json` 的每个问题只有 `expected_fields`；`QuestionPlanService.materialize` 将其写入节点 `answer_coverage_json` 的 `expected_fields`。
- `QuestionPlanService.update_coverage` 仅在 `expected_fields` 全量覆盖时置 `ENOUGH_INFO`（`question_plan_service.py:188`）。
- `QuestionPlanner.select_next` 对 `ASKED` 节点走 `AWAITING_ANSWER`，持续选中同一节点。
- 模板 20 个问题中 11 个要求 3 个字段，Q-ROLES 4 个、Q-CYCLE 5 个；Q-GOAL 问句只问目标与范围，`expected_fields` 却有 4 个。
- `SessionService.create` 目前硬编码优先查找 `1.0.0`，再回退最新模板；需要改为优先最新 `PUBLISHED`。
- `answer_coverage_json` 是 JSONB，可扩展字段而无需数据库迁移。
- `assistant_reply` 当前为 v1.1.0（来自 `fix-reply-fallback`）；本 change 新增 v1.2.0。该前置 change 应先归档/同步，或按顺序应用，避免 prompt 版本与 delta spec 基线不一致。
- 问题计划 API 的 `QuestionNodeDto.coverage` 已是自由 JSON，前端已读取 `coverage`；新增缺失字段展示可以复用该结构并补充类型。

## Goals / Non-Goals

**Goals:**

- 用 `required_fields` 定义“原始问句要求回答什么”，允许 `expected_fields` 承载更完整的理想字段。
- 部分覆盖时只追问一个缺失字段；最多 2 次 follow-up，之后记录 partial 并前进。
- 保持问题计划的状态机确定性、可测试；LLM 只负责措辞。
- 新会话自动使用最新 `PUBLISHED` 模板；既有会话不迁移。
- 缺失字段在问题计划 API/UI 可见。

**Non-Goals:**

- 不新增 session 级 `follow_ups` 表；缺失字段只写入节点 JSON 并在问题计划展示，报告快照集成留待后续。
- 不拆分为 20 个原子问题；保留现有问题结构。
- 不修改分析抽取、需求台账、REST/SSE 契约和数据库 schema。
- 不改变 `fix-reply-fallback` 的 PRODUCT_HELP、asked_question_id、DLP、grounding 与回退策略。

## Decisions

### 1. required/expected 分离，required 决定追问优先级

**选择**：模板问题新增 `required_fields`，必须是 `expected_fields` 的非空子集。节点 `answer_coverage_json` 保存 `required_fields` 与 `expected_fields`。节点在 **expected 全量覆盖或达到追问上限** 时才置 `ENOUGH_INFO`；未覆盖字段写入 `missing_fields`，按 required 优先、expected 其次排序。

**理由**：Q-GOAL 的问句只要求目标与范围；required 覆盖后仍应追问生效周期、成功标准等补充字段，但要用 required 优先保证核心信息。若 required 一覆盖就置 ENOUGH_INFO，planner 将不再追问，与“先追问、再前进”的产品决策冲突。

**旧会话兼容**：节点没有 `required_fields` 时回退为 `expected_fields`，旧会话仍可运行；新会话按 1.0.1 物化 required。

**替代方案**：直接把 expected_fields 改成问句字段（拒绝：丢失理想字段）；拆题（拒绝：模板与用户轮次成本高）。

### 2. 缺失字段排序与追问选择

**选择**：`missing_fields` 排序为“未覆盖 required 字段（按模板顺序）+ 未覆盖 expected 字段（按模板顺序）”。`QuestionNodeView` 携带 `required_fields`、`missing_fields`、`follow_up_asks`、`partial`；`QuestionSelection` 携带 `missing_fields` 与 `is_follow_up`。

**理由**：确保最关键的 required 字段先被追问；`is_follow_up` 让 `mark_asked` 区分首次提问和缺失字段追问，避免误增计数或误标 related 问题。

**替代方案**：planner 直接返回改写后的问句（拒绝：把文案逻辑塞进 domain，难以测试）。

### 3. 追问上限与 partial 状态机

**选择**：节点 JSON 维护 `follow_up_asks`（默认 0）。`mark_asked` 对主节点：

- 首次从 `NOT_STARTED`/`READY` 变为 `ASKED` 时，不增加 `follow_up_asks`，related 问题照常标记；
- 主节点已为 `ASKED` 时，视为缺失字段追问，`follow_up_asks += 1`，且不再标记 related；
- `follow_up_asks` 达到 2 后，将主节点置 `ENOUGH_INFO`，`partial = bool(missing_fields)`，保留 `missing_fields`。

`QuestionPlanService.next_question` 在调用 planner 前可以清理“已达到上限但仍为 ASKED”的遗留节点（防御性 finalize）；planner 保持纯函数。

**理由**：把“问了几次”与“是否问过”分开，避免首次提问被误计为 follow-up。上限只在连续追问维度生效，用户后续补充仍可通过 `update_coverage` 清空 `partial`。

**替代方案**：新增 `PARTIAL` 状态（拒绝：需要 enum/DB check 迁移，收益不足）；用事件数推断（拒绝：脆弱）。

### 4. 追问文案由回复层生成，fallback 同样聚焦

**选择**：Orchestrator 从 `selection.missing_fields` 取字段 code，经 Field Catalog 取中文标签，传入 `AssistantReplyGenerationRequest.missing_fields`；`reply_context` 输出“待补充字段（只问第一个）”。prompt 升级为 `assistant_reply/v1.2.0`，明确：

- 存在缺失字段时只问第一个，不重复完整主问题；
- 仍只允许一个问号，确认句为陈述句；
- `used_question_id` 仍为主问题 id；
- grounding、DLP、状态声明限制不变。

`ResponseComposer` 增加缺失字段输入：fallback 时生成“我先确认一个问题：{第一个缺失字段标签}是怎样的？”而不是重复完整问句。

**理由**：LLM 生成自然追问，但问题选择仍由确定性 planner 决定；fallback 与 LLM 行为一致，避免回退后退化成重复提问。

**替代方案**：模板层预生成追问文案（拒绝：字段组合多，文案僵硬）；只改 LLM 不改 fallback（拒绝：回退时仍重复）。

### 5. 新会话使用最新 PUBLISHED 模板

**选择**：`SessionService.create` 优先调用 `latest_template(template_code)`；`ReferenceRepository.latest_template` 增加 `status == "PUBLISHED"` 过滤。找不到时回退 `1.0.0`，再找不到报错。新增 `hospital_roster_general/1.0.1.json`，模板版本内容不可变。

**理由**：否则新增 1.0.1 后新会话仍会硬编码使用 1.0.0。只选 PUBLISHED 避免误用 DRAFT/RETIRED。

**替代方案**：修改 1.0.0 原地（拒绝：破坏模板内容哈希与历史审计）；增加配置项（拒绝：MVP 不需要）。

### 6. API/UI 暴露缺失字段，报告快照暂不扩展

**选择**：`QuestionNodeDto` 增加 `missing_fields: [{field_code, label_zh}]`、`partial: bool`、`follow_up_asks: int`；presenter 从 coverage JSON 映射。前端 `QuestionNode` 类型与 `QuestionPlanPanel` 展示“待补充：…”和“部分收集”标签。

**理由**：用户需要知道为什么系统前进/还缺什么；复用现有 `coverage` JSON 数据，无需改 REST 契约结构之外的大量字段。

**非目标**：报告快照 `question_plan` 与报告模板不新增缺失字段列；报告已包含问题计划状态，后续可单独扩展。

## Risks / Trade-offs

- **[部分收集可能丢失重要信息]** → 缺失字段保留在节点 JSON 并在问题计划展示；追问上限 2 次；后续可扩展报告/跟进项。
- **[旧会话没有 required_fields]** → `_view`/`update_coverage` 回退 expected；旧会话行为变为“最多 2 次追问后 partial”，不会崩溃。
- **[follow_up_asks 与状态机不一致]** → 单元测试覆盖首次提问、1 次追问、2 次追问、上限后补充、skip/defer；防御性 finalize。
- **[prompt v1.2.0 依赖 v1.1.0]** → 提案与任务注明前置 `fix-reply-fallback`；apply 前先归档/同步该 change 或确认工作区包含其实现。
- **[最新模板选择误用非发布版本]** → `latest_template` 过滤 `PUBLISHED`；模板校验测试要求 required 子集。
- **[测试硬编码 1.0.0]** → 更新模板版本、prompt 版本断言；新增 1.0.1 模板校验测试。

## Migration Plan

1. 新增模板 1.0.1、prompt v1.2.0、代码与测试。
2. 运行 seed 写入 1.0.1（不修改 1.0.0）；新会话自动使用最新 PUBLISHED。
3. 重启 API 与 Worker；无数据库迁移。
4. 验证：新会话节点包含 required_fields；部分回答后只追问第一个缺失字段；2 次追问后 partial 并前进；旧会话仍可查询与继续。
5. 回滚：代码回滚；将 1.0.1 标记 RETIRED 或从 `latest_template` 排除；旧会话不受影响。

## Open Questions

无。
