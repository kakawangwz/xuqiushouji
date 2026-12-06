# Design

## Context

- 现行宪章：`.specify/memory/constitution.md`（v1.0.1）。
- `openspec/config.yaml` 规定 OpenSpec 是唯一变更入口，`.specify/` 是“历史基线，只读不动”。
- 宪章自身第 164 行规定修订只能走 `/speckit-constitution`。
- 本 change 需要在不破坏历史文件的前提下，让宪章成为 OpenSpec 可管理的活文档，并承载自动确认例外。

## Goals / Non-Goals

**Goals:**

- 确立 `openspec/constitution.md` 为唯一生效宪章，版本 `2.0.0`。
- 把自动确认例外、对话纠正路径、自动确认评测门禁写入新宪章。
- 更新 README 与 OpenSpec config 的引用，消除“两套宪章、两个修订入口”的歧义。
- 保留 `.specify/memory/constitution.md` 原样作为历史基线，不回写、不删除。

**Non-Goals:**

- 不实现自动确认代码、迁移或测试（由 `add-auto-confirm-and-discrepancy` 承担）。
- 不迁移或删除 `.claude/skills/speckit-*`；这些是历史工具，OpenSpec 是唯一入口。
- 不修改产品需求、API、SSE、数据库或 Prompt。

## Decisions

### D1. 宪章放在 `openspec/constitution.md`，而不是 `openspec/specs/`

- 理由：宪章是治理文档，不是可被 delta spec 修改的产品能力；放进 `specs/` 会让它被当作 capability 参与 `openspec list --specs` 与归档流程。
- 备选：`openspec/config.yaml` 内嵌（拒绝：篇幅长、不可读）；`openspec/specs/governance/spec.md`（拒绝：治理不是产品行为，会造成 capability 语义混乱）。

### D2. 新宪章声明“取代”旧文件，旧文件保持只读

- 新文件顶部写明：本文件自 2026-12-04 起取代 `.specify/memory/constitution.md`；旧文件仅作历史基线。
- 不修改旧文件，避免违反 OpenSpec 的只读约束，也保留审计线索。
- README 与 `openspec/config.yaml` 只引用新路径；旧路径不再出现在主文档中。

### D3. 修订流程改为 OpenSpec change

- 后续宪章修订通过 OpenSpec change 的 proposal/design/review 完成，delta 写入 `openspec/constitution.md` 本身。
- `/speckit-constitution` 不再作为主流程；旧 skill 保留但标注为历史。
- 理由：与“OpenSpec 唯一变更入口”一致；避免两个流程对同一文件写入。

### D4. 本次宪章修订内容限定为三处

1. 原则 I：新增用户直述 `PAIN_POINT` / `GOAL` 的 `USER_STATEMENT` 自动确认例外；明确置信度只能阻止、不能导致自动确认；保留“严重错误确认 0”门禁。
2. 原则 VI：明确通过对话修正（产生新版本）属于“可纠正”路径。
3. 原则 VIII：新增自动确认误判评测门禁（自动确认的痛点/目标必须 100% 可定位来源，误确认 0）。
- 版本号从 `1.0.1` 升到 `2.0.0`（核心原则语义变化），并附 Sync Impact Report。

### D5. 配置与文档引用

- `README.md` 第 13 行宪章链接改为 `openspec/constitution.md`。
- `openspec/config.yaml` 的 context 增加：宪章位于 `openspec/constitution.md`；`.specify/` 为历史基线；宪章修订走 OpenSpec change。
- 不在本 change 更新 PRD/技术方案；它们的自动确认行为由后续 change 更新。

## Risks / Trade-offs

- [两套宪章并存造成误读] → 新文件顶部写“取代”声明；README/config 只指向新路径；旧文件不删除但不再被引用。
- [旧 speckit skill 仍写旧路径] → 在 README 与 config 中声明 OpenSpec 是唯一入口；旧 skill 视为历史工具，后续可单独归档。
- [治理变更与行为变更混在一起] → 本 change 只写宪章与引用，不写代码；行为变更拆到 `add-auto-confirm-and-discrepancy`。
- [自动确认例外被扩大解释] → 宪章原文限定类型、证据、无歧义、非差异、发送者本人；后续 delta spec 再细化。

## Migration Plan

1. 新建 `openspec/constitution.md`（v2.0.0，含三处修订与 Sync Impact Report）。
2. 更新 `README.md` 与 `openspec/config.yaml` 的引用。
3. 运行 `openspec validate migrate-constitution-to-openspec`，确认 change 结构有效。
4. 人工核对：旧文件未改动；新文件包含自动确认例外原文；README/config 无旧路径残留。
5. 回滚：删除 `openspec/constitution.md` 并恢复 README/config 两处引用；旧宪章未动，回滚无数据风险。

## Open Questions

- 无。旧 speckit skill 的归档不属于本 change。
