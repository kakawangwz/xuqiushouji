# Proposal

## Why

本地 Web 验证台目前每次打开都要输入账号密码（`/login` + `POST /auth/login`），而生产形态没有 Web、只有 HTTP 服务。为了让本机验证“点链接直接用”，同时保留真实 Principal、租户隔离与 RLS，需要新增一个**仅限本机/测试环境**的密码less 登录入口，并支持在演示账号之间切换。

## What Changes

- **新增 dev-only 认证路由**（仅在 `APP_ENV in {local, test}` 且 `AUTH_MODE=local` 时挂载）：
  - `POST /auth/dev-login`：接收可选 `subject`，为本地演示账号签发真实 JWT 与 HttpOnly cookie；不校验密码。
  - `GET /auth/dev-users`：返回可切换的演示账号列表（subject + display_name）。
  - 生产/预发不注册该路由，OpenAPI 中也不出现。
- **新增本地设置**：
  - `DEV_AUTO_LOGIN_DEFAULT_SUBJECT`（默认 `wang.nurse`）
  - `DEV_AUTO_LOGIN_SUBJECTS`（逗号分隔 allowlist，默认六个种子演示账号）
  - 非 allowlist 的 subject 返回 403；不存在的用户/无 active membership 返回 401。
- **`AuthService` 增加 `dev_login(subject)`**：查找本地用户与 active membership，复用现有 `_issue_token`；写 `auth.dev_login` 审计（subject、tenant、request_id、source_ip），不记录密码。
- **前端移除密码登录**：
  - 删除 `LoginPage`、`/login` 路由与 `RequireAuth` 的登录跳转。
  - `AuthProvider` 启动时：有 token → `/auth/me`；无 token → 自动 `devLogin()`；失败显示“本地自动登录不可用”错误页。
  - 支持 `?as=<subject>`（例如 `http://localhost:5173/sessions?as=zhao.policy`）；默认使用 `DEV_AUTO_LOGIN_DEFAULT_SUBJECT`。
  - 顶部“退出”改为“切换用户”下拉；切换时清 token、重新 dev-login，不跳登录页。
- **保留 `POST /auth/login`** 给 HTTP 客户端、脚本与现有测试；生产认证（local 密码/OIDC）完全不变。
- **e2e 调整**：所有用例改为直接 `goto("/sessions")` 或 `goto("/sessions?as=...")`；删除登录表单可访问性用例，新增“直链进入 + 切换用户”用例。
- **文档**：README 增加本地直链与 `?as=` 用法；演示账号表区分“Web 可切换账号 / API 密码”；`docs/api.md` 标注 dev-only 端点；`docs/architecture.md` 更新认证说明。

## Capabilities

### New Capabilities

- 无。本 change 只改本地验证台与 dev-only 认证入口，不新增生产产品能力；`.openspec.yaml` 设置 `skip_specs: true`。

### Modified Capabilities

- 无。生产认证、租户隔离、RBAC、RLS、`/auth/login` 契约均不变。

## Traceability

- 这是本地验证台工具变更，不对应 PRD/基线 spec 的产品需求。
- 仍遵守宪章 V（租户隔离/隐私）与“入站先认证”的技术约束：dev-login 签发真实 token，principal 仍从数据库成员关系解析，RLS 仍设置 tenant_id。
- 生产 HTTP 服务的认证路径与 REST 契约不变。

## Impact

- 后端：新增 `apps/api/routers/dev_auth.py`；`apps/api/main.py` 条件挂载；`infrastructure/auth/service.py` 增加 `dev_login`；`config/settings.py` 增加 dev 设置；`apps/api/routers/auth.py` 保持不变。
- 前端：`shared/auth/AuthProvider.tsx`、`app/App.tsx`、`features/sessions/SessionListPage.tsx`、`shared/api/client.ts`、`shared/api/types.ts`；删除 `LoginPage`。
- 测试：后端 dev 路由安全测试（local/test 可用，staging/production 404，allowlist 403）；前端 AuthProvider/SessionListPage 单测；e2e 直链/切换用户。
- 文档：README、`docs/api.md`、`docs/architecture.md`、`.env.example`。
- 数据库：无迁移；不新增运行时依赖。

## Dependencies

- 独立于 change 1–4；与 `simplify-http-surface-and-web-harness` 都会修改前端 `App/AuthProvider/SessionListPage/e2e`，建议在 change 5 之后 apply，或先 apply 本 change 再让 change 5 rebase。
- 不改变 change 2–5 的归档顺序；本 change 可单独归档。

## Non-goals

- 不删除或修改 `/auth/login`；生产/HTTP 客户端仍使用密码或 OIDC。
- 不引入 `AUTH_MODE=none` 或绕过 token/principal/RLS 的认证旁路。
- 不支持共享测试服务器/公网 magic link；本 change 只针对本机 `APP_ENV=local`（测试环境可用）。
- 不改变角色、scope、租户成员关系模型；不新增演示用户。
- 不做前端生产构建的访问控制承诺；安全边界由后端“不注册 dev 路由”保证。
