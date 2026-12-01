# Design

## Context

见 `proposal.md` 的 Why。当前实现的关键事实：

- `AssistantReplyService` 先经过 `allows_auto_follow_up` 和确定性回复集合，再调用 `LlmAssistantReplyGenerator`；LLM 文本由 `AssistantReplyValidator` 校验，失败回退 `ResponseComposer`。
- 校验器用问号字符数判断“一题”：`assistant_reply_validator.py` 中 `count_questions(text) > 1` 直接拒绝。
- 当前 `assistant_reply/v1.0.0` prompt 只要求“最多一个主要问题”，没有要求“最多一个问号”；主问题 Q-GOAL 文本本身含两个问号。
- `ResponseComposer` 没有 `PRODUCT_HELP` 分支；`AssistantReplyService` 的确定性集合也不含 `PRODUCT_HELP`。
- `AgentOrchestrator._compose_and_send` 在持久化回复后无条件对选中的问题调用 `mark_asked`，即使回复是安全回复、产品帮助回复或没有提问。这会让问题计划在“没问”的情况下进入 ASKED。
- `PromptManager.get(code)` 选择目录下按版本号排序的最新版本；新增 `v1.1.0` 即自动生效，无需配置项。
- 观测到线上 Worker 曾因启动早于代码写入而继续执行旧路径；本次修复部署后必须重启 API/Worker。

## Goals / Non-Goals

**Goals:**

- 让 substantive 回复在遵守一题规则的前提下真正走 LLM，减少 `REPLY_MULTIPLE_QUESTIONS` 回退。
- 让 `PRODUCT_HELP` 有确定性、可审计的产品能力介绍，不写入需求台账、不伪装成需求追问。
- 修正“回复没有提问却把问题标成 ASKED”的状态不一致。
- 用评测与单元测试固定上述行为。

**Non-Goals:**

- 不改变问题模板的 `expected_fields`、覆盖率判定或 Q-GOAL 拆题；Q-GOAL 仍可能因覆盖不足被再次选中。
- 不放松 `AssistantReplyValidator` 的 grounding、DLP、状态声明和问号数量校验。
- 不修改分析抽取、需求台账、REST/SSE 契约、数据库 schema。
- 不改变 OFF_TOPIC、OUT_OF_SCOPE、SENSITIVE_PRIVACY 的文案与触发条件。

## Decisions

### 1. 新增 `assistant_reply/v1.1.0`，不原地修改 v1.0.0

**选择**：复制 `v1.0.0` 的 `output_schema.json`，新增 `v1.1.0/system.md`，写入以下约束：

- `reply_text` 全篇只允许一个问号字符；当存在主问题时，该问号必须用于主问题。
- 确认理解的句子必须是陈述句，不得使用问号。
- 如果主问题原文包含多个问句，必须压缩成一个问句，不得原样复述多个问号。
- 仍要求 `used_question_id` 等于本轮主问题 id，并继续禁止编造数值/需求编号。

**理由**：prompt 内容参与 `prompt_hash`，原地修改会让历史 `analysis`/`llm_calls` 无法对应真实 prompt。`PromptManager` 自动选择最新版本，新增目录即可生效。

**替代方案**：修改 v1.0.0（拒绝：破坏审计）；在代码中关闭问号校验（拒绝：会放宽 spec 的“一题”约束）。

### 2. 保持校验器严格，由 prompt 适配校验器

**选择**：不修改 `count_questions` 的判定规则；通过 prompt 明确要求只输出一个问号。

**理由**：问号计数是确定性、可测试的代理指标；放宽为语义判断会引入不可审计的模糊性。LLM 仍可能不合规，此时保留模板回退。

**替代方案**：只统计“主问题”数量（拒绝：需要语义解析，边界不可靠）。

### 3. `PRODUCT_HELP` 使用确定性回复

**选择**：在 `ResponseComposer` 增加 `PRODUCT_HELP_REPLY` 常量与分支，说明系统用途和边界，并引导用户继续描述排班需求。在 `AssistantReplyService` 中让 `PRODUCT_HELP` 在调用 LLM 前短路，`AssistantReplyOutcome.source` 记为 `PRODUCT_HELP`。

**理由**：产品帮助不是需求内容，不需要 LLM 参与；确定性文案可避免产品介绍被模型改写、避免拉入 Q-GOAL，也减少一次模型调用。

**替代方案**：允许 LLM 自由回答产品帮助（拒绝：与“一题 + 主问题”约束冲突，且容易把话题带回 Q-GOAL）。

**状态优先级**：保留现有顺序，`LISTENING`/`PAUSED` 仍不生成自动回复；`PRODUCT_HELP` 的确定性回复只在允许自动追问的状态下生效。

### 4. 在回复上下文中列出精确可引用值

**选择**：把 `AssistantReplyRequest.allowed_values` 与
`allowed_requirement_display_nos` 传入 `AssistantReplyGenerationRequest`，由
`render_reply_user_content` 输出“可引用的值（必须逐字复制）”和“可引用的需求编号”。
prompt v1.1.0 明确要求 `referenced_values.value` 逐字复制，不得使用用户原话或自行格式化。

**理由**：校验器只接受归一化后的精确字符串；模型此前看到的是展示值，容易引用用户原话
（例如把“全院、三个院区”引用成“全院，含三个院区”以外形式），触发
`REPLY_UNGROUNDED_VALUE`。显式列出精确值不放松 grounding，且保留校验器的严格拒绝。

**替代方案**：让校验器同时接受 raw_text/display_value 别名（拒绝：会改变 grounding 契约，
需要额外的 spec 变更；优先让提示词与上下文对齐）。

### 5. 只有实际提问才把问题标为 ASKED

**选择**：在 `AssistantReplyOutcome` 增加 `asked_question_id: str | None`。`AssistantReplyService` 在以下情况设置：

- LLM 成功且 `used_question_id` 非空：等于该 id；
- 模板回退且存在主问题：等于 `generation.question_id`（模板会带上主问题）；
- `SAFETY`、`PRODUCT_HELP`、`NONE`：为 `None`。

`AgentOrchestrator._compose_and_send` 只在 `outcome.asked_question_id` 非空时调用 `mark_asked`。

**理由**：用显式字段表达“回复是否真的提问”，避免 Orchestrator 根据 source 字符串猜测；同时修复安全回复/产品帮助回复误把 Q-GOAL 标成 ASKED 的问题。

**替代方案**：在 Orchestrator 判断 `outcome.source in {"LLM","FALLBACK"}`（拒绝：新增 source 时容易漏改）。

## Risks / Trade-offs

- **[LLM 仍不遵守一个问号]** → 保留现有回退；新增 eval 用例；Worker 日志继续记录 `validation_error`，便于观察回退率。
- **[prompt 版本升级导致测试断言失败]** → 更新 `tests/contract/test_reply_audit.py`、`tests/integration/test_reply_composition.py`、`tests/unit/test_reply_generator.py` 中的版本断言为 v1.1.0，或改为 `LIKE 'assistant_reply/%'`。
- **[PRODUCT_HELP 文案与产品能力漂移]** → 集中为 `ResponseComposer` 常量，产品文案变更只改一处。
- **[ASKED 状态变化影响既有计划推进]** → 这是预期修复；增加单元测试覆盖“安全回复不改变节点状态”和“模板回退仍标记 ASKED”。
- **[Q-GOAL 仍可能重复]** → 明确列为 Non-goal；由后续 `question-plan-coverage` change 处理。

## Migration Plan

1. 新增 v1.1.0 prompt、代码与测试；`assistant_reply` 最新版本自动切换。
2. 重启 API 与两个 Celery Worker（Beat 无需重启）；无数据库迁移。
3. 验证：同一条 Q-GOAL 场景下出现 `assistant_reply/v1.1.0` 且 `source=LLM`；`PRODUCT_HELP` 回复不再进入 Q-GOAL；`llm_calls` 不再出现该轮 `REPLY_MULTIPLE_QUESTIONS`。
4. 回滚：移除 v1.1.0 目录恢复 v1.0.0 选择；代码回滚用 git revert。数据库无变更。

## Open Questions

无。
