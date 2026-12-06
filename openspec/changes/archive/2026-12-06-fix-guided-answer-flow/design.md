# Design

## Context

见 `proposal.md` 的 Why。当前实现事实：

- `AssistantReplyService.mark_question = mode is ReplyMode.SUBSTANTIVE_LLM`。redirect/ask-question 模式即使 LLM 回复实际用了计划主问题，`asked_question_id` 也是 `None`；`AgentOrchestrator._mark_asked_if_needed` 只认该字段，于是节点不进入 `ASKED`。
- 实测会话 `09b0e82c...`：Q-01-01 在问候 redirect 后未变 ASKED；第一次 ADD 回答时节点仍是 `NOT_STARTED`，不触发 `mark_answered`；回复 fallback 后才标 ASKED；第二次相同回答才推进到 Q-01-02。
- `AssistantReplyValidator` 对 `referenced_values` 除 allowed_values 校验外，还要求 `str(value) in text`；LLM 自然改写正文时会触发 `REPLY_UNGROUNDED_VALUE`，回退 `ResponseComposer`。
- `ResponseComposer` 对计划问题的 fallback 固定拼接“我先确认一个问题：”。
- 引导式模板的 ANSWER 题依赖 `mark_answered`；不修好 redirect asked-state，第一轮回答就会重复。

## Goals / Non-Goals

**Goals:**

- redirect/explain 回复实际提出计划主问题时正确标记 `ASKED`。
- 允许 known value 的自然改写通过 grounding 校验；未知值仍拒绝。
- 计划问题 fallback 不再有机械前缀。
- 用单元/集成测试固定引导式访谈的首轮问答推进。

**Non-Goals:**

- 不修改模板、ANSWER/FIELDS 完成模式或问题计划覆盖策略。
- 不修改意图路由、数据、数据库 schema。
- 不放松 DLP、禁止状态断言、安全话术、问题归属。
- 不改变 LSTM/模型供应商或 prompt 版本结构；如需 prompt 调整，仅做必要措辞。

## Decisions

### 1. redirect/ask-question 的 `used_question_id` 驱动 ASKED

**选择**：`AssistantReplyService` 在 LLM 成功并通过校验后：

- `SUBSTANTIVE_LLM`：沿用现有逻辑，`asked_question_id = generation.question_id`。
- `REDIRECT_LLM` / `ASK_QUESTION_LLM`：读取 `result.payload["used_question_id"]`；若等于 `generation.question_id`，设置 `asked_question_id`；否则为 `None`。

`_mark_asked_if_needed` 已经只在 id 相等时标记，无需放宽。

**理由**：提示词与 validator 已有 `used_question_id` 协议；实际提问时模型必须声明该 id。用它驱动计划状态，避免“文本问了但计划不知道”。

**替代方案**：检查回复文本是否包含问题文本（拒绝：自然改写、无法可靠匹配）；所有 redirect 都标记 ASKED（拒绝：只提锚点时误标）。

### 2. Grounding 保留 allowed_values，去掉正文逐字包含

**选择**：删除 validator 的 `if str(value) not in text` 检查；保留 `(field_code, str(value)) in allowed_values` 与 `REQ-编号` 白名单。

**理由**：allowed_values 已经证明引用值来自本轮分析/台账；正文自然改写不应触发回退。规格只要求“引用真实存在值”，未要求逐字出现在正文。

**替代方案**：只对数值保留逐字校验（拒绝：规则复杂且当前失败是字符串）；对 ANSWER 模式跳过 grounding（拒绝：问题模式不应决定 grounding 契约）。

### 3. fallback 直接使用问题文本

**选择**：`ResponseComposer` 计划问题分支返回 `main.text_zh`（为空时回退 `question_id`），不再拼接“我先确认一个问题：”。缺失字段分支保持“关于「…」，您能具体说说吗？”。

**理由**：问题文本本身已可读；固定的元话语让每条 fallback 都显得机械。

### 4. 测试

- 单测 `AssistantReplyService`：redirect 且 `used_question_id=Q` → `asked_question_id=Q`；null → None；ask-question 同理。
- 单测 `AgentOrchestrator`：redirect outcome 带 asked id 时 mark_asked；无 asked id 不标记。
- 单测 validator：allowed value 不在正文逐字出现仍通过；未知 value 仍失败。
- 单测 composer：计划问题 fallback 不含“我先确认一个问题”。
- 集成 `test_guided_interview_flow`：问候 redirect 声明 Q-01-01 → 第一次 ADD 回答推进到 Q-01-02，不重复 Q-01-01。

## Risks / Trade-offs

- **[redirect 误标 ASKED]** → 只认 `used_question_id` 精确匹配；LLM 未提问时为 null。
- **[去掉正文逐字校验可能放宽引用]** → allowed_values 仍由服务端构建；未知值/REQ 仍拒绝；DLP/状态断言不变。
- **[现有 fallback 测试断言旧前缀]** → 更新相关测试期望。
- **[引导式会话已有状态]** → 测试使用新会话；现有会话已推进到 Q-01-02，不受影响。

## Migration Plan

1. 修改 reply service、validator、composer 与测试。
2. 重启 API 与 session-drain Worker；前端无需改动。
3. 无数据库迁移；无数据回填。
4. 回滚：恢复三项行为；已有会话状态不受影响。

## Open Questions

无。
