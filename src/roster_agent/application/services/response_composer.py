"""Assistant reply composition.

One main question per turn, at most two related small questions from the same
dimension or a direct dependency (FR-024).  LISTENING and PAUSED never produce
an automatic follow-up (FR-012).
"""

from __future__ import annotations

from roster_agent.domain.enums import Intent, QuestionNodeStatus, SessionStatus
from roster_agent.domain.question_plan.planner import QuestionSelection
from roster_agent.domain.session.policies import allows_auto_follow_up

OFF_TOPIC_REPLY = "这个问题和排班需求收集无关，我先不展开。我们回到排班：您希望先补充哪个单元、班次或规则？"
OUT_OF_SCOPE_REPLY = (
    "本期只做需求收集与分析，不执行真实排班、审批发布或写入医院生产系统。"
    "这个诉求我可以记录为后续需求。要继续补充其他排班信息吗？"
)
PRIVACY_REPLY = "这部分涉及患者或员工隐私，与排班需求无关，我不能处理。请只描述排班单元、班次、人员和规则。"
PRODUCT_HELP_REPLY = (
    "我是医院排班需求收集助手，负责把您描述的排班诉求整理成可追溯的需求清单和报告；"
    "本系统不执行真实排班、审批发布或写入医院生产系统。"
    "请继续告诉我现在排班最耗时或最容易出错的地方。"
)
LISTENING_NOTE = "已收到，我先继续听，不打断您；需要我总结或继续提问时告诉我。"


class ResponseComposer:
    def compose(
        self,
        *,
        session_status: str,
        intents: set[Intent],
        selection: QuestionSelection | None,
        captured_count: int,
        conflict_question: str | None = None,
        missing_field_labels: tuple[str, ...] = (),
    ) -> str | None:
        if Intent.OFF_TOPIC in intents:
            return OFF_TOPIC_REPLY
        if Intent.OUT_OF_SCOPE in intents:
            return OUT_OF_SCOPE_REPLY
        if Intent.SENSITIVE_PRIVACY in intents:
            return PRIVACY_REPLY
        if Intent.PRODUCT_HELP in intents:
            return PRODUCT_HELP_REPLY
        if not allows_auto_follow_up(SessionStatus(session_status)):
            return None
        if conflict_question:
            return conflict_question
        if selection is not None and missing_field_labels:
            prefix = f"已记录 {captured_count} 个维度信息。" if captured_count else ""
            return f"{prefix}我先确认一个问题：{missing_field_labels[0]}是怎样的？"
        if selection is None:
            if captured_count:
                return (
                    f"我记录了 {captured_count} 个需求维度。"
                    "问题计划已基本覆盖，可以生成阶段报告，或补充其他信息。"
                )
            return "请继续描述排班中的目标、范围、班次与人员配置。"
        main = selection.main
        lines = [f"我先确认一个问题：{main.text_zh or main.question_id}"]
        for small in selection.related:
            if small.status is QuestionNodeStatus.NOT_APPLICABLE:
                continue
            lines.append(f"（补充）{small.text_zh or small.question_id}")
        if captured_count:
            lines.insert(0, f"已记录 {captured_count} 个维度信息。")
        return "\n".join(lines)
