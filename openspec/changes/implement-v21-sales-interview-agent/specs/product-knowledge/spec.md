# Spec Delta

## Purpose

为售前访谈中的产品能力回答提供受审核、可引用和可追溯的信息来源，降低无依据承诺。

## ADDED Requirements

### Requirement: Product knowledge is governed
可用于回答产品能力问题的知识条目 SHALL 记录内容版本、来源、审核人、适用条件和有效期。

#### Scenario: Expired knowledge is retrieved
- **WHEN** 检索结果已超过有效期或不适用于当前问题
- **THEN** 系统不得将其作为有效产品能力依据
- **AND** 将问题标记为待产品方核实

### Requirement: Product answers preserve provenance
基于产品知识生成的回答 SHALL 保留引用条目和版本，并与客户事实及产品建议分开记录。

#### Scenario: Supported capability is explained
- **WHEN** 有有效审核知识支持客户的问题
- **THEN** 系统可据此说明产品能力并记录引用
- **AND** 不将该说明写为客户提出的需求

### Requirement: Unsupported claims are deferred
当没有充分有效依据回答产品能力问题时，系统 SHALL 明确记录待核实事项且不得作出具体能力承诺。

#### Scenario: No sufficient source exists
- **WHEN** 检索不到适用的审核知识
- **THEN** 系统告知客户需进一步核实
- **AND** 创建关联问题与责任角色的待跟进事项
