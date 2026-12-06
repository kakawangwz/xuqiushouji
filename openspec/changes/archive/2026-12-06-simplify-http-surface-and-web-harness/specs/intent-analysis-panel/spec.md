# Spec Delta

## REMOVED Requirements

### Requirement: Default to the latest user message analysis

**Reason**: 生产环境没有 Web 端，右侧“本轮意图理解”面板只用于本地演示；该能力随分析展示 API 一起删除。
**Migration**: 本地验证台改为展示对话、需求、冲突与报告；需要的分析事实仍保存在 `message_analyses` / `extracted_fields` 中，供内部处理与审计使用，不提供展示 API。

#### Scenario: Panel is no longer available

- **GIVEN** 本地验证台加载会话
- **WHEN** 用户查看工作区
- **THEN** 不存在“理解”tab 或分析面板
- **AND** 对话、需求、冲突与报告仍可使用

### Requirement: Pin a historical message analysis

**Reason**: 该交互只服务于已删除的分析面板。
**Migration**: 用户可通过对话与需求列表查看历史；来源证据定位仍保留在需求详情中。

#### Scenario: Historical analysis pin is unavailable

- **GIVEN** 用户点击一条历史用户消息
- **WHEN** 工作区响应
- **THEN** 不进入分析固定状态
- **AND** 不展示分析面板

### Requirement: Return to latest analysis

**Reason**: 该操作只服务于已删除的分析面板。
**Migration**: 无替代操作；对话区始终展示最新消息。

#### Scenario: Return-to-latest action is absent

- **GIVEN** 用户查看对话区
- **WHEN** 用户寻找“回到最新”操作
- **THEN** 不存在该分析操作
- **AND** 对话区按消息顺序展示

### Requirement: Reset pinned selection on session change

**Reason**: 分析固定状态随分析面板删除。
**Migration**: 会话切换只重置消息高亮/草稿等临时 UI 状态，不涉及分析固定。

#### Scenario: No cross-session analysis state

- **GIVEN** 用户在会话 1 查看过分析
- **WHEN** 用户打开会话 2
- **THEN** 不存在跨会话的分析固定状态
- **AND** 会话 2 正常加载自己的对话
