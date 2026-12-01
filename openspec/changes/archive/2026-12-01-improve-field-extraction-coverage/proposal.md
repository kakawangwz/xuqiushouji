# Proposal

## Why

右侧“抽取字段候选”只渲染 `normalized_value` 且不展示 `scope`：值为 null 时显示空白，RANGE/OBJECT 显示成不可读文本，班次/病区等适用范围不可见。同时 Prompt 只提示 7 个结构化字段、没有注入完整 Field Catalog；像“我们现在是手工排班，很费时间且难度大”这种没有数字但属于要解决的问题，模型没有抽取引导，管线也不会建需求。基线 FR-008/FR-009、PRD 6.6.2/6.6.3 与 US1 都要求字段值、适用范围和痛点可被识别与展示。

## What Changes

- 新增 extraction prompt v1.1：加入 `pain_point`、`current_process_step`、`goal_summary`、组织/班次/岗位等字段引导，并在 Prompt 中列出完整 Field Catalog 字段码；要求 `raw_text` 可在脱敏消息中定位。
- 服务端增加字段展示值格式化：`normalized_value` 为空时回退 `raw_value`/`raw_text`；RANGE/OBJECT/ARRAY 输出可读文本；需求标题/描述复用同一格式化。
- 右侧面板与需求详情展示“适用范围”（`scope`）；缺失时显示“未指定”，值为空时显示状态而不是空白。
- 无数字但描述现状痛点/目标的消息，可抽取为 `pain_point`/`goal_summary` 并形成候选需求；置信度不足或存在歧义时落 `TO_CONFIRM`/`TO_CLARIFY`，绝不自动确认。
- Mock Provider 增加确定性 pain point 用例；新增 extraction eval v2 覆盖非数字痛点，保持 frozen v1 不变。

## Capabilities

### New Capabilities

- `field-extraction`: 从用户消息抽取结构化字段与自由文本痛点/目标，并把字段值、置信度和适用范围以可读形式呈现给用户。

### Modified Capabilities

无。

## Non-goals

- 不在需求清单展示完整用户原话；这属于 `capture-requirement-source-quotes`。
- 不新增 `requirement_proposals` Schema v2；先复用现有 `pain_point` 字段与 `PAIN_POINT` 类型。
- 不改需求状态机、确认/撤回逻辑或制度核验。
- 不改报告模板与报告事实来源。
- 不换模型供应商、不新增运行时依赖。
- 不修改 frozen eval v1 的样本或阈值；新增 v2 用例。
- 不自动确认任何抽取结果。

## Impact

- Prompt：`templates/prompts/analysis_proposal/` 新版本。
- 后端：字段展示格式化、DTO/标题/描述、Mock Provider、抽取测试与评测。
- 前端：`AnalysisPanel`、`RequirementDetail` 的值与范围展示，`types.ts` 如新增 display 字段则同步。
- 数据模型：不新增列；继续使用 `extracted_fields`、`requirements`、`evidences`。
- LLM：Prompt 版本升级并跑抽取回归评测。
