# Frontend — 三栏需求收集工作台

React 19 + TypeScript（strict）+ Vite + Ant Design 5 + TanStack Query + Zustand。

## 运行

```bash
npm install          # 首次运行会生成 package-lock.json，请提交
npm run dev          # http://localhost:5173，/api 代理到 http://localhost:8000
npm run lint
npm run typecheck
npm run test:unit
npm run test:e2e     # 需要后端运行：E2E_RUN=1 E2E_BASE_URL=http://localhost:5173
                     # Windows 本地默认使用系统 Edge（无需下载 Chromium）；CI 使用 Chromium
```

环境变量：

| 变量 | 默认 | 说明 |
|---|---|---|
| `VITE_API_BASE_URL` | `/api/v1` | API 前缀（开发走 Vite 代理） |

## 设计原则

- **后端是唯一事实源**：TanStack Query 持有 REST 快照；Zustand 只保存选中项、面板状态与输入草稿。
- **SSE 只做失效通知**：`fetch` + `ReadableStream` 发送 `Authorization`，携带 `Last-Event-ID` 重连，`reset_required` 时重新拉取快照；按 `event_seq` 去重。
- **三套属性分开显示**：需求类型 / 处理状态 / 制度核验状态分别用独立徽标；`AI_SUGGESTED` 优先级显式标注“未确认”。
- **版本冲突**：所有写操作携带 `expected_version` / `expected_session_revision` / `expected_question_plan_revision`；409 时提示重新核对，绝不静默覆盖。
- **桌面优先**：≥1024px 三栏；窄屏自动折叠为单列。

## 目录

```
src/
├── app/                 App、路由、QueryClient
├── features/
│   ├── sessions/        会话列表、场景选择器
│   ├── workspace/       三栏工作台
│   ├── requirements/    需求卡、详情、版本链、确认/撤回/状态命令、制度核验
│   ├── conversation/    消息流、输入、问题计划、对话控制
│   ├── analysis/        右侧理解面板、字段纠正、反馈
│   ├── conflicts/       冲突与待跟进
│   ├── reports/         报告生成、预览、复制
│   └── admin/           受控删除
└── shared/              API 客户端、SSE、类型、状态、徽标、鉴权
```
