# Spec Delta

## MODIFIED Requirements

### Requirement: Display a concrete value for every extracted field

系统 SHALL 为每个抽取字段展示可读的具体值：优先使用归一化值，缺失时回退原始值或原文片段。RANGE、ARRAY、OBJECT 类型 MUST 格式化为可读文本；完全无值时 MUST 显示字段状态而不是空白。

#### Scenario: Null normalized value falls back to source text

- **GIVEN** 一个字段的 `normalized_value` 为空，`raw_text` 为“至少 3 个护士”
- **WHEN** 用户查看需求详情中的字段
- **THEN** 显示“至少 3 个护士”或其他可读原文
- **AND** 不显示空白值

#### Scenario: Range value is readable

- **GIVEN** 一个有效期为 `{start: "2026-01-01", end: "2026-12-31"}` 的字段
- **WHEN** 用户查看字段值
- **THEN** 显示“2026-01-01 至 2026-12-31”形式，而不是 `[object Object]`

### Requirement: Show applicable scope for extracted fields

系统 SHALL 在需求详情中展示抽取字段的适用范围，包括已识别的组织单元、班次、岗位等。适用范围缺失时 MUST 显示“未指定”或等价提示。

#### Scenario: Scope is visible

- **GIVEN** 一个字段的 `scope` 包含 `org_unit_label=普通病区` 与 `shift_label=夜班`
- **WHEN** 用户查看该字段
- **THEN** 需求详情展示“普通病区 / 夜班”或等价范围
- **AND** 用户无需打开原始消息即可看到适用范围

#### Scenario: Missing scope is explicit

- **GIVEN** 一个字段没有适用范围
- **WHEN** 用户查看该字段
- **THEN** 显示“未指定”或等价提示
