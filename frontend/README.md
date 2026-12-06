# Frontend — 本地验证工作台

React 19 + TypeScript（strict）+ Vite + Ant Design 5 + TanStack Query + Zustand。

> 生产环境是 HTTP-only 服务，不部署 Web UI。本前端只用于本地验证与演示：
> 需求详情为只读，分析展示/字段纠正/反馈已删除；右侧只保留冲突/跟进与报告。
> 聊天区会首次加载并自动翻页，展示完整消息历史，不截断为 25/50 条。
>
> 本地打开 `http://localhost:5173/sessions` 会自动使用 `wang.nurse`，不需要密码；
> `?as=zhao.policy` 可切换账号，顶部“切换用户”下拉也可切换。dev-login 仅在
> `APP_ENV=local|test` 且 `AUTH_MODE=local` 时由后端挂载。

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
- **版本冲突**：会话/冲突/报告等写操作携带 `expected_version` / `expected_session_revision` / `expected_question_plan_revision`；409 时提示重新核对，绝不静默覆盖。
- **只读需求详情**：确认、编辑、状态、撤回、制度核验均通过对话或 REST API 完成，Web 不提供按钮。
- **完整历史**：`useInfiniteQuery` 读取 `next_cursor`，首次自动加载所有页，按 `message_order` 去重排序；SSE 事件后重新获取全部页。
- **桌面优先**：≥1024px 三栏；窄屏自动折叠为单列。

## 目录

```
src/
├── app/                 App、路由、QueryClient
├── features/
│   ├── sessions/        会话列表、场景选择器
│   ├── workspace/       本地验证三栏
│   ├── requirements/    需求卡、只读详情、版本链、制度核验展示
│   ├── conversation/    消息流、输入、问题计划、对话控制
│   ├── conflicts/       冲突与待跟进
│   ├── reports/         报告生成、预览、复制
│   └── admin/           受控删除
└── shared/              API 客户端、SSE、类型、状态、徽标、鉴权
```
