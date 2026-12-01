# Proposal

## Why

当前助手每轮回复由 `ResponseComposer` 的固定模板拼接，只有意图/字段解析调用 LLM；回复不吸收用户刚说的内容，也不对 `REPORT`、`CONFIRM`、`WITHDRAW` 等已识别意图给出自然反馈。PRD 6.5.1 要求 Agent 能吸收自由表达、不能把每次回复都变成问卷式提问，技术方案 12.2 也预留了“问法可选 LLM 润色”。本 change 把助手最终回复的生成从模板升级为 LLM，让对话更像人，同时保留确定性安全边界与模板兜底。

## What Changes

- 新增 `assistant-replies` 能力：对需要生成文本的 substantive 助手回复调用 LLM，输出自然语言回复（先确认理解，再提出本轮唯一主问题）。
- 新增版本化 reply prompt：`templates/prompts/assistant_reply/v1.0.0/`，记录 prompt code/version/hash 与输出 schema。
- LLM 超时/瞬时失败重试一次；单次超时 10 秒；仍失败则回退现有 `ResponseComposer` 模板，不阻塞消息完成。
- 最终回复文本在持久化/发送前走 DLP；命中禁止采集类别时丢弃 LLM 文本并回退模板；可脱敏类别按现有规则保存脱敏文本。
- 通过 application port + infrastructure adapter 接入现有 `LLMProvider`/`PromptManager`；domain 不依赖框架，不新增运行时依赖。
- 保持既有确定性策略：每轮最多一个主问题；`LISTENING`/`PAUSED` 不生成自动追问；跑题/越界/隐私回复继续使用现有固定话术。
- 以 `llm_calls` 记录 reply 调用的 provider/model/prompt 版本/hash/tokens/latency/status；不记录消息正文或 prompt 全文。
- 新增 reply 生成、重试、回退、DLP、一问约束与 grounded 引用的测试与评测用例。

## Capabilities

### New Capabilities

- `assistant-replies`: 助手回复生成能力，包括 LLM 生成、单主问题约束、超时重试、模板回退、DLP 检查与可审计的模型调用记录。

### Modified Capabilities

<!-- 本 change 不修改已有 OpenSpec capability；项目当前尚无 OpenSpec 主 spec。 -->

无。

## Non-goals

- 不改问题规划：不改变 `QuestionPlanner` 的选择逻辑、节点状态或追问优先级。
- 不改抽取/需求台账：不改变 `AnalysisProposal`、Field Catalog、需求创建/版本/状态逻辑。
- 不改前端：沿用现有 assistant message 的 REST/SSE 展示，不做流式改造。
- 不换模型供应商：继续使用现有 `LLMProvider` 配置与模型端点。
- 不生成报告事实：报告正文仍由固定快照/台账确定性生成。
- 不修改安全固定话术：`OFF_TOPIC`/`OUT_OF_SCOPE`/`SENSITIVE_PRIVACY` 继续使用现有策略。
- 不新增运行时依赖；如实现需要新依赖，先停下询问。
- 不改变 DLP 规则集或 Field Catalog。

## Impact

- 应用层：新增 reply 生成 port/service；`AgentOrchestrator._compose_and_send` 改为调用 reply 生成端口。
- 基础设施层：新增基于现有 `LLMProvider`/`PromptManager` 的 reply adapter；沿用 `llm_calls` 操作记录。
- Prompt/模板：新增 `assistant_reply/v1.0.0` prompt 与 output schema；保留 `ResponseComposer` 作为 fallback。
- 配置：新增 reply 超时/重试配置（默认 10s/1 次重试）。
- 测试：unit（prompt 校验/one-question/fallback）、integration（worker 回复落库）、contract/eval（grounding、DLP、超时）。
- 不涉及：数据库结构、REST API、SSE 契约、前端、报告模板。
