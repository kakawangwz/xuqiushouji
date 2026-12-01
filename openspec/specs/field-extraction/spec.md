# field-extraction Specification

## Purpose

定义从用户消息抽取结构化字段与自由文本痛点/目标的行为，以及抽取结果在右侧面板和需求详情中的可读展示。

## Requirements

### Requirement: Display a concrete value for every extracted field

系统 SHALL 为每个抽取字段展示可读的具体值：优先使用归一化值，缺失时回退原始值或原文片段。RANGE、ARRAY、OBJECT 类型 MUST 格式化为可读文本；完全无值时 MUST 显示字段状态而不是空白。

#### Scenario: Null normalized value falls back to source text

- **GIVEN** 一个字段的 `normalized_value` 为空，`raw_text` 为“至少 3 个护士”
- **WHEN** 用户查看右侧抽取字段或需求详情
- **THEN** 显示“至少 3 个护士”或其他可读原文
- **AND** 不显示空白值

#### Scenario: Range value is readable

- **GIVEN** 一个有效期为 `{start: "2026-01-01", end: "2026-12-31"}` 的字段
- **WHEN** 用户查看字段值
- **THEN** 显示“2026-01-01 至 2026-12-31”形式，而不是 `[object Object]`

### Requirement: Show applicable scope for extracted fields

系统 SHALL 在抽取字段和需求详情中展示适用范围，包括已识别的组织单元、班次、岗位等。适用范围缺失时 MUST 显示“未指定”或等价提示。

#### Scenario: Scope is visible

- **GIVEN** 一个字段的 `scope` 包含 `org_unit_label=普通病区` 与 `shift_label=夜班`
- **WHEN** 用户查看该字段
- **THEN** 面板展示“普通病区 / 夜班”或等价范围
- **AND** 用户无需打开原始消息即可看到适用范围

#### Scenario: Missing scope is explicit

- **GIVEN** 一个字段没有适用范围
- **WHEN** 用户查看该字段
- **THEN** 显示“未指定”或等价提示

### Requirement: Extract non-numeric pain points and goals

系统 SHALL 在用户描述现状问题、业务痛点或目标但没有数字时，抽取为痛点或目标需求候选。抽取结果的原文 MUST 能在脱敏用户消息中定位；系统 MUST NOT 自动确认该候选。

#### Scenario: Manual scheduling pain point is captured

- **GIVEN** 用户发送“我们现在是手工排班，很费时间且难度大”
- **WHEN** 本轮解析完成
- **THEN** 系统形成一条痛点类需求候选
- **AND** 其来源原文包含该用户表述
- **AND** 处理状态为待确认或待澄清，而不是已确认

#### Scenario: Non-requirement chatter is not captured

- **GIVEN** 用户发送纯问候、控制指令、跑题或敏感消息
- **WHEN** 本轮解析完成
- **THEN** 系统不因本需求创建痛点类需求

### Requirement: Low-confidence extraction requires clarification

系统 SHALL 将低置信度或存在歧义的字段标记为待澄清，并 MUST NOT 将其自动确认为有效需求。

#### Scenario: Low-confidence pain point is not confirmed

- **GIVEN** 一条痛点抽取的置信度为 LOW 或包含歧义
- **WHEN** 系统创建需求候选
- **THEN** 字段和需求处于待澄清或待确认状态
- **AND** 不产生确认记录
