# Design

## Context

见 `proposal.md` 的 Why。当前实现的关键事实：

- `AssistantReplyValidator` 对 `PLANNED` + `missing_fields` 的回复要求文本中出现第一个缺失字段的 `label_zh`（如“目标摘要”）；自然改写会被判 `REPLY_MISSING_FIELD_MISMATCH`。
- `AssistantReplyValidator` 对 `REDIRECT` / `ASK_QUESTION` 模式也执行 `referenced_values` 精确 grounding；`你好` 的 redirect LLM 调用成功但被 `REPLY_UNGROUNDED_VALUE` 拒绝。
- `ResponseComposer` 的 fallback 输出“已记录 N 个维度信息”和“目标摘要是怎样的？”，暴露内部维度计数与字段标签。
- 现有 spec：
  - `assistant-replies` 的 `Missing-field follow-up replies` 只要求“追问第一缺失字段”，未要求逐字标签；
  - `reply-routing` 的 redirect/explain 要求自然拉回，但未规定业务值引用；
  - `Grounded references only` 面向 substantive 引用；redirect 不需要业务值。
- 当前 `assistant_reply` 为 v1.4.0，`redirect_reply` 为 v1.0.0；`PromptManager` 自动选择最新版本。
- 无数据库迁移需求；`llm_calls` 已记录 prompt 版本，可直接对比升级前后回退率。

## Goals / Non-Goals

**Goals:**

- 让自然改写而非固定标签通过校验；LLM 成功时不再回退机械模板。
- 让 redirect/ask-question 回复不受业务值 grounding 误伤，同时保留 DLP、状态断言和安全边界。
- 让确定性 fallback 不暴露内部维度计数或原始字段 code。
- 用评测固定“你好”“人工排班很费时间”等实测场景。

**Non-Goals:**

- 不恢复右侧意图面板、不改变问题模板/字段目录。
- 不新增意图，不改变 14 个路由意图的判定。
- 不修改 REST/SSE 契约、数据库 schema 或迁移。
- 不恢复字段纠正/反馈服务。

## Decisions

### 1. 缺失字段改为结构化声明

**选择**：`assistant_reply` 输出 schema 升到 v1.5.0，新增可选字段
`asked_missing_field`（string/null）。当本轮为 `PLANNED` 且 `missing_fields` 非空时：

- prompt 要求模型声明本轮追问的字段 code；
- validator 要求 `asked_missing_field == missing_fields[0].field_code`；
- 不再检查回复文本是否逐字包含字段 `label_zh`。

**理由**：模型可以用“您希望这套排班方案覆盖多长时间？”追问问 `effective_period`，而不必写“有效期”或“目标摘要”。结构化声明把“问的是哪个字段”变成可验证的协议字段，同时保留“只问第一个缺失字段”的约束。

**替代方案**：允许同义词表匹配（拒绝：维护成本高、仍会误判）；完全取消缺失字段校验（拒绝：模型可能问错字段）。

### 2. redirect/ask-question 回复不做业务值 grounding

**选择**：`AssistantReplyValidator` 在 `reply_mode in {REDIRECT, ASK_QUESTION}` 时：

- 不因 `referenced_values` 为空或值不在 allowed_values 而拒绝；
- 忽略 `referenced_values` 的业务 grounding 检查；
- 继续执行 DLP、禁止状态断言、`used_question_id` 归属与安全边界检查。

prompt v1.1.0 明确要求 redirect/explain 回复不引用业务字段值，`referenced_values` 保持为空。

**理由**：redirect/explain 是寒暄、边界说明和拉回，不需要也不应该引用业务值。此前 greeting 被 grounding 拒绝，是校验范围过宽。

**替代方案**：给 redirect 建独立 schema（拒绝：增加维护面积）；把 topic anchor 加入 allowed_values（拒绝：仍可能被无关值触发）。

### 3. fallback 文案自然化

**选择**：`ResponseComposer` 的确定性 fallback：

- 删除“已记录 N 个维度信息”“我记录了 N 个需求维度”等内部分计表达；
- 缺失字段 fallback 改为“好的，我先把这点记下来。关于「{label}」，您能具体说说吗？”；
- 仍只问一个缺失字段或一个计划问题；安全/产品帮助 fallback 文案不变。

**理由**：fallback 是最后一道兜底，不能把内部维度/字段结构直接暴露给用户。即使 LLM 失败，用户也应看到自然中文。

**替代方案**：为每个 field 增加自然追问文件（拒绝：本 change 不做字段目录扩展；后续可单独做）。

### 4. 评测优先覆盖实测场景

**选择**：新增/更新 eval：

- `你好`：redirect LLM 回复无业务引用 → `LLM`；
- `我们现在是人工排班，很费时间`：自然追问 + `asked_missing_field` 正确 → `LLM`；
- 声明缺失/错误 → `FALLBACK`；
- redirect 含非法 `referenced_values` → 仍 `LLM`（忽略引用），但含敏感/虚假状态 → `FALLBACK`；
- fallback 文本不含“维度信息”或原始 `field_code`。

## Risks / Trade-offs

- **[redirect 忽略业务引用可能放行编造值]** → redirect prompt 禁止引用业务值；validator 仍查 DLP/状态断言；eval 覆盖。
- **[模型漏填 `asked_missing_field`]** → validator 回退确定性 fallback；不阻塞消息。
- **[prompt 版本升级导致测试断言失败]** → 同步更新 prompt/reply/eval 版本断言为 v1.5.0 / v1.1.0。
- **[fallback 仍使用 label 可能不够自然]** → 本 change 只消除内部分计/field code；字段级自然问法留待后续字段目录扩展。

## Migration Plan

1. 新增 prompt v1.5.0 / redirect v1.1.0、validator、composer 与测试。
2. PromptManager 自动选择最新版本；重启 API/Worker。
3. 无数据库迁移。
4. 回滚：删除新 prompt 版本恢复旧版本；代码回滚；无数据影响。

## Open Questions

无。
