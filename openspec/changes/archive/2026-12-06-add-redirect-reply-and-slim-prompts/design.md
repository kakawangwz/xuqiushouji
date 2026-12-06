# Design

## Context

- `ResponseComposer` 对 OFF_TOPIC/OUT_OF_SCOPE/SENSITIVE_PRIVACY/PRODUCT_HELP 返回固定常量；`AssistantReplyService` 在 LLM 之前直接走 fallback，跑题/越界无法锚定当前问题。
- `ASK_QUESTION` 在意图收敛后没有解释逻辑；用户问概念/产品能力时，系统仍按 substantive 回复问下一题。
- `AssistantReplyGenerationRequest` 有 19 个字段，`render_reply_user_content` 会输出 operation_types、allowed_values、allowed_requirement_display_nos、related_question_texts、ambiguities、risk_flags、captured_count、scenario_type 以及最多 60+60 条台账。
- `AnalysisProposal` 的 `intent_evidence` 与 `suggested_follow_up_dimensions` 从未被服务端使用。
- `AssistantReplyValidator` 只校验自报的 `referenced_values` 在白名单里，不校验文本是否真的引用了这些值。

## Goals / Non-Goals

**Goals:**

- 用统一的 ReplyRouter 选择 NONE / SAFETY_FIXED / ASK_QUESTION_LLM / REDIRECT_LLM / SUBSTANTIVE_LLM。
- OFF_TOPIC 与 OUT_OF_SCOPE 都由 LLM 生成简短回复，并锚定当前计划主问题或最近维度拉回。
- ASK_QUESTION 由 LLM 解释概念/产品能力，使用固定边界事实。
- 精简 reply 输入与 analysis 输出，降低 token 与引用错误。
- 保持 SENSITIVE_PRIVACY 确定性与所有现有安全/回退约束。

**Non-Goals:**

- 不改问题计划的选择逻辑；redirect 只拉回，不改变下一问。
- 不实现流式输出、不换模型、不新增依赖。
- 不删除分析 API/前端（change 5）。
- 不改自动确认/差异确认（change 3）。

## Decisions

### D1. ReplyRouter 放在 application 层

- 新增 `ReplyMode` 枚举与 `ReplyPolicy.resolve(session_status, intents) -> ReplyMode`。
- `AssistantReplyService.compose` 先 resolve mode：
  - `NONE`：返回 `text=None`，不计算 fallback、不调 LLM、不 mark asked。
  - `SAFETY_FIXED`：返回确定性隐私话术。
  - `ASK_QUESTION_LLM`：调用 explain 模式。
  - `REDIRECT_LLM`：调用 redirect 模式。
  - `SUBSTANTIVE_LLM`：走现有 substantive prompt。
- `REPORT` / `RESUME` 在 LISTENING 下先执行 `STOP_LISTENING`，再按正常模式选择；`LISTEN` 意图始终 `NONE`。
- `ResponseComposer` 只保留确定性 fallback 文案，不再决定“是否回复”。
- 理由：当前三处判断顺序不一致，LISTENING 漏回复已在 change 2 修复；本 change 把模式选择集中，便于测试与扩展。

### D2. redirect_reply Prompt v1.0.0

- 新增 `templates/prompts/redirect_reply/v1.0.0/system.md` 与 `output_schema.json`。
- 输入：`mode`（OFF_TOPIC / OUT_OF_SCOPE / ASK_QUESTION）、会话目标/范围、当前计划主问题（id + 文本）、最近收集维度/需求标题、连续跑题次数、用户消息。
- 输出：`schema_version`、`reply_text`、`used_question_id`（若实际提出计划主问题）、`referenced_values`（最小引用）。
- 规则：
  - OFF_TOPIC：1–2 句简短回应，不展开话题；用计划主问题或最近维度拉回；围绕一个拉回主题，可含同一问题的多个问句/备选。
  - OUT_OF_SCOPE：先说明边界（不执行真实排班、审批发布、写生产系统；不承诺记录），再拉回；围绕一个拉回主题，可含同一问题的多个问句/备选。
  - ASK_QUESTION：解释概念；产品问题只使用固定边界事实；再拉回；围绕一个拉回主题，可含同一问题的多个问句/备选。
  - 不输出 URL、命令、SQL、Markdown；不复述敏感信息；不声称已确认/已核验/已发布。
- 连续跑题：从最近分析记录派生连续 OFF_TOPIC/OUT_OF_SCOPE 计数（阈值默认 2，可配置）。达到阈值时，prompt 允许说明当前工作范围并询问是否先暂停/换话题；仍围绕一个拉回主题，可含多个问句/备选。

### D3. 失败回退与安全

- redirect/explain 单次超时 10s，最多 2 次尝试；失败/校验不通过/DLP 阻断时使用确定性话术：
  - OFF_TOPIC：现有跑题话术，附计划主问题或最近维度作为拉回问题。
  - OUT_OF_SCOPE：现有越界话术，更新为“说明边界 + 拉回问题”。
  - ASK_QUESTION：现有产品帮助话术，附拉回问题。
- `SENSITIVE_PRIVACY` 不进入 redirect/explain，始终 deterministic。
- 所有回复持久化前走 DLP。

### D4. Reply Prompt 瘦身（v1.4.0）

- 输入只保留：会话状态、主/附加意图、本轮字段（field_code + label + 精确值）、第一个缺失字段、计划/差异问题（id + 文本 + kind）、最多 5 条相关台账、用户消息、`performed_actions`。
- 删除：operation_types、allowed_values（值合并进字段行）、allowed_requirement_display_nos（从相关台账派生）、related_question_texts、ambiguities、risk_flags、captured_count、scenario_type、全量 confirmed/open 台账。
- 相关台账选择：优先本轮维度、`requirement_references`、最近差异/确认目标；没有相关项时给 0 条。
- 输出 schema 保留 `schema_version`、`reply_text`、`used_question_id`、最小 `referenced_values(field_code, value)`；删除 `referenced_requirement_display_nos` 与 `referenced_values[].requirement_display_no`。
- 版本：`assistant_reply/v1.4.0`，基于 change 3 的 v1.3.0（`question_kind`/`performed_actions` 语义保持不变）。

### D5. Analysis Prompt 输出清理（v1.3.0）

- 删除 `intent_evidence` 与 `suggested_follow_up_dimensions`（required → 移除），Prompt 与 output schema 同步。
- 保留 `field_proposals` 的 `raw_value`（normalizer/display fallback 仍使用），不冒险删除。
- 保留 `ambiguities`、`risk_flags`、`requirement_references`、`confidence_level`、`scope`、`constraint_type`。
- 版本：`analysis_proposal/v1.3.0`；旧 v1.2.0 保留。

### D6. Grounding 校验增强

- Validator 在现有白名单基础上增加：
  - `referenced_values` 中的每个 value 字符串必须出现在 `reply_text` 中，否则拒绝。
  - `reply_text` 中出现的 `REQ-\d+` 必须属于本轮允许的需求编号，否则拒绝。
- 这弥补“模型自报引用但文本未使用/文本使用未自报”的漏洞；不尝试扫描所有数字，避免误伤。
- `referenced_requirement_display_nos` 删除后，需求编号校验完全由文本扫描承担。

### D7. 版本与评测

- 新 Prompt：`redirect_reply/v1.0.0`、`assistant_reply/v1.4.0`、`analysis_proposal/v1.3.0`。
- 评测：
  - OFF_TOPIC 拉回、持续跑题升级、OUT_OF_SCOPE 边界+拉回、ASK_QUESTION 概念/产品、Prompt Injection、DLP。
  - Redirect 单问题、无状态断言、无台账写入。
  - Reply 上下文 token 上限与“只含相关台账”。
  - Analysis v1.3.0 不输出已删除字段；字段抽取 F1 不回归。
- 失败时回滚 Prompt 目录；代码不依赖具体版本。

## Risks / Trade-offs

- [LLM 与跑题内容纠缠] → prompt 禁止展开；validator 单问题/长度/DLP；固定话术回退。
- [额外 LLM 延迟] → 超时 10s、2 次尝试、失败立即回退；只在 redirect/explain 轮次增加调用。
- [精简上下文导致回复变差] → 相关台账选择规则；评测对比 v1.3.0；失败可回滚 v1.3.0。
- [删除自报需求编号数组降低可追溯性] → 文本扫描 `REQ-\d+` + 白名单校验；保留最小 `referenced_values`。
- [连续跑题计数误判] → 仅统计连续最近记录；阈值可配置；单次情绪表达不升级。
- [Prompt 版本链] → 本 change 依赖 change 3 的 v1.3.0 语义；按 2→3→4 顺序发布。

## Migration Plan

1. 新增 ReplyRouter/ReplyMode，改造 `AssistantReplyService` 分派；单元测试模式矩阵。
2. 新增 redirect_reply Prompt 与 schema；补 redirect/explain 测试与评测。
3. 精简 reply_context 与 assistant_reply v1.4.0；更新 validator（文本扫描、引用值出现）。
4. 新增 analysis_proposal v1.3.0，移除两个未使用输出；跑抽取评测。
5. 更新 PRD/技术方案/architecture；跑完整门禁与 `openspec validate --strict`。
6. 回滚：删除新 Prompt 目录并恢复旧 Prompt；代码回退；无数据库变更。

## Open Questions

- 无。连续跑题阈值默认 2，后续可通过配置调整。
