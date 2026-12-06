# Tasks

## 1. 后端设置与 dev 登录服务

- [x] 1.1 在 `config/settings.py` 增加 `dev_auto_login_default_subject`、`dev_auto_login_subjects`（逗号分隔环境变量）与 `dev_auto_login_allowed` 属性（`app_env in {local,test}` 且 `auth_mode=local`）；校验默认 subject 在 allowlist 中；验证：新增 `tests/unit/test_dev_auth_settings.py`，覆盖默认值、逗号解析、默认不在 allowlist 时启动失败、production 时 `dev_auto_login_allowed=false`。
- [x] 1.2 在 `infrastructure/auth/service.py` 增加 `dev_login(subject)`：查找本地用户、校验 active、设置 `app.user_id`、取 active membership、复用 `_issue_token`；验证：新增 `tests/unit/test_dev_login.py`，覆盖成功签发、未知 subject、禁用用户、无 membership。

## 2. dev-only 路由

- [x] 2.1 新增 `apps/api/routers/dev_auth.py`：`POST /auth/dev-login`（subject 可选、allowlist 403、审计 `auth.dev_login`、设置 `roster_session` cookie、返回 token+subject）与 `GET /auth/dev-users`（allowlist 的可解析账号）；验证：新增 `tests/contract/test_dev_auth.py`，覆盖 200/403/401/审计/ cookie。
- [x] 2.2 在 `apps/api/main.py` 按 `settings.dev_auto_login_allowed` 条件 `include_router`；验证：新增 `tests/contract/test_dev_auth_production.py`，断言 staging/production 下 `/auth/dev-login`、`/auth/dev-users` 返回 404，且 `/openapi.json` 不含这两个路径。
- [x] 2.3 安全断言：dev-login 日志/审计不含 token、密码或消息正文；allowlist 外 subject 不能签发 token；验证：`uv run pytest tests/security -q` 与新增断言通过。

## 3. 前端自动登录与切换用户

- [x] 3.1 在 `shared/api/client.ts`/`types.ts` 增加 `devLogin(subject?)`、`devUsers()` 与响应类型；删除前端未使用的 `login`；验证：`npm run typecheck` 通过，新增 `frontend/src/shared/api/__tests__/devAuth.test.ts` 覆盖请求体/路径。
- [x] 3.2 重写 `AuthProvider`：启动时按 `?as=` → token → 默认账号的顺序自动登录；错误状态；`switchUser` 清 token 并重新 dev-login；暴露 `users`/`currentSubject`；验证：新增 `frontend/src/shared/auth/__tests__/AuthProvider.test.tsx` 覆盖直链、`?as=`、已有 token、失败重试、切换用户。
- [x] 3.3 `App.tsx` 删除 `/login` 与 `LoginPage`，`RequireAuth` 无登录时显示自动登录错误卡片；`SessionListPage` 顶部“退出”改为用户下拉，切换时 `queryClient.clear()` 并回 `/sessions`；验证：更新/新增前端单测，`npm run test:unit -- --run` 通过。

## 4. e2e

- [x] 4.1 新增 `frontend/tests/e2e/auth.ts` 的 `gotoApp(page, subject?)`，把所有 e2e 的 `goto("/login")` + 填账号密码改为直链/`?as=`；删除登录表单可访问性用例，新增“直链进入 + 切换用户下拉键盘操作”用例；验证：`npm run test:e2e`（`APP_ENV=test`、`AUTH_MODE=local`、demo seed）通过。
- [x] 4.2 确认角色用例（POLICY_VERIFIER/TENANT_ADMIN）通过 `?as=zhao.policy`/`?as=admin.tenant` 切换；验证：对应 e2e 用例通过。

## 5. 文档与门禁

- [x] 5.1 更新 `README.md` 本地启动说明（`http://localhost:5173/sessions`、`?as=`、切换用户）、演示账号表区分 Web/API、`docs/api.md` 标注 dev-only 端点、`docs/architecture.md` 认证说明、`.env.example` 增加 dev 设置；验证：文档中的本地链接与账号可用。
- [x] 5.2 跑后端 `uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest -q`；验证：通过。
- [x] 5.3 跑前端 `npm run lint && npm run typecheck && npm run test:unit -- --run && npm run build`；验证：通过。
- [x] 5.4 运行 `openspec validate add-dev-passwordless-web-login --strict`；验证：通过。

## Workflow follow-up

- 与 `simplify-http-surface-and-web-harness` 都修改前端 `App/AuthProvider/SessionListPage/e2e`；建议 change 5 先 apply，或本 change 先 apply 后让 change 5 rebase。
- 共享测试环境的 magic link 不在本 change；如需要另起 change。
- 项目评审通过后归档本 change。
