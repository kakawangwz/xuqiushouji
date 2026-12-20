# Proposal

## Why

V2.1 允许售前访谈解释产品能力，但不允许把未经核实的能力变成客户承诺。当前项目没有带审核状态、版本和适用条件的产品知识能力。

## What Changes

- 新增产品知识条目的版本、来源、审核人、适用条件和有效期。
- 产品能力回答保留引用，无法检索到有效依据时登记待核实事项。
- 产品知识与客户事实、产品建议和模型推断分别记录。

## Capabilities

### New Capabilities

- `product-knowledge`: 审核产品知识、检索引用和无依据回答处理。

### Modified Capabilities

None.

## Impact

依赖 `v21-fact-ledger` 的事实来源和 FollowUp 能力。影响知识管理数据/API、模型上下文构造、回答验证和评测。初期不要求向量数据库。
