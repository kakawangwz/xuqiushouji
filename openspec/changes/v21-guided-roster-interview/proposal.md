# Proposal

## Why

现有 QuestionPlan 主要围绕字段补齐和预设问题推进，无法实现 V2.1 SOP 要求的灵活六阶段访谈、主题切换、复述纠正和针对真实场景的递进追问。

## What Changes

- 新增六阶段作为覆盖主线的访谈编排和维度状态。
- 模型提出分析与建议问法，领域策略校验证据、缺口、冲突和追问预算后决定动作。
- 建立排班场景专家标注样例及自然度、错误归因、追问质量评测。
- 允许明确事实自然复述后继续，不等待逐维度确认。

## Capabilities

### New Capabilities

- `guided-roster-interview`: 排班售前访谈阶段、维度覆盖和动态对话策略。

### Modified Capabilities

None.

## Impact

依赖 Interview API 和 Fact Ledger。影响访谈模板、模型分析 DTO、提示词、编排服务和评测集。只使用排班访谈内容，SOP 中其他临床产品示例不进入访谈脚本。
