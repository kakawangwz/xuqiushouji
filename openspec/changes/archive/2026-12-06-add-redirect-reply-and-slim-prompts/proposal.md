# Proposal

## Why

跑题/越界目前返回固定话术，不能锚定当前问题，也不能按 PRD 5.6 在连续跑题后升级处理；合并后的 `ASK_QUESTION` 没有解释路由；同时 reply Prompt 携带大量重复或无人使用的输入（全量台账、allowed_values、related 小问题、risk_flags、captured_count 等），既增加 token 也增加模型引用错台账的概率。需要一个统一的回复路由与更精简、可校验的回复上下文。

## What Changes

- **统一 ReplyRouter**：按会话状态与意图选择 `NONE` / `SAFETY_FIXED` / `ASK_QUESTION_LLM` / `REDIRECT_LLM` / `SUBSTANTIVE_LLM`，替代 `ResponseComposer` 与 `AssistantReplyService` 中分散的判断顺序。
- **新增 `redirect_reply` Prompt**：`OFF_TOPIC` 与 `OUT_OF_SCOPE` 都走 LLM；`OUT_OF_SCOPE` 先说明边界（不执行真实排班、审批发布、写生产系统，不承诺记录），再用拉回问题（可含同一问题的多个问句/备选）回到当前排班话题；`OFF_TOPIC` 简短回应后拉回。
- **`ASK_QUESTION` 解释路由**：LLM 解释概念/产品能力，产品边界用固定事实注入，然后回到主问题；固定 `PRODUCT_HELP` 文案作为兜底。
- **`SENSITIVE_PRIVACY` 保持确定性**：不调用回复 LLM，不因本 change 改变文案含义。
- **Reply Prompt 瘦身**：删除 `operation_types`、`allowed_values`（合并进字段行）、`allowed_requirement_display_nos`（由相关台账派生）、`related_question_texts`、`ambiguities`、`risk_flags`、`captured_count`、`scenario_type`；台账从全量 60+60 条降为最多 5 条本轮相关项。
- **分析 Prompt 输出清理**：删除从未使用的 `intent_evidence` 与 `suggested_follow_up_dimensions`；保留字段、来源区间、歧义、置信度、scope、constraint_type、requirement_references、risk_flags。
- **Grounding 收敛**：保留最小 `referenced_values`（field_code + value）作为引用声明；删除重复的 `referenced_requirement_display_nos` 与 `referenced_values[].requirement_display_no`；validator 继续按白名单校验。
- **Prompt 版本**：`assistant_reply/v1.4.0`、`redirect_reply/v1.0.0`、`analysis_proposal/v1.3.0`；旧版本保留可回滚。
- 所有 redirect/explain 回复仍围绕一个拉回主题，可含同一问题的多个问句/备选；遵守 DLP、禁止状态断言与无台账写入。

## Capabilities

### New Capabilities

- `reply-routing`: 回复模式选择、跑题/越界 LLM 拉回、ASK_QUESTION 解释、确定性兜底与回复上下文边界。

### Modified Capabilities

- `assistant-replies`: 跑题/越界由固定话术改为有界 LLM redirect + 确定性兜底；`SENSITIVE_PRIVACY` 保持确定性；回复上下文只包含本轮相关、可引用内容。

## Traceability

- PRD：
  - 5.6 跑题处理：轻微闲聊简短回应；持续无关轮次升级；用户明确切换/停止不强行拉回。
  - 5.5 意图类别与路由：OFF_TOPIC / OUT_OF_SCOPE / PRODUCT_HELP 的处理。
  - FR-011/FR-035：排班无关话题简短拒绝并引导回目标；范围外说明边界。
  - FR-036：用户控制提问顺序（redirect 只拉回主问题，不改顺序）。
- 基线 `specs/001-requirement-collection-mvp/spec.md`：FR-011（跑题/越界引导）。
- 技术方案 12.2：问法可选 LLM 润色；13.2 多意图。
- 宪章 IV：LLM 只做理解/表达，不裁决状态；宪章 VIII：Prompt 变更必须通过评测。

## Impact

- 应用：新增 `ReplyRouter`（application），`AssistantReplyService` 按模式分派；`reply_context` 精简；`ResponseComposer` 只保留确定性兜底。
- Prompt/Schema：`templates/prompts/assistant_reply/v1.4.0/`、`templates/prompts/redirect_reply/v1.0.0/`、`templates/prompts/analysis_proposal/v1.3.0/`。
- 校验：`AssistantReplyValidator` 适配瘦身后的 schema；redirect/explain 单问题校验。
- 测试/评测：模式矩阵、跑题/越界拉回、ASK_QUESTION、DLP、回退、token/上下文边界、冻结评测。
- 文档：PRD 5.5/5.6、技术方案 12.2、`docs/architecture.md` 第 8 节。
- 不涉及数据库结构、REST/SSE 契约、前端或运行时依赖。

## Dependencies

- 必须先归档 change 2 与 change 3：本 change 的 `assistant_reply/v1.4.0` 基于 change 3 的 v1.3.0，`assistant-replies` 的 MODIFIED 块基于 change 2 的一问/无 related/LISTEN 抑制版本。
- 必须早于 change 5 归档：change 5 删除分析展示，不影响 ReplyRouter，但按 2 → 3 → 4 → 5 的顺序发布可避免 Prompt/规格回退。

## Non-goals

- 不实现痛点/目标自动确认、差异询问、回退版本（change 3 已承担）。
- 不删除分析 API/前端理解面板、不修 25 轮分页（change 5）。
- 不更换模型供应商、不引入流式输出或新运行时依赖。
- 不把 `SENSITIVE_PRIVACY` 交给 LLM；不改 DLP 规则集。
- 不改变问题计划的覆盖/追问逻辑；redirect 只负责拉回，不替代主问题选择。
