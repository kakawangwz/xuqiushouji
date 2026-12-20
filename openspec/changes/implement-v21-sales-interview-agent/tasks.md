# Tasks

## 1. 数据模型与迁移基础

- [ ] 1.1 为 Interview 和 Dimension 定义领域枚举/实体并补充单元测试；验证 `uv run pytest tests/unit/test_interview_domain.py`
- [ ] 1.2 为 Fact 的类型、来源、确定性、约束强度定义严格 DTO；验证 `uv run pytest tests/unit/test_fact_models.py`
- [ ] 1.3 定义 FactRevision 与 Evidence 关联规则并测试证据引用校验；验证 `uv run pytest tests/unit/test_fact_revision.py`
- [ ] 1.4 定义 FollowUp 领域实体及状态迁移；验证 `uv run pytest tests/unit/test_follow_up_state.py`
- [ ] 1.5 增加 Interview/Dimension/Fact 及索引 Alembic additive 迁移；验证 `uv run alembic upgrade head` 与 `uv run python -m roster_agent.config.migration_check`
- [ ] 1.6 为新增租户表配置组合外键和 RLS 策略；验证 `uv run pytest tests/integration/test_v21_rls.py`
- [ ] 1.7 添加旧 Requirement 到 Fact 的只读兼容映射；验证 `uv run pytest tests/integration/test_legacy_fact_mapping.py`

## 2. 事实台账与证据服务

- [ ] 2.1 实现客户陈述、修正、材料、产品知识、建议和推断的来源映射；验证 `uv run pytest tests/unit/test_fact_provenance.py`
- [ ] 2.2 实现 Fact 创建和来源证据持久化用例；验证 `uv run pytest tests/integration/test_fact_capture.py`
- [ ] 2.3 实现追加式事实修订并保留旧版本；验证 `uv run pytest tests/integration/test_fact_revision.py`
- [ ] 2.4 实现事实适用范围和规则强度校验；验证 `uv run pytest tests/unit/test_fact_scope.py`
- [ ] 2.5 实现待跟进创建、状态更新与责任角色记录；验证 `uv run pytest tests/integration/test_follow_up_service.py`
- [ ] 2.6 增加 Fact/FollowUp 读取 API DTO 和权限测试；验证 `uv run pytest tests/contract/test_v21_fact_api.py`

## 3. 访谈阶段与动态推进

- [ ] 3.1 定义六阶段及维度状态机；验证 `uv run pytest tests/unit/test_interview_state_machine.py`
- [ ] 3.2 为访谈模板增加阶段、适用范围和不适用配置校验；验证 `uv run pytest tests/unit/test_interview_template_v21.py`
- [ ] 3.3 实现访谈创建时的维度物化与场景裁剪；验证 `uv run pytest tests/integration/test_interview_dimensions.py`
- [ ] 3.4 扩展模型分析 DTO 表达证据、范围、歧义、冲突和建议动作；验证 `uv run pytest tests/unit/test_interview_analysis_dto.py`
- [ ] 3.5 实现领域动作裁决：明确事实自然复述，缺口/歧义/冲突才追问；验证 `uv run pytest tests/unit/test_interview_action_policy.py`
- [ ] 3.6 实现主题追问去重与预算耗尽后的待跟进处理；验证 `uv run pytest tests/unit/test_question_budget.py`
- [ ] 3.7 实现暂停、恢复、暂缓和结束用例；验证 `uv run pytest tests/integration/test_interview_resume.py`
- [ ] 3.8 增加六阶段对话回归样例并覆盖跨维度跳转；验证 `uv run pytest tests/evals/test_v21_interview_flow.py`

## 4. 幂等消息与 SSE API

- [ ] 4.1 为消息 request_id 增加唯一约束和重复提交读取逻辑；验证 `uv run pytest tests/integration/test_v21_message_idempotency.py`
- [ ] 4.2 实现会话版本校验和单会话消息串行事务；验证 `uv run pytest tests/integration/test_v21_message_order.py`
- [ ] 4.3 实现模型失败状态持久化和可重试恢复；验证 `uv run pytest tests/integration/test_v21_message_recovery.py`
- [ ] 4.4 实现消息端点 SSE message/status/done/error 事件；验证 `uv run pytest tests/contract/test_v21_sse_events.py`
- [ ] 4.5 确保持久化完整回复后再发送 SSE 分块；验证 `uv run pytest tests/integration/test_v21_sse_persisted_reply.py`
- [ ] 4.6 实现断线后访谈状态及最终回复查询恢复；验证 `uv run pytest tests/contract/test_v21_interview_resume_api.py`
- [ ] 4.7 补充新 API 的鉴权、DLP、长度限制和并发限制测试；验证 `uv run pytest tests/security/test_v21_interview_api.py`

## 5. 产品知识

- [ ] 5.1 定义 ProductStatement 版本、审核、有效期和适用条件 DTO；验证 `uv run pytest tests/unit/test_product_statement.py`
- [ ] 5.2 新增产品知识及审核状态数据库迁移；验证 `uv run alembic upgrade head` 与 `uv run pytest tests/integration/test_product_knowledge_schema.py`
- [ ] 5.3 实现有效知识检索及引用版本记录；验证 `uv run pytest tests/integration/test_product_knowledge_retrieval.py`
- [ ] 5.4 实现无充分依据时的待核实回复与 FollowUp；验证 `uv run pytest tests/integration/test_product_knowledge_fallback.py`
- [ ] 5.5 建立产品能力问答冻结评测集；验证 `uv run pytest tests/evals/test_product_knowledge_eval.py`

## 6. 交付物与阶段确认

- [ ] 6.1 定义 Deliverable 类型、状态、revision 和 source_version；验证 `uv run pytest tests/unit/test_deliverable_models.py`
- [ ] 6.2 新增 Deliverable 与 ConfirmationEvent 表及 RLS 迁移；验证 `uv run alembic upgrade head` 与 `uv run pytest tests/integration/test_v21_deliverable_schema.py`
- [ ] 6.3 实现共享事实快照构建器；验证 `uv run pytest tests/integration/test_deliverable_source_snapshot.py`
- [ ] 6.4 实现 PRD Markdown 编译和完整性检查；验证 `uv run pytest tests/integration/test_prd_compiler.py`
- [ ] 6.5 实现一页纸纪要模板和未决项保留；验证 `uv run pytest tests/integration/test_interview_brief.py`
- [ ] 6.6 实现现状泳道图生成及未核实节点标注；验证 `uv run pytest tests/integration/test_current_state_diagram.py`
- [ ] 6.7 实现三层需求清单及稳定需求 ID；验证 `uv run pytest tests/integration/test_layered_requirements.py`
- [ ] 6.8 实现四类交付物独立生成状态和按类型重试；验证 `uv run pytest tests/integration/test_deliverable_retry.py`
- [ ] 6.9 实现交付物清单、版本预览和下载 API；验证 `uv run pytest tests/contract/test_v21_deliverables_api.py`
- [ ] 6.10 实现 C1–C7 意见登记和材料版本关联；验证 `uv run pytest tests/integration/test_solution_confirmations.py`
- [ ] 6.11 验证沉默和模型输出不能自动确认阶段材料；验证 `uv run pytest tests/security/test_confirmation_provenance.py`

## 7. 上线切换与集成验收

- [ ] 7.1 增加 V2.1 端到端访谈到四类材料的集成测试；验证 `uv run pytest tests/integration/test_v21_end_to_end.py`
- [ ] 7.2 增加重复请求、进程重启和 SSE 断连恢复测试；验证 `uv run pytest tests/integration/test_v21_recovery.py`
- [ ] 7.3 更新 OpenAPI 契约文档及可执行示例；验证 `uv run pytest tests/contract/test_v21_openapi.py`
- [ ] 7.4 更新部署配置为单 FastAPI + PostgreSQL 的 V2.1 运行方式；验证 `docker compose -f deploy/compose/docker-compose.yml config`
- [ ] 7.5 编写旧 API/Worker 回滚窗口和数据对账步骤；验证 `uv run python -m roster_agent.config.migration_check`
- [ ] 7.6 执行新增访谈/事实单元测试回归并处理失败；验证 `uv run pytest tests/unit`
- [ ] 7.7 执行新增安全与契约测试回归并处理失败；验证 `uv run pytest tests/security tests/contract`
- [ ] 7.8 执行新增集成测试回归并处理失败；验证 `uv run pytest tests/integration`
- [ ] 7.9 执行代码质量检查并处理失败；验证 `uv run ruff check . && uv run pyright`
