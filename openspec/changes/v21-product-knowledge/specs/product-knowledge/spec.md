# Spec Delta

## Purpose

约束产品能力信息的检索和引用，使 Agent 能回答有依据的问题并将未知能力交给产品/技术人员核实。

## ADDED Requirements

### Requirement: Product knowledge has review metadata
可供 Agent 使用的产品知识 SHALL 记录版本、来源、审核人、适用条件和有效期限。

#### Scenario: Knowledge is expired
- **WHEN** 检索到的条目已过有效期
- **THEN** 系统不得将其作为当前产品能力依据
- **AND** 可创建产品方待核实事项

### Requirement: Supported answer preserves citation
基于产品知识回答能力问题时，系统 SHALL 保存所引用的知识条目及版本，并与客户事实分离。

#### Scenario: Supported product question
- **WHEN** 有有效审核条目支持客户问题
- **THEN** Agent 可据此回答并留存引用
- **AND** 不把产品说明记录成客户提出的需求

### Requirement: Unsupported capability is not promised
检索不到充分有效依据时，系统 SHALL 将能力问题标为待核实且不得生成确定性产品承诺。

#### Scenario: No approved answer exists
- **WHEN** 没有适用的已审核知识条目
- **THEN** Agent 告知客户需要进一步核实
- **AND** 建立关联责任角色的待跟进事项
