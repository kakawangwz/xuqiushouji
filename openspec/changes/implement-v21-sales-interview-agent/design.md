# Design

## Context

当前仓库是模块化单体，但运行时由 FastAPI、Celery Worker、Redis 和 PostgreSQL 组成。会话以 Requirement、QuestionPlan、Evidence 和 ReportSnapshot 为核心。V2.1 将主模型改为 Interview、Dimension、Fact、Deliverable 和 ConfirmationEvent，并要求单 FastAPI 服务、SSE 消息接口及四类材料。

本设计按 V2.1 作为售前访谈主流程目标。现有租户/RLS、安全审计、DLP、模型适配、结构化输出和证据定位能力继续使用。旧数据在兼容迁移完成前保留，不能以 destructive migration 直接重建数据库。

## Goals / Non-Goals

**Goals:**

- 为新访谈主流程建立明确领域边界与可追溯事实生命周期。
- 让会话消息、事实和状态迁移在重启及客户端重试后保持一致。
- 将报告能力扩展为四种可独立生成、版本化的交付物。
- 为实现提供小步迁移和逐阶段验收路径。

**Non-Goals:**

- 自动排班、医院生产系统双向集成、自动法规判定。
- 自动生成原型、自动发送客户材料或无人审核发布正式 PRD。
- 本次变更中升级 Python、数据库或运行时依赖版本。

## Decisions

### 1. 在现有分层中引入新领域模型

新增 Interview、Dimension、Fact、FactRevision、FollowUp、ProductStatement、Deliverable、ConfirmationEvent 等领域实体及应用服务。现有 Requirement 和 ReportSnapshot 在迁移窗口继续可读，并通过受控映射供历史数据查询。新访谈写入 Fact 模型，不把来源、确定性和约束强度压入旧 Requirement 状态字段。

Alternative considered: 直接重命名或复用 Requirement 表。拒绝原因是旧状态/授权语义与 V2.1 事实语义不同，原地改写会损害历史兼容和审计解释。

### 2. 采用 additive 数据库迁移和显式切换

先新增 tenant-scoped 表、组合外键、索引和 RLS，再补数据映射与双读验证，最后由应用版本切换新访谈入口。迁移保持前向兼容并提供回滚步骤。旧表在回滚窗口内保留，清理不属于本变更的上线动作。

Alternative considered: 一次性替换旧 schema。拒绝原因是无法安全回滚且会丢失旧会话语义。

### 3. 以数据库事务和乐观版本控制串行处理会话

API 先以 request_id 幂等写入消息，再以会话版本/数据库锁确保单会话顺序。消息结果、事实修订、会话状态和最终助手消息按事务边界提交。模型失败记录可恢复状态，不提交半成品响应。先完整生成并落库，再以 SSE 分块发送已保存文本，保持客户端输出与持久化结果一致。

Alternative considered: 保留 Redis/Celery 后台任务链。V2.1 上线基线要求单 FastAPI 运行单元，MVP 不依赖独立 Worker。若同步模型调用在目标超时/并发测试中不达标，需单独评审架构变更，不在本 change 隐式引入队列。

### 4. 将对话策略、结构化理解和领域裁决分开

模型输出意图、事实候选、证据跨度、歧义/冲突和建议问法。应用/领域服务验证证据、槽位、范围、重复追问预算及状态后决定动作。六阶段仅提供覆盖主线，模板定义覆盖底线与适用范围，不决定每轮固定问题顺序。

Alternative considered: 让模型直接决定阶段迁移或写事实。拒绝原因是模型输出不能承担授权、状态机和事实来源裁决。

### 5. 四类交付物共享快照基础并独立版本化

Deliverable 保存类型、revision、源事实快照、内容、生成状态和审核/发送状态。Markdown PRD、纪要、需求清单和 Mermaid/文本泳道图各自使用模板和验证器。初期内容保存在 PostgreSQL，避免对象存储依赖。生成失败按类型重试，不覆盖已有成功版本。

Alternative considered: 延用单 ReportSnapshot 承载全部材料。拒绝原因是材料需要独立状态、版本和下载契约。

### 6. 阶段确认与事实表达分离

ConfirmationEvent 只记录 C1–C7 沟通意见、材料版本及责任信息。Fact 不需要客户逐条确认。沉默不产生确认事件，模型不得写入认可状态。

## Risks / Trade-offs

- [新旧领域模型并存增加短期复杂度] → 以明确映射和查询兼容测试覆盖迁移窗口，定义后续退役条件。
- [同步模型处理占用 API worker] → 设置并发上限、超时、数据库锁等待上限及负载验收门槛。
- [事实模型字段过宽导致口径不一致] → 固定枚举/Schema，扩展值仅用于受控场景，并为每种事实类型建立评测样例。
- [旧的确认和问题计划行为与新访谈流程冲突] → 新访谈入口使用 V2.1 流程；历史会话保持原语义，迁移时不重解释旧状态。
- [多材料快照内容不一致] → 一次生成请求固定一个事实快照 revision，各材料记录相同 source_version。

## Migration Plan

1. 新增领域 DTO、表结构及 RLS/Alembic 迁移，不改现有调用方。
2. 实现 Fact/Evidence/FollowUp 服务及单元、集成测试。
3. 新增 V2.1 Interview API 和 SSE 契约，保留既有 API 供旧会话和回滚窗口使用。
4. 实现六阶段编排、产品知识治理及回归评测。
5. 实现四类 Deliverable 与 C1–C7 确认事件。
6. 完成兼容验证、部署文档和数据对账后，将默认新会话切换到 V2.1。
7. 回滚时关闭 V2.1 新会话入口并部署上一兼容版本；新增数据保留，不执行破坏性回滚。旧 Worker/Redis 资源待独立确认稳定后再退役。

## Open Questions

- 无会改变当前规格或任务拆分的未决问题。运行容量阈值、保留期限和客户部署参数按 V2.1 第 22 节决策项在上线评审阶段确认。
