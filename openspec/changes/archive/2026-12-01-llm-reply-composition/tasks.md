# Tasks

> 以下为待批准后的实施清单；本轮只创建 OpenSpec 工件，不执行实现。每项 ≤2 小时，验证命令写在任务内。

## 1. Prompt 与 Schema

- [x] 1.1 新增 `templates/prompts/assistant_reply/v1.0.0/system.md` 与 `output_schema.json`，定义单主问题、grounded 引用、禁止状态断言与中文纯文本输出；验证：`uv run python -c "from roster_agent.infrastructure.llm.prompt_manager import PromptManager; p=PromptManager().get('assistant_reply'); assert p.version=='1.0.0'; print(p.version, p.schema_version, p.content_hash[:8])"`（≤1.5h）
- [x] 1.2 新增 prompt/schema 单元测试，覆盖必填字段、`additionalProperties: false`、单主问题约束与 1000 字符上限；验证：`uv run pytest tests/unit/test_assistant_reply_prompt.py -q`（≤1h）

## 2. Application 端口与校验器

- [x] 2.1 在 `application/ports.py` 增加 `AssistantReplyGenerator`、`ReplyTextScanner` Protocol，并在 `application/dto/` 增加请求/结果/尝试元数据 dataclass，不依赖框架类型；验证：`uv run pyright src/roster_agent/application/ports.py src/roster_agent/application/dto/reply.py`（≤1.5h）
- [x] 2.2 实现 `AssistantReplyValidator`：问句数 ≤1、`used_question_id` 必须匹配选中的主问题、引用值/需求编号白名单、禁止“已确认/已核验/已发布”等状态断言；验证：`uv run pytest tests/unit/test_assistant_reply_validator.py -q`（≤2h）

## 3. Application 回复服务

- [x] 3.1 实现 `AssistantReplyService` 的 LLM 适用性判断（substantive、安全意图跳过、LISTENING/PAUSED 跳过）与紧凑 prompt 上下文组装；验证：`uv run pytest tests/unit/test_assistant_reply_service.py -q`（≤2h）
- [x] 3.2 实现 10 秒/次、最多 2 次尝试、瞬时错误重试一次、模板回退、DLP 结果处理与尝试元数据返回；验证：`uv run pytest tests/unit/test_assistant_reply_service.py -q`（≤2h）
- [x] 3.3 为服务补单元测试：超时重试、两次失败回退、无模板回复、验证失败不回退重试、DLP block/redact、grounding 拒绝；验证：`uv run pytest tests/unit/test_assistant_reply_service.py -q`（≤1.5h）

## 4. Infrastructure 适配器与配置

- [x] 4.1 新增 `infrastructure/llm/reply_generator.py`，用现有 `LLMProvider`/`PromptManager` 实现 `AssistantReplyGenerator`，记录 provider/model/prompt 元数据；验证：`uv run pytest tests/unit/test_reply_generator.py -q`（≤2h）
- [x] 4.2 新增 `DLPReplyTextScanner` 薄适配器，包装现有 `DLPGuard.scan`，返回 application 层 safe/redacted/blocked；验证：`uv run pytest tests/unit/test_reply_text_scanner.py -q`（≤1h）
- [x] 4.3 在 `settings.py` 增加 `assistant_reply_enabled=true`、`assistant_reply_timeout_seconds=10.0`、`assistant_reply_max_attempts=2` 及范围校验；验证：`uv run pytest tests/unit/test_reply_settings.py -q`（≤1h）
- [x] 4.4 在 `docs/architecture.md` 记录 reply 生成、10s/重试/回退、kill switch 与无新增依赖；验证：`grep -q "assistant_reply" docs/architecture.md`（≤0.5h）

## 5. 装配与 Orchestrator

- [x] 5.1 在 `container.py` 装配 `AssistantReplyService` 并注入 `AgentOrchestrator`；更新构造器与测试 fake；验证：`uv run pytest tests/unit/test_agent_orchestrator_reply.py -q`（≤1.5h）
- [x] 5.2 将 `_compose_and_send` 从直接调用 `ResponseComposer` 改为调用 `AssistantReplyService`，保留安全意图固定回复、`LISTENING/PAUSED` 无自动追问与 `mark_asked` 行为；验证：`uv run pytest tests/integration/test_reply_composition.py -q`（≤2h）
- [x] 5.3 在 orchestrator 写入 reply 尝试的 `llm_calls`（`prompt_version=assistant_reply/v1.0.0`）与 `reply.fallback` 审计；验证：`uv run pytest tests/contract/test_reply_audit.py -q`（≤2h）
- [x] 5.4 增加 Worker 集成测试：成功回复、首次超时后重试成功、两次失败回退模板、回退无回复、消息仍 COMPLETED；验证：`uv run pytest tests/integration/test_reply_composition.py -q`（≤2h）

## 6. 评测与安全回归

- [x] 6.1 新增 reply 评测集 `tests/evals/reply_v1/cases.json` 与测试，覆盖先确认理解、单主问题、不得编造数值/需求编号、无下一问总结、DLP 与回退；验证：`uv run pytest tests/evals/test_reply_eval.py -q`（≤2h）
- [x] 6.2 增加安全/控制回归：OFF_TOPIC、OUT_OF_SCOPE、SENSITIVE_PRIVACY 不调用 LLM；LISTENING/PAUSED 不生成追问；验证：`uv run pytest tests/integration/test_reply_composition.py -q`（≤1h）
- [x] 6.3 增加 reply 延迟/回退率/校验失败指标与日志字段（不含正文），并验证指标测试；验证：`uv run pytest tests/unit/test_metrics.py -q`（≤1.5h）

## 7. 最终集成检查

- [x] 7.1 运行后端门禁：`uv run ruff check .`、`uv run pyright`、`uv run pytest -q`，确认全部通过（≤1h）
- [x] 7.2 运行 `openspec validate --strict`，确认退出码 0 并保存输出（≤0.5h）

## Workflow follow-up

- 等你批准后再进入实现；实现完成后按项目评审要求归档 change。
- 归档前复核 `openspec validate --strict` 与全量测试结果。
