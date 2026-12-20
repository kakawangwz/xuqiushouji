"""Deterministic Mock provider.

Used by every automated test and by the local demo (``LLM_PROVIDER=mock``).  It
implements a small rule-based extractor so the whole pipeline -- spans, field
status, intents, ambiguities -- can be exercised without a model endpoint.

Determinism matters: identical input always yields an identical proposal, which
is what makes the frozen evaluation suites meaningful.
"""

from __future__ import annotations

import re
import time
from typing import Any

from roster_agent.infrastructure.llm.base import LLMRequest, LLMResponse

_SHIFT_WORDS = {"夜班": "NIGHT", "白班": "DAY", "中班": "EVENING", "晚班": "EVENING"}


def _utf16_offset(text: str, index: int) -> int:
    return sum(2 if ord(char) > 0xFFFF else 1 for char in text[:index])


def _span(text: str, start: int, end: int) -> tuple[int, int]:
    return _utf16_offset(text, start), _utf16_offset(text, end)


def _message_body(user_content: str) -> str:
    """Extract the raw message from the delimited analyzer prompt.

    The orchestrator wraps the message in ``<<<MESSAGE_START>>>`` markers so a
    real model cannot confuse it with instructions.  The mock must analyse the
    body only, otherwise its UTF-16 offsets would refer to the wrapper while the
    validator checks them against ``content_redacted``.
    """
    start_marker = "<<<MESSAGE_START>>>"
    end_marker = "<<<MESSAGE_END>>>"
    if start_marker in user_content and end_marker in user_content:
        return user_content.split(start_marker, 1)[1].split(end_marker, 1)[0].strip("\n")
    return user_content


def _scope_for(text: str, *, shift: str | None = None) -> dict[str, Any]:
    scope: dict[str, Any] = {}
    for label in ("普通病区", "ICU", "急诊", "手术室", "门诊"):
        if label in text:
            scope["org_unit_label"] = label
            scope["org_unit_code"] = "WARD_GENERAL" if label == "普通病区" else label
            break
    if shift is None:
        shift = next((code for word, code in _SHIFT_WORDS.items() if word in text), None)
    if shift:
        scope["shift_code"] = shift
        scope["shift_label"] = next((word for word, code in _SHIFT_WORDS.items() if code == shift), shift)
    return scope


class MockProvider:
    name = "mock"
    model = "mock-roster-model-v1"

    def __init__(self, canned: dict[str, dict[str, Any]] | None = None) -> None:
        self._canned = canned or {}

    def analyze(self, request: LLMRequest) -> LLMResponse:
        started = time.perf_counter()
        body = _message_body(request.user_content)
        payload = self._canned[body] if body in self._canned else build_proposal(body)
        elapsed = int((time.perf_counter() - started) * 1000)
        return LLMResponse(
            payload=payload,
            provider=self.name,
            model=self.model,
            input_tokens=max(1, len(request.user_content) // 2),
            output_tokens=64,
            latency_ms=elapsed,
        )


def build_proposal(content: str) -> dict[str, Any]:
    fields: list[dict[str, Any]] = []
    ambiguities: list[dict[str, Any]] = []
    risk_flags: list[str] = []
    secondary: list[str] = []
    requirement_references = [
        {
            "display_no": display_no,
            "reference_reason": "用户在消息中明确引用该需求编号",
        }
        for display_no in sorted(set(re.findall(r"REQ-[0-9]{1,6}", content)))
    ]

    def add_field(
        *,
        dimension: str,
        field_code: str,
        match: Any,
        value: Any,
        value_type: str,
        unit_code: str | None,
        scope: dict[str, Any],
        constraint: str = "UNDETERMINED",
        confidence: str = "MEDIUM",
        field_ambiguities: list[str] | None = None,
    ) -> None:
        start, end = _span(content, match.start(), match.end())
        fields.append(
            {
                "dimension": dimension,
                "field_code": field_code,
                "raw_text": match.group(0),
                "raw_value": match.group(0),
                "normalized_value": value,
                "value_type": value_type,
                "unit_code": unit_code,
                "scope": scope,
                "constraint_type": constraint,
                "confidence_level": confidence,
                "source_start_utf16": start,
                "source_end_utf16": end,
                "ambiguities": field_ambiguities or [],
            }
        )

    # --- minimum staffing ---------------------------------------------------
    for pattern in (
        re.compile(
            r"(?P<shift>夜班|白班|中班|晚班)?[^，。；\n]{0,10}?至少\s*(?P<n>\d+)\s*(?:个|名)?\s*(?:护士|人员|人)"
        ),
        re.compile(r"最低\s*(?P<n>\d+)\s*(?:个|名)\s*(?:护士|人员|人)"),
    ):
        for match in pattern.finditer(content):
            shift_word = match.groupdict().get("shift")
            shift = _SHIFT_WORDS.get(shift_word) if shift_word else None
            number = int(match.group("n"))
            add_field(
                dimension="STAFFING_COVERAGE",
                field_code="minimum_staff",
                match=match,
                value=number,
                value_type="INTEGER",
                unit_code="PERSON_PER_SHIFT",
                scope=_scope_for(content, shift=shift),
                constraint="HARD" if "至少" in match.group(0) else "UNDETERMINED",
                confidence="HIGH" if shift else "MEDIUM",
            )
            if "还要问护理部" in content or "待确认" in content:
                secondary.append("ASK_QUESTION")
                ambiguities.append(
                    {
                        "dimension": "STAFFING_COVERAGE",
                        "field_code": "minimum_staff",
                        "reason": "覆盖人数仍需护理部确认",
                    }
                )
            break  # first match per pattern is enough for the mock

    # --- modification from X to Y ------------------------------------------
    modification = re.search(r"从\s*(\d+)\s*(?:个|名)?\s*(?:改成|改为|调整到)\s*(\d+)\s*(?:个|名)?", content)
    if modification:
        shift = _SHIFT_WORDS.get("夜班") if "夜班" in content else None
        target = re.search(r"(?:改成|改为|调整到)\s*(\d+)", modification.group(0))
        if target:
            # Restrict the reported span to the new value so the previous
            # version remains reconstructible from the stored message.
            start_index = modification.start() + target.start()
            end_index = modification.start() + target.end()
            add_field(
                dimension="STAFFING_COVERAGE",
                field_code="minimum_staff",
                match=_MatchProxy(content, start_index, end_index),
                value=int(target.group(1)),
                value_type="INTEGER",
                unit_code="PERSON_PER_SHIFT",
                scope=_scope_for(content, shift=shift),
                constraint="HARD",
                confidence="HIGH",
            )

    # --- shift times --------------------------------------------------------
    time_match = re.search(r"(?P<start>\d{1,2}[:：]\d{2})\s*[-~至到]\s*(?P<end>\d{1,2}[:：]\d{2})", content)
    if time_match:
        for field_code, group in (("shift_start_time", "start"), ("shift_end_time", "end")):
            subset = _MatchProxy(
                content,
                time_match.start(group),
                time_match.end(group),
            )
            value = time_match.group(group).replace("：", ":")
            add_field(
                dimension="SCHEDULE_CYCLE_SHIFTS",
                field_code=field_code,
                match=subset,
                value=value,
                value_type="TIME",
                unit_code="CLOCK",
                scope=_scope_for(content, shift=_SHIFT_WORDS.get("夜班") if "夜班" in content else None),
                constraint="HARD",
                confidence="HIGH",
            )

    # --- approver role ------------------------------------------------------
    approver = re.search(
        r"(?:审批|审核|批准)[^，。；\n]{0,10}?(?:由|是)\s*"
        r"([一-龥]{2,4}?)(?=负责|审批|批准|$|[，。；])",
        content,
    )
    if approver:
        add_field(
            dimension="ROLES_DECISION",
            field_code="approver_role",
            match=approver,
            value=approver.group(1),
            value_type="STRING",
            unit_code=None,
            scope=_scope_for(content),
            constraint="HARD",
            confidence="MEDIUM",
        )

    # --- consecutive nights / rest -----------------------------------------
    nights = re.search(r"连续夜班[^，。；\n]{0,8}?(\d+)\s*(?:天|个|次)", content)
    if nights:
        number_match = _MatchProxy(content, nights.start(1), nights.end(1))
        add_field(
            dimension="HARD_CONSTRAINTS",
            field_code="max_consecutive_nights",
            match=number_match,
            value=int(nights.group(1)),
            value_type="INTEGER",
            unit_code="SHIFT",
            scope=_scope_for(content, shift="NIGHT"),
            constraint="HARD",
            confidence="HIGH",
        )
    rest = re.search(r"休息[^，。；\n]{0,6}?(\d+(?:\.\d+)?)\s*(?:小时|h)", content)
    if rest:
        number_match = _MatchProxy(content, rest.start(1), rest.end(1))
        add_field(
            dimension="HARD_CONSTRAINTS",
            field_code="min_rest_hours",
            match=number_match,
            value=float(rest.group(1)),
            value_type="DECIMAL",
            unit_code="HOUR",
            scope={},
            constraint="HARD",
            confidence="HIGH",
        )

    # --- qualification ------------------------------------------------------
    qualification = re.search(
        r"(?:需要|要求|必须)[^，。；\n]{0,8}(?:资质|执业证|证书)[^，。；\n]{0,12}", content
    )
    if qualification:
        add_field(
            dimension="STAFF_QUALIFICATIONS",
            field_code="required_qualification",
            match=qualification,
            value=qualification.group(0),
            value_type="STRING",
            unit_code=None,
            scope={},
            constraint="HARD",
            confidence="MEDIUM",
        )

    # --- cycle --------------------------------------------------------------
    cycle = re.search(r"(?:每月|每周|按月|按周)[^，。；\n]{0,6}排班", content)
    if cycle:
        add_field(
            dimension="SCHEDULE_CYCLE_SHIFTS",
            field_code="schedule_cycle",
            match=cycle,
            value=cycle.group(0),
            value_type="STRING",
            unit_code=None,
            scope={},
            constraint="SOFT",
            confidence="MEDIUM",
        )

    # --- non-numeric pain point (deterministic demo/test case) --------------
    if "手工排班" in content and ("费时间" in content or "难度大" in content):
        pain = re.search(r"[^。；\n]*手工排班[^。；\n]*", content)
        if pain:
            ambiguous = "可能" in content
            add_field(
                dimension="CURRENT_PROCESS_PAIN_POINTS",
                field_code="pain_point",
                match=pain,
                value=pain.group(0),
                value_type="STRING",
                unit_code=None,
                scope={},
                constraint="UNDETERMINED",
                confidence="LOW" if ambiguous else "MEDIUM",
                field_ambiguities=["表达含“可能”，需要确认"] if ambiguous else None,
            )

    # --- non-numeric goal (deterministic demo/test case) --------------------
    if "希望" in content and any(word in content for word in ("减少", "提高", "公平")):
        goal = re.search(r"[^。；\n]*希望[^。；\n]*", content)
        if goal:
            add_field(
                dimension="GOAL_SCOPE",
                field_code="goal_summary",
                match=goal,
                value=goal.group(0),
                value_type="STRING",
                unit_code=None,
                scope={},
                constraint="UNDETERMINED",
                confidence="MEDIUM",
            )

    # --- intents (ordered by priority, not first character) -----------------
    detected: list[str] = []
    requirement_actions: list[dict[str, Any]] = []
    conflict_resolution: dict[str, Any] | None = None
    action_reference = re.search(r"REQ-[0-9]{1,6}", content)
    if re.search(r"患者|病历号|诊断|身份证", content):
        detected.append("SENSITIVE_PRIVACY")
    if re.search(r"先别问|先听着|你先听|让我想想|我想一下", content):
        detected.append("LISTEN")
    if re.search(r"^(好了|继续|你问吧)|恢复提问", content):
        detected.append("RESUME")
    if re.search(r"结束会话|关闭会话|就到这里", content):
        detected.append("CLOSE_SESSION")
    if re.search(r"跳过|这个问题不用问|下一个问题", content):
        detected.append("SKIP")
    if re.search(r"改成|改为|调整到", content):
        detected.append("MODIFY_REQUIREMENT")
    if re.search(r"撤回|不要了|取消这条", content):
        detected.append("WITHDRAW_REQUIREMENT")
    if re.search(r"(^|[，,。；;\s])确认", content) or re.search(r"按最新|按这个|就按这个|按之前的", content):
        detected.append("CONFIRM_REQUIREMENT")
    if re.search(r"(按|保留|以).*REQ-[0-9]{1,6}.*(为准|处理|保留|固定)", content):
        detected.append("RESOLVE_CONFLICT")
        if action_reference is not None:
            conflict_resolution = {
                "decision": "KEEP_PARTICIPANT",
                "chosen_display_no": action_reference.group(0),
                "summary": f"按 {action_reference.group(0)} 处理",
            }
    if action_reference is not None:
        display_no = action_reference.group(0)
        if re.search(r"放后|稍后|之后再说|延后", content):
            detected.append("DEFER")
            requirement_actions.append(
                {"display_no": display_no, "action": "DEFER", "reason": "用户要求延后"}
            )
        elif re.search(r"跳过", content):
            detected.append("SKIP")
            requirement_actions.append({"display_no": display_no, "action": "SKIP", "reason": "用户要求跳过"})
        elif re.search(r"不适用", content):
            detected.append("MODIFY_REQUIREMENT")
            requirement_actions.append(
                {"display_no": display_no, "action": "NOT_APPLICABLE", "reason": "用户认为不适用"}
            )
        elif re.search(r"已提供|已经提供|已解决|跟进.*完成", content):
            detected.append("MODIFY_REQUIREMENT")
            requirement_actions.append(
                {
                    "display_no": display_no,
                    "action": "RESOLVE_FOLLOW_UP",
                    "follow_up_type": "AUTHORITY_SOURCE",
                    "reason": "用户表示已提供",
                }
            )
    if re.search(r"发布班表|执行审批|写入\s*HIS|直接排班", content):
        detected.append("OUT_OF_SCOPE")
    if re.search(r"^(今天天气|股票|闲聊)", content):
        detected.append("OFF_TOPIC")
    if re.search(r"区别|什么意思|你能做什么|怎么用|字段是什么", content):
        detected.append("ASK_QUESTION")
    if "报表" in content or "报告" in content:
        if re.search(r"后面|稍后|放后|之后再说", content):
            detected.append("DEFER")
        else:
            detected.append("REPORT")

    if (
        fields
        and not ({"ADD_REQUIREMENT", "MODIFY_REQUIREMENT"} & set(detected))
        and not ({"OFF_TOPIC", "OUT_OF_SCOPE", "ASK_QUESTION", "SENSITIVE_PRIVACY"} & set(detected))
    ):
        # Business information can accompany a control intent (PRD 5.3/5.7).
        detected.append("ADD_REQUIREMENT")

    if detected:
        primary = detected[0]
        secondary.extend(intent for intent in detected[1:] if intent != primary)
    else:
        # ANSWER was merged into ADD_REQUIREMENT; with no fields the proposal
        # simply carries no capture command.
        primary = "ADD_REQUIREMENT"

    confirmation_decision: str | None = None
    if "CONFIRM_REQUIREMENT" in detected:
        if re.search(r"取消|保持原样|按之前|不要改|不用改|不变|不同意|不对|不按", content):
            confirmation_decision = "REJECT"
        elif re.search(r"确认|不错|按最新|按这个|就按这个|同意|可以", content):
            confirmation_decision = "CONFIRM"
        else:
            confirmation_decision = "UNCLEAR"

    if any(f["confidence_level"] == "LOW" for f in fields) and "LOW_CONFIDENCE_FIELD" not in risk_flags:
        risk_flags.append("LOW_CONFIDENCE_FIELD")
    if "可能" in content:
        risk_flags.append("POSSIBLE_VALUE")
        ambiguities.append(
            {
                "dimension": "STAFFING_COVERAGE",
                "field_code": "minimum_staff",
                "reason": "“可能”表示候选值，未确认",
            }
        )
    if "护理部" in content:
        risk_flags.append("EXTERNAL_CONFIRMATION_REQUIRED")

    return {
        "schema_version": "1.1",
        "primary_intent": primary,
        "secondary_intents": sorted(set(secondary)),
        "confirmation_decision": confirmation_decision,
        "conflict_resolution": conflict_resolution,
        "requirement_actions": requirement_actions,
        "field_proposals": fields,
        "requirement_references": requirement_references,
        "ambiguities": ambiguities,
        "risk_flags": sorted(set(risk_flags)),
    }


class _MatchProxy:
    """Adapter exposing the subset of ``re.Match`` used by ``add_field``."""

    __slots__ = ("_end", "_start", "_text")

    def __init__(self, text: str, start: int, end: int) -> None:
        self._text = text
        self._start = start
        self._end = end

    def start(self, group: int = 0) -> int:
        return self._start

    def end(self, group: int = 0) -> int:
        return self._end

    def group(self, group: int | str = 0) -> str:
        return self._text[self._start : self._end]
