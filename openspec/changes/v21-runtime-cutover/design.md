# Design

## Context

当前 compose 包含 PostgreSQL 和 Redis，运行方式有 API/Worker/Beat，且前端为本地验证工具。前置 V2.1 changes 提供新访谈 API、Fact、对话、知识、交付物和确认能力。

## Goals / Non-Goals

**Goals:** 在功能验收后切换到 V2.1 单服务部署，保留历史会话可读和明确回滚路径。

**Non-Goals:** 不在本 change 重新设计业务模型或删除历史数据库数据，不要求立即清理所有开发工具。

## Decisions

- 生产部署去除 Worker/Celery/Redis 必需依赖，开发环境可暂时保留辅助服务但不能成为 V2.1 核心路径依赖。
- 通过 API 版本/会话类型路由区分旧 Session 与新 Interview，不批量转换旧确认状态。
- 默认新建访谈切到 V2.1 前，要求前置 changes 的端到端、安全、恢复及材料测试全通过。
- 数据库版本采用前置兼容评测确定的部署基线，不执行原地向下迁移。
- 回滚通过部署上一版本并关闭新建 V2.1 入口实现，新增 V2.1 数据保留。

## Risks / Trade-offs

- [历史会话读取路径逐渐失效] → 在退役前验证只读兼容和导出，并记录保留期限。
- [移除队列后 API 资源压力上升] → 以单服务负载测试作为切换门禁。
- [生产与开发 Compose 配置不一致] → 提供明确 profile 和健康检查验证。

## Migration Plan

1. 验证所有前置 V2.1 change 已完成并通过集成门禁。
2. 在预发禁用 Worker/Redis，执行对话、报告/材料、恢复和负载验证。
3. 切换新会话默认 API，发布运维和回滚说明。
4. 观察窗口完成后再移除生产 Redis/Worker 配置；保留历史读取入口。
