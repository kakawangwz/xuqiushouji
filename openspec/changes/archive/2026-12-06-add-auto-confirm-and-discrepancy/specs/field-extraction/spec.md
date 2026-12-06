# Spec Delta

## MODIFIED Requirements

### Requirement: Extract non-numeric pain points and goals

系统 SHALL 在用户描述现状问题、业务痛点或目标但没有数字时，抽取为痛点或目标需求候选。抽取结果的原文 MUST 能在脱敏用户消息中定位。候选默认不得自动确认；例外：用户本人直述、无歧义、非差异更新且来源可定位的 `PAIN_POINT` / `GOAL`，可按 `USER_STATEMENT` 自动确认。

#### Scenario: Manual scheduling pain point is captured

- **GIVEN** 用户发送“我们现在是手工排班，很费时间且难度大”
- **WHEN** 本轮解析完成且该字段无歧义
- **THEN** 系统形成一条痛点类需求
- **AND** 其来源原文包含该用户表述
- **AND** 该需求按 `USER_STATEMENT` 自动确认，确认人为消息发送者

#### Scenario: Ambiguous pain point is not auto-confirmed

- **GIVEN** 用户描述痛点但包含歧义或字段置信度为 LOW
- **WHEN** 本轮解析完成
- **THEN** 需求处于待澄清或待确认状态
- **AND** 不产生 `USER_STATEMENT` 确认记录

#### Scenario: Non-requirement chatter is not captured

- **GIVEN** 用户发送纯问候、纯控制指令、跑题或敏感消息
- **WHEN** 本轮解析完成
- **THEN** 系统不因本需求创建痛点类需求

## ADDED Requirements

### Requirement: Distinct unscoped pain points and goals remain separate

系统 MUST NOT 仅因两个自由文本痛点/目标属于同一维度且 scope 为空，就把它们合并为同一条需求。没有显式 `MODIFY_REQUIREMENT` 或需求引用时，系统 SHALL 为新痛点/目标创建独立需求；结构化字段在同 scope 同字段下的更新仍可追加版本。

#### Scenario: Two different pain points create two requirements

- **GIVEN** 已记录痛点“手工排班很费时间”
- **WHEN** 用户新增“夜班不公平，大家意见很大”
- **THEN** 系统创建第二条独立痛点需求
- **AND** 第一条痛点仍保留在当前台账和报告中

#### Scenario: Explicit modify appends to the target

- **GIVEN** 用户明确说“把刚才手工排班那条改成还依赖 Excel”
- **WHEN** 系统解析到 `MODIFY_REQUIREMENT` 并唯一解析目标
- **THEN** 系统向该需求追加新版本
- **AND** 不创建重复需求

#### Scenario: Structured same-scope update still appends

- **GIVEN** 同一组织单元、同一班次的 `minimum_staff` 已存在
- **WHEN** 用户在无显式修改意图的情况下把该字段值改为新值
- **THEN** 系统按现有 scope 合并规则追加版本
- **AND** 该更新进入差异确认流程
