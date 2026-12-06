# interview-script Specification

## Purpose

定义有序访谈脚本的编写、校验与运行约定：脚本按访谈顺序组织阶段和问题，每个问题声明所属维度、字段提示与完成方式，服务端在物化会话问题时保留顺序与完成语义。

## Requirements

### Requirement: Ordered interview script

模板 SHALL 以有序的阶段和问题列表定义访谈脚本。每个问题 MUST 包含唯一的 `question_id`、`text_zh`、`dimension_code`、`priority`、`expected_fields`、`required_fields` 和可选的 `completion_mode`；脚本顺序 MUST 同时体现在文件顺序与 `priority` 顺序中。

#### Scenario: Script materializes in order

- **WHEN** 一个会话使用包含 N 个问题的脚本模板创建
- **THEN** 会话问题节点按脚本文件顺序生成，`position` 单调递增
- **AND** `priority` 在脚本顺序上严格递减，保证同等条件下先问靠前的问题

#### Scenario: Duplicate question id is rejected

- **WHEN** 模板中两个问题使用相同的 `question_id`
- **THEN** 模板校验失败，模板不被加载或发布

### Requirement: Completion mode per question

每个模板问题 MUST 声明 `completion_mode`，取值为 `FIELDS` 或 `ANSWER`；缺省时 MUST 按 `FIELDS` 解释。`FIELDS` 问题按字段覆盖完成；`ANSWER` 问题在用户给出实质回答后完成，字段提示只用于记录和报告，不阻塞翻页。

#### Scenario: FIELDS question requires field coverage

- **WHEN** 一个 `FIELDS` 问题的 `expected_fields` 尚未全部覆盖
- **THEN** 该问题保持 `ASKED`，并按缺失字段定向追问
- **AND** 达到追问上限后才允许前进

#### Scenario: ANSWER question advances on substantive answer

- **WHEN** 一个 `ANSWER` 问题处于 `ASKED`，用户给出实质回答
- **THEN** 该问题变为 `ENOUGH_INFO`，问题计划选择下一问
- **AND** 未覆盖的字段记录为部分信息，不触发字段追问

#### Scenario: Legacy question defaults to FIELDS

- **WHEN** 会话节点来自未声明 `completion_mode` 的旧模板
- **THEN** 该节点按 `FIELDS` 模式解释和推进

### Requirement: Script field and dimension validation

模板校验 SHALL 拒绝以下情况：`required_fields` 为空、`required_fields` 不是 `expected_fields` 的子集、字段代码不在 Field Catalog、字段不属于问题的 `dimension_code`、`completion_mode` 非法、`depends_on` 引用不存在的问题 ID。脚本 MUST 只使用既有 17 个维度，不得引入新维度或目录外字段。

#### Scenario: Unknown field is rejected

- **WHEN** 模板问题引用 Field Catalog 中不存在的字段代码
- **THEN** 模板校验失败并指出字段代码
- **AND** 该模板不会被物化为会话问题

#### Scenario: Cross-dimension field is rejected

- **WHEN** 模板问题的 `expected_fields` 包含不属于其 `dimension_code` 的字段
- **THEN** 模板校验失败并指出问题与字段

#### Scenario: Invalid dependency is rejected

- **WHEN** 模板问题的 `depends_on` 引用了模板中不存在的问题 ID
- **THEN** 模板校验失败并指出依赖 ID

### Requirement: Single general script with skippable segments

模板 MUST 是一份单一通用脚本；医生、护士和特殊科室内容 SHALL 作为普通问题段落存在，不得要求创建独立模板。跳过或延后一个段落 MUST NOT 阻断后续问题的选择。

#### Scenario: Skipping a segment does not block the rest

- **WHEN** 用户跳过护士专项段落中的当前问题
- **THEN** 后续不在该段落内的问题仍可被选中
- **AND** 系统不会因为缺少段落依赖而停止提问

#### Scenario: Special unit questions reuse existing dimensions

- **WHEN** 脚本包含 ICU、急诊或手术室等特殊科室问题
- **THEN** 每个问题仍映射到既有 17 个维度之一
- **AND** 不新增维度代码
