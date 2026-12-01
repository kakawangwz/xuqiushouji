# Design

## Context

见 `proposal.md` 的 Why。当前实现：

- `RequirementSummaryDto` 只有标题、状态、证据数量等，没有原话摘要。`src/roster_agent/application/dto/api_models.py:249-263`
- `RequirementService.summaries` 已经为每条需求加载证据列表以计算 `evidence_count`，可复用同一列表选 quote。`src/roster_agent/application/services/requirement_service.py:968-990`
- `Evidence` 有 `quote_redacted`、`source_message_id`、`requirement_version_no`、`evidence_type`；证据按 `created_at` 排序。`src/roster_agent/infrastructure/db/models/evidence.py:35-52`、`src/roster_agent/infrastructure/db/repositories/evidence_repository.py:17-26`
- 需求卡只渲染 `display_no + title`。`frontend/src/features/requirements/RequirementList.tsx:208-210`
- 报告已经渲染证据 quote；本 change 不改报告。`templates/reports/report.md.j2:69-72`
- 完整脱敏消息已保存在 `messages.content_redacted`；本 change 不再复制。`src/roster_agent/infrastructure/db/models/message.py:44-45`

## Goals / Non-Goals

**Goals:**

- 需求列表 API 返回可定位、已脱敏的原话摘要。
- 需求卡展示摘要，并可从卡片定位来源消息。
- 不新增持久化副本，不改变证据/权限规则。

**Non-Goals:**

- 不新增 `source_quote_redacted` 列或迁移。
- 不复制完整消息到需求表。
- 不改报告格式、抽取逻辑、状态机或确认流程。
- 不新增运行时依赖。

## Decisions

### D1. 读取时从证据派生，不新增持久化

- `RequirementSummaryDto` 增加 `source_quote: str | None` 与 `source_message_id: str | None`。
- 在 `RequirementService.summaries` 中复用已加载的 `evidences` 列表，筛选 `evidence_type == "USER_MESSAGE"` 且 `quote_redacted` 非空。
- 为什么：避免迁移与重复存储；证据本身就是“可定位原话”的权威来源；符合宪章 I 与数据最小化。
- 备选：在 `requirement_versions` 增加 `source_quote_redacted`（读取更快、消息删除后仍稳定，但重复存储/迁移/留存范围扩大）；本 change 不做，留作后续若 retention 需要。
- 备选：只返回 evidence_id，前端再拉详情（多一次请求、列表无法直接展示）；不采用。

### D2. Quote 选择规则

- 优先当前版本：`evidence.requirement_version_no == requirement.current_version` 的 `USER_MESSAGE` 证据。
- 同版本多条时取最新 `created_at`（列表已按 created_at 升序，取最后一条符合条件）。
- 当前版本没有时，回退到该需求最近一条 `USER_MESSAGE` 证据（历史版本），保证用户仍能看到来源。
- 完全没有 `USER_MESSAGE` 证据时返回 `None`；不使用 `AI_SUGGESTION` 或 `USER_CONFIRMATION` 作为“用户原话”。
- 为什么当前版本优先：摘要应支撑当前需求版本；历史回退避免用户编辑后卡片突然失去原话。
- 风险：用户编辑后当前版本可能没有新证据，回退到旧版本 quote，可能与最新标题不完全一致；卡片同时显示状态/版本，可接受；后续可增加“来源版本”字段。

### D3. 摘要长度与格式

- 纯函数 `quote_excerpt(text, limit=120)`：
  - 将连续空白（含换行）折叠为单个空格；
  - 去除首尾空白；
  - 超过 120 字符时截取前 120 字符并加 `…`；
  - 保留脱敏占位符（如 `[患者姓名]`）。
- 120 字符是展示上限，不是存储上限；完整 quote 仍在证据链/详情。
- 为什么 120：需求卡宽度 280–320px，约 3–4 行中文；避免卡片被长文本撑开。可后续做成配置。
- 备选：返回完整 quote 由前端截断（API 传输更多文本、列表可能变大）；不采用。

### D4. 需求卡展示与定位

- `RequirementList` 在标题下渲染 `source_quote`（带引号或引用样式），仅当非空；不改变现有徽标/筛选/点击卡片打开详情的行为。
- 增加“查看原话”按钮：
  - `event.stopPropagation()`，避免同时打开详情抽屉；
  - 调用新 prop `onLocateSource(source_message_id)`；
  - `WorkspacePage` 传入回调：`setSelectedMessage(id)`、`setCenterTab("conversation")`、`setRightTab("analysis")`。
- 为什么复用 `selectedMessageId`：与现有“证据链 → 定位来源消息”一致，避免新导航状态。
- 风险：如果来源消息不在当前加载的消息列表，定位可能失败/显示空；当前列表未分页，可接受；未来分页需按 id 拉取。
- 可访问性：quote 使用文本节点（React 自动转义），按钮有明确 `aria-label`；不要用 `dangerouslySetInnerHTML`。

### D5. 权限与脱敏

- 只在现有 `RequirementService.summaries/detail` 读取路径上工作；路由已做认证/授权/租户过滤，保持现状。
- quote 只来自 `Evidence.quote_redacted`（由脱敏后的 `messages.content_redacted` 切片生成）；不读取原文。
- 列表查询必须继续受 `tenant_id`/session 授权约束；新增字段不改变过滤条件。
- 测试覆盖：跨租户/无权限 403/404；脱敏占位符原样返回。

### D6. 性能

- `summaries` 当前每条需求查询一次证据；新增 quote 复用同一列表，不增加查询次数。
- 只对列表项做字符串截断，成本低。
- 若未来需求列表很大，可改为批量查询证据；本 change 不做。

### D7. 测试策略

- 单元：`quote_excerpt` 截断/空白折叠/占位符保留；选择规则（当前版本优先、历史回退、无证据为空）。
- 契约：`GET /sessions/{id}/requirements` 返回 `source_quote`/`source_message_id`；无证据为 null；跨租户 403/404。
- 前端组件：有 quote 渲染、无 quote 不渲染、长 quote 省略、点击“查看原话”触发回调且不打开详情。
- E2E：发送带痛点/规则的消息 → 需求卡显示原话摘要 → 点击“查看原话” → 对话区选中来源消息、右侧显示解析。
- 无报告测试变更（报告已有证据）。

## Risks / Trade-offs

- [Quote 是字段片段] 数字字段证据只覆盖值附近短语，不是整句 → 卡片展示该短语仍是用户原话；完整句子在对话/详情；若产品要求整句，后续可扩大 pain_point span 或读取 source message 的句子。
- [历史回退] 当前版本无证据时显示旧版本 quote → 与最新标题可能不完全对应 → 卡片保留版本/状态，后续可加“来源版本”。
- [N+1] 每条需求已有一次证据查询 → 复用不增加次数；列表规模增大时另做批量优化。
- [消息删除] 若受控删除清除消息正文，证据 quote 仍保留（FR-042 不删除证据）→ 卡片仍可展示；定位来源消息可能无正文，按钮应优雅处理空内容。
- [分页] 来源消息不在当前列表 → 定位失败；当前列表未分页，未来需按 id 拉取。
- [XSS] quote 来自用户文本 → 使用 React 文本渲染，禁止 HTML 注入。

## Migration Plan

- DTO additive 字段，无数据库迁移；旧前端忽略新字段。
- 发布：后端先发布（返回新字段），前端随后使用；或同版本发布。
- 回滚：回退后端/前端；数据库无变化。
- 兼容：`source_quote`/`source_message_id` 默认 null，不破坏现有客户端。

## Open Questions

- 无阻塞性开放问题。若后续需要“完整原话持久化”或“消息删除后仍可读”，另起 change 增加 `source_quote_redacted` 与留存策略。
