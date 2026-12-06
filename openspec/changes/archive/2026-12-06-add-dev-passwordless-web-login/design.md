# Design

## Context

- 当前 Web 登录：`AuthProvider` → `/login` → `POST /auth/login`（argon2 密码）→ JWT + `roster_session` cookie + localStorage Bearer；`/auth/me` 解析 Principal。
- 生产形态没有 Web，只有 HTTP 服务；Web 是本地验证台。
- 后端已有 `AuthService._issue_token`、`request_context`、RLS `app.tenant_id` 注入；dev-login 应复用这些，不绕过认证链路。
- `apps/api/main.py` 是 `create_app()` 工厂，路由在启动时固定；适合条件挂载 dev 路由。
- 前端 `AuthProvider` 当前暴露 `login/logout`；`SessionListPage` 顶部有“退出”。

## Goals / Non-Goals

**Goals:**

- 本地/测试环境点链接直接进入，无需密码。
- 支持 `?as=<subject>` 与顶部“切换用户”下拉，覆盖六个种子演示账号。
- dev-login 仍签发真实 JWT、解析真实 Principal、设置租户上下文；RLS/RBAC 不变。
- 生产/预发不注册 dev 路由，OpenAPI 不出现。
- 保留 `/auth/login` 给 HTTP 客户端与现有测试。

**Non-Goals:**

- 不支持共享测试服务器或公网 magic link。
- 不引入 `AUTH_MODE=none` 或认证旁路。
- 不修改角色/scope/成员关系模型，不新增演示用户。
- 不改变生产认证（local 密码/OIDC）与 `/auth/login` 契约。

## Decisions

### D1. 独立 dev 路由，条件挂载

- 新增 `apps/api/routers/dev_auth.py`，提供：
  - `POST /auth/dev-login`（body `{subject?: string}`）
  - `GET /auth/dev-users`
- `apps/api/main.py` 仅在 `settings.dev_auto_login_allowed` 为真时 `include_router(dev_auth.router, prefix="/api/v1")`。
- `dev_auto_login_allowed` 属性 = `app_env in {"local","test"} and auth_mode == "local"`。
- 选择条件挂载而不是端点内 404：生产 OpenAPI 完全不暴露该端点，减少误用面。
- 备选：在 `auth.py` 内加端点并运行时判断（拒绝：生产 OpenAPI 仍列出，容易误以为可用）。

### D2. allowlist 与默认账号

- 新增设置：
  - `dev_auto_login_default_subject: str = "wang.nurse"`
  - `dev_auto_login_subjects: list[str]`，默认六个种子账号；支持逗号分隔环境变量。
- `model_validator` 校验默认账号必须在 allowlist 中，否则启动失败。
- `POST /auth/dev-login`：
  - subject 未提供时用默认账号；
  - subject 不在 allowlist → 403 `DEV_SUBJECT_NOT_ALLOWED`；
  - 用户不存在/禁用/无 active membership → 401（复用 `AuthError`）。
- `GET /auth/dev-users` 返回 allowlist 中可解析的 `{subject, display_name}`，供前端下拉。
- 备选：任意本地用户都可登录（拒绝：allowlist 更小、更可审计）。

### D3. AuthService.dev_login 复用真实认证

- `AuthService.dev_login(subject) -> (token, ttl, display_name)`：
  - `references.user_by_external_identity("local", subject)`；
  - 检查用户 active；
  - 设置 `app.user_id` 读取 `tenant_memberships` 自读策略；
  - 取第一个 active membership；
  - 复用 `_issue_token` 签发真实 JWT。
- 不校验密码；不创建新用户；不改变 membership/roles/scopes。
- 路由设置同样的 `roster_session` HttpOnly cookie（`secure=settings.cookie_secure`, `samesite=lax`），返回 `{access_token, expires_in, subject}`。
- 审计 `auth.dev_login`：tenant、actor、subject、request_id、source_ip；不记录 token/password。
- 备选：在路由里直接拼 token（拒绝：重复 claim 逻辑，易与正式认证漂移）。

### D4. 前端自动登录与切换用户

- `AuthProvider` 状态：`me`、`loading`、`users`、`currentSubject`、`error`。
- 启动流程：
  1. 解析 URL `?as=<subject>`；若存在，清 token、调用 `devLogin(subject)`、设置 token/me/users，并用 `history.replaceState` 去掉 `as` 参数。
  2. 否则若有 token，调用 `/auth/me`；同时拉 `/auth/dev-users`，按 `me.display_name` 匹配 `currentSubject`。
  3. 否则调用 `devLogin()` 默认账号。
  4. 任一失败：设置 `error`，不重定向；`RequireAuth` 显示“本地自动登录不可用”错误卡片 + 重试按钮。
- `switchUser(subject)`：清 token、清 query cache（由调用方或 provider 处理）、`devLogin(subject)`、更新 me/currentSubject；建议切换后导航回 `/sessions`，避免新用户无权限访问当前工作区。
- `SessionListPage`：把“退出”改成 `Select`（或 Dropdown）展示 `users`，当前值 `currentSubject`；切换时调用 `switchUser`，并 `queryClient.clear()`。
- 删除 `LoginPage`、`/login` 路由、`AuthContext.login/logout`；前端 `api.login` 方法删除（后端 `/auth/login` 保留）。
- 备选：保留登录页但预填账号密码（拒绝：仍是密码登录，密码进 bundle）。
- 备选：在 URL 里放 token（拒绝：token 进历史/日志；`?as=` 只放 subject）。

### D5. 保留后端密码登录

- `POST /auth/login`、`AuthService.login_local`、OIDC 路径不变。
- 现有后端契约/安全测试继续使用密码登录。
- 前端不再调用它；README 说明“Web 直链 / API 密码”两种方式。

### D6. e2e 与可访问性

- 新增 `frontend/tests/e2e/auth.ts`：`gotoApp(page, subject?)` 打开 `/sessions?as=...` 或 `/sessions`，等待会话列表。
- 所有现有 e2e 删除 `goto("/login")` + 填账号密码步骤，改用 `gotoApp`。
- 原“登录表单可访问性”用例改为“直链进入会话列表 + 切换用户下拉可键盘操作”。
- 角色相关用例（如 POLICY_VERIFIER / TENANT_ADMIN）使用 `?as=zhao.policy` / `?as=admin.tenant`。
- CI e2e 需 `APP_ENV=test`（或 local）且 `AUTH_MODE=local`，dev 路由才会挂载。

### D7. 安全与运维

- dev 路由只在 local/test + local auth 下注册；生产/预发无路由、无 OpenAPI 条目。
- allowlist 限制可登录 subject；仍走真实 Principal、租户成员关系与 RLS。
- 审计 `auth.dev_login`；日志白名单不记录 token/password。
- 建议本地服务绑定 `127.0.0.1`；本机第三方仍可 impersonate 演示账号，这是本地验证台的已知边界。
- 启动日志打印 `dev_auto_login=true/false`，便于确认环境。
- 备份/迁移无影响；无数据库迁移。

## Risks / Trade-offs

- [dev 路由误挂到生产] → `dev_auto_login_allowed` 条件挂载 + 生产 app 测试断言 404/OpenAPI 无条目。
- [本地他人可 impersonate 演示账号] → 仅本机/测试、allowlist、建议绑定 localhost；文档标注非生产。
- [前端自动登录死循环] → 单次尝试 + 错误卡片 + 手动重试；不自动轮询。
- [切换用户后缓存串数据] → `switchUser` 清 token + `queryClient.clear()` + 回 `/sessions`。
- [当前 subject 无法从 `/auth/me` 获取] → `/auth/dev-users` + `me.display_name` 匹配；`?as=` 时由 URL 确定。
- [e2e APP_ENV 配置不一致] → 文档/CI 明确 e2e 使用 local 或 test。
- [与 change 5 前端文件冲突] → 建议 change 5 之后 apply，或本 change 先 apply 后让 change 5 rebase。

## Migration Plan

1. 新增 settings（default subject + allowlist）与 `AuthService.dev_login`；单元测试 token/allowlist/membership。
2. 新增 dev 路由并条件挂载；测试 local/test 可用、staging/production 404、OpenAPI 不含。
3. 前端 `AuthProvider` 自动登录/`?as=`/切换用户；删除 LoginPage；更新 SessionListPage/App。
4. 更新 e2e helper 与用例；移除登录表单用例。
5. 更新 README/API/architecture/.env.example。
6. 跑后端 `pytest/ruff/pyright`、前端 `lint/typecheck/test:unit/build`、e2e（APP_ENV=test）、`openspec validate --strict`。
7. 回滚：移除 dev 路由挂载与前端自动登录，恢复 LoginPage；`/auth/login` 未动，无数据迁移。

## Open Questions

- 无。共享测试环境的 magic link 明确不在本 change。
