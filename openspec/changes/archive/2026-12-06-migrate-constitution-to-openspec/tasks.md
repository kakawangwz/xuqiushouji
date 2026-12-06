# Tasks

## 1. 迁移宪章

- [x] 1.1 新建 `openspec/constitution.md`，以现行宪章为基础，版本号改为 `2.0.0`，写入“本文件自 2026-12-04 起取代 `.specify/memory/constitution.md`”的声明；验证：`grep -n "2.0.0\|取代 .specify/memory/constitution.md" openspec/constitution.md` 有命中。
- [x] 1.2 在原则 I 写入 `USER_STATEMENT` 自动确认例外（限定 `PAIN_POINT`/`GOAL`、来源可定位、无歧义、非差异、发送者为用户本人；置信度只能阻止不能导致确认）；验证：`grep -n "USER_STATEMENT\|PAIN_POINT\|置信度只能阻止" openspec/constitution.md` 有命中。
- [x] 1.3 在原则 VI 写入“通过对话修正（产生新版本）属于可纠正路径”；在原则 VIII 写入自动确认误判评测门禁；验证：`grep -n "对话修正\|自动确认误判" openspec/constitution.md` 有命中。
- [x] 1.4 在新宪章末尾附 Sync Impact Report（版本变更 1.0.1 → 2.0.0、修改原则、后续 TODO）；验证：`grep -n "Sync Impact Report\|1.0.1 → 2.0.0" openspec/constitution.md` 有命中。

## 2. 更新引用

- [x] 2.1 更新 `README.md` 的宪章链接为 `openspec/constitution.md`，并在“关键设计约束（宪章）”附近说明新宪章取代旧文件；验证：`grep -n "openspec/constitution.md" README.md` 有命中，且 README 不再把 `.specify/memory/constitution.md` 作为主链接。
- [x] 2.2 更新 `openspec/config.yaml` 的 context：宪章位于 `openspec/constitution.md`，`.specify/` 为历史基线，宪章修订走 OpenSpec change；验证：`grep -n "openspec/constitution.md" openspec/config.yaml` 有命中，`openspec list --json` 仍返回 root。

## 3. 校验与回滚确认

- [x] 3.1 运行 `openspec validate migrate-constitution-to-openspec`，确认 change 结构通过；验证：命令退出码为 0。
- [x] 3.2 确认旧宪章未被修改；验证：`git diff -- .specify/memory/constitution.md` 无输出。
- [x] 3.3 人工核对新宪章的自动确认例外与已确认口径一致（类型、证据、无歧义、非差异、发送者本人、制度核验不受影响）；验证：在 change 的 review 记录中逐条勾选。

## Workflow follow-up

- 在后续 change `add-auto-confirm-and-discrepancy` 中实现自动确认，并引用本宪章条款。
- 项目评审通过后归档本 change。
