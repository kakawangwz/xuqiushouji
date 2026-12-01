# Design

## Context

见 `proposal.md` 的 Why。当前实现：

- 分析 Prompt 只列出 7 个常见字段，没有完整 Field Catalog。`templates/prompts/analysis_proposal/v1.0.0/system.md:29-37`
- `PromptManager` 只加载 `system.md` 与 `output_schema.json`，不注入目录；真实 Provider 在 `json_object` 模式下只收到 schema。`src/roster_agent/infrastructure/llm/prompt_manager.py:47-72`、`src/roster_agent/infrastructure/llm/providers/http.py:52-68`
- Mock Provider 只按数字/时间/时长规则抽取；无字段时主意图落 `ANSWER`。`src/roster_agent/infrastructure/llm/providers/mock.py:118-302`
- 管线只从字段生成 `CAPTURE_FIELDS`；无字段不建需求。`src/roster_agent/application/services/analysis_pipeline.py:191-208`
- Field Catalog 已有 `pain_point`/`current_process_step`/`goal_summary`，RequirementType 已有 `PAIN_POINT`/`GOAL`，`_derive_type` 已映射。`src/roster_agent/domain/catalog.py:64-79`、`src/roster_agent/domain/enums.py:13-21`、`src/roster_agent/application/services/requirement_service.py:245-259`
- 右侧值单元格只渲染 `normalized_value`；`scope` 不展示。`frontend/src/features/analysis/AnalysisPanel.tsx:121-174`、`RequirementDetail.tsx:189-199`
- 初始状态不会自动确认：`classify_initial_status` 在无冲突时返回 TO_CONFIRM/TO_CLARIFY。`src/roster_agent/domain/requirement/transitions.py:140-153`

## Goals / Non-Goals

**Goals:**

- Prompt 能覆盖完整 Field Catalog，并引导抽取无数字的痛点/目标。
- 抽取字段在右侧面板与需求详情中显示可读的值和适用范围。
- 非数字痛点可形成候选需求，且不自动确认。
- 新行为有确定性测试与独立 eval 覆盖。

**Non-Goals:**

- 不在需求清单展示完整原话（属于 `capture-requirement-source-quotes`）。
- 不新增 `requirement_proposals` Schema v2；先复用 `pain_point`/`goal_summary`。
- 不改需求状态机、确认/撤回、制度核验或报告事实。
- 不换模型供应商、不新增运行时依赖。
- 不修改 frozen eval v1。

## Decisions

### D1. Prompt 版本与字段目录

- 新增 `templates/prompts/analysis_proposal/v1.1.0/`；`system.md` 增加：
  - 完整 Field Catalog 字段码清单（按 17 维度分组，含中文标签与值类型），确保模型知道 `pain_point`、`goal_summary`、`org_unit_name`、`shift_code`、`position_code` 等字段存在。
  - 明确的痛点/目标抽取规则：用户描述现状问题、耗时、难度、人工依赖、公平性诉求但没有数字时，输出 `pain_point` 或 `goal_summary`；`raw_text` 必须是脱敏消息中可定位的原句/子句；`normalized_value` 使用原文或简短原文摘要；除非有歧义，置信度至少 MEDIUM。
  - 排除规则：纯问候、控制指令、跑题、敏感内容不产生痛点字段。
  - `normalized_value` 对结构化字段必须非空；无法给出可解析值时不要输出该字段。
- `schema_version` 保持 `1.0`（输出结构未变），只递增 prompt 版本；`PromptManager` 记录新版本与 hash。
- 为什么静态写入 `system.md`：prompt hash 覆盖字段清单一同版本化，避免运行时注入与目录漂移；新增单测断言所有 Field Catalog 字段码都出现在 prompt 中。
- 备选：运行时从 `get_catalog()` 注入（实现少改 PromptManager，但 prompt hash 不覆盖目录，历史分析不可复现）；不采用。

### D2. 服务端可读值格式化

- 新增纯函数 `format_field_value(value, value_type, unit_code, raw_value, raw_text)`：
  - `normalized_value` 非空优先；
  - 空时回退 `raw_value`，再回退 `raw_text`；
  - `RANGE` 输出 `start 至 end`；
  - `ARRAY` 用 `、` 连接；
  - `OBJECT` 输出可读 `key: value` 列表；
  - `BOOLEAN` 输出“是/否”；
  - 全部为空时返回 `None`，由 UI 显示字段状态（待澄清/待确认）。
- `AnalysisFieldDto` 与 `RequirementFieldDto` 增加 `display_value: string | None`（additive API），由 presenter 计算；需求标题/描述复用同一函数，避免 `[object Object]`。
- 为什么服务端：标题、描述、详情和报告可能都消费该值；前端单独格式化会重复且不一致。
- 备选：只在前端格式化（改动小，但需求标题/描述仍不可读）；不采用。

### D3. 适用范围展示

- `scope` 已在 `AnalysisFieldDto`/`RequirementFieldDto` 返回；前端新增 `formatScope(scope)`：
  - 常见键映射：`org_unit_label`、`department_label`、`campus_label`、`shift_label`、`position_label`、`role_label`、`person_type_label`；
  - 只展示非空 label；没有可展示项时显示“未指定”。
- 右侧“抽取字段候选”增加“范围”列或在字段下显示范围；需求详情每个字段行展示范围。
- 为什么不在服务端拼 `scope_label`：scope 结构已稳定，前端 labels 集中管理更灵活；不新增 API 字段。
- 风险：表格列宽有限；必要时把范围放在字段名下方两行显示，避免挤压值列。

### D4. 非数字痛点的抽取路径

- 复用现有 `pain_point`（`CURRENT_PROCESS_PAIN_POINTS`）与 `goal_summary`（`GOAL_SCOPE`），不新增 schema。
- 模型输出 `pain_point` 后，`ActionResolver` 会生成 `CAPTURE_FIELDS`，`RequirementService.capture_dimension` 创建 `PAIN_POINT` 需求；`classify_initial_status` 返回 `TO_CONFIRM`（有歧义则 `TO_CLARIFY`），不会 `CONFIRMED`。
- `raw_text` 必须覆盖用户原句/关键子句，`normalized_value` 可用原文；这样证据 quote 能保留用户原话，为后续 `capture-requirement-source-quotes` 提供基础。
- 为什么不做确定性兜底：先把“模型 + Prompt”路径做对，避免把所有自由文本都建需求；若 eval 显示漏抽，再评估 backfill。此决策写入 Risks。
- 备选：新增 Schema v2 `requirement_proposals`（表达力更强，但契约/迁移/评测成本高）；本 change 不做。
- 备选：对零字段的 substantive 消息强制建 pain_point（召回高但噪声大）；本 change 不做。

### D5. Mock Provider 与评测

- Mock Provider 增加窄规则：当消息同时包含“手工排班”和（“费时间”或“难度大”）时，输出一个 `pain_point` 字段，`raw_text` 为整句，`normalized_value` 为整句，置信度 MEDIUM。避免影响 frozen v1 的既有样本。
- 新增 `tests/evals/extraction_v2/cases.json`，覆盖：
  - 非数字痛点（手工排班）；
  - 非数字目标；
  - 数字 + 实体字段；
  - 纯问候/跑题不抽取；
  - 低置信/歧义 → TO_CLARIFY。
- 保持 frozen v1 不变；v2 是新的回归门禁，不替换 SC-005 的冻结集口径。
- 为什么改 Mock：E2E/集成测试需要确定性 pain point 行为；真实模型行为另由 eval/人工验收覆盖。

### D6. 不改变分析超时/重试

- 本 change 不改 `IntentFieldAnalyzer` 的超时（20s）与最多 2 次尝试；只改 prompt 内容与展示。
- Prompt 变长可能增加 token/延迟；在 Risks 中记录，发布前跑 frozen eval 与延迟基线。

## Risks / Trade-offs

- [Prompt 变长] 完整字段目录增加 token 与延迟 → 使用紧凑字段码+中文标签清单；跑评测与 P95；必要时压缩为分组列表。
- [过度抽取] 模型可能把普通叙述当痛点 → Prompt 排除规则 + eval v2；不启用确定性兜底，避免噪声。
- [仍可能漏抽] 模型不保证每次输出 pain_point → 先以 eval 度量；若关键样本漏抽，再评估确定性 backfill 或 schema v2。
- [值为空] 模型仍可能返回 `normalized_value=null` → 服务端 `display_value` 回退 raw/raw_text；UI 显示状态而不是空白；后续可加强 schema 校验。
- [API additive] 新 `display_value` 字段 → 前端类型同步；旧客户端忽略新字段，兼容。
- [Mock 规则误伤] 窄规则可能影响其他测试 → 只在特定短语触发；全量测试回归。
- [评测口径] v2 与 frozen v1 并存 → 不改变 SC-005 冻结集；发布门禁同时跑 v1/v2。
- [证据长度] pain_point 的 raw_text 覆盖整句时证据更长 → 符合“可定位原话”；不复制完整消息，仍受消息长度限制。

## Migration Plan

- 新增 prompt 版本 v1.1.0；默认加载最新版本，历史分析保留原 prompt 版本/hash，不重算。
- 无数据库迁移；`display_value` 是 DTO additive 字段。
- 发布：先合并 prompt + 格式化 + UI + Mock/评测；跑 frozen v1/v2 与全量测试。
- 回滚：将 PromptManager 指回 v1.0.0（或回退代码）；`display_value` 可保留，旧前端忽略；无数据回滚。

## Open Questions

- 无阻塞性开放问题。若 v2 eval 显示非数字痛点召回不足，另行评估确定性 backfill 或 Schema v2。
