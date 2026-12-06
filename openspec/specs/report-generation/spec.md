# report-generation Specification

## Purpose

定义报告生成的会话状态窗口、生成后的状态迁移，以及报告请求失败或仍在生成时对用户的可见反馈，避免报告请求静默失败。

## Requirements

### Requirement: Generate reports from active collection states

会话处于 `COLLECTING`、`CLARIFYING`、`REVIEWING` 或 `LISTENING` 时，系统 SHALL 允许用户请求阶段/最终/变更报告。报告成功生成后，会话 MUST 迁移到 `REPORT_READY`；已处于 `REPORT_READY` 的会话再次生成报告时不得因状态迁移失败。

#### Scenario: Report from CLARIFYING succeeds

- **GIVEN** 会话处于 `CLARIFYING`，且存在未决澄清
- **WHEN** 用户请求阶段报告
- **THEN** 报告请求完成并创建不可变快照
- **AND** 会话状态变为 `REPORT_READY`
- **AND** 报告可在列表中查看

#### Scenario: Report from LISTENING succeeds

- **GIVEN** 会话处于 `LISTENING`
- **WHEN** 用户请求报告
- **THEN** 报告请求完成并创建快照
- **AND** 会话状态变为 `REPORT_READY`

#### Scenario: Report while already report-ready

- **GIVEN** 会话已处于 `REPORT_READY`
- **WHEN** 用户请求同类型的新版本报告
- **THEN** 报告成功生成
- **AND** 不因重复进入 `REPORT_READY` 而失败

### Requirement: Report generation failure is visible

报告生成失败时，系统 SHALL 将报告请求标记为 `FAILED`，记录错误码，并且 MUST NOT 创建可被当作成功报告的伪快照。客户端 MUST 展示失败状态和错误码，而不是静默显示“暂无报告”。

#### Scenario: State transition failure is reported

- **GIVEN** 报告生成过程中发生状态迁移错误
- **WHEN** 客户端查询报告请求状态
- **THEN** 请求状态为 `FAILED`
- **AND** 返回错误码
- **AND** 报告列表不出现该失败请求对应的快照

#### Scenario: Client shows failure feedback

- **GIVEN** 客户端轮询到报告请求 `FAILED`
- **WHEN** 轮询结束
- **THEN** 客户端展示失败提示与错误码
- **AND** 保留刷新报告列表的入口

### Requirement: Report request progress is observable

报告请求异步执行期间，客户端 SHALL 能通过报告请求状态区分 `QUEUED`、进行中、`SUCCEEDED` 与 `FAILED`。轮询达到等待上限仍未完成时，客户端 MUST 提示报告仍在生成并可稍后刷新，不得把未完成当成成功或失败。

#### Scenario: Still generating after client wait window

- **GIVEN** 报告请求在客户端等待窗口内未完成
- **WHEN** 等待结束
- **THEN** 客户端提示“报告仍在生成，请稍后刷新”
- **AND** 不展示空的成功报告

### Requirement: Existing reports remain readable

报告生成状态修复 MUST NOT 改变已生成报告的列表、Markdown 预览与下载行为；已有 `READY` 快照 MUST 继续可读取。

#### Scenario: Existing ready report remains downloadable

- **GIVEN** 会话已有 `READY` 报告快照
- **WHEN** 用户查看列表并下载 Markdown
- **THEN** 列表仍返回该报告
- **AND** Markdown 内容与快照一致
