"""Integration: the 2.0.0 guided script advances open questions and keeps FIELDS follow-ups."""

from __future__ import annotations

import re
import uuid

import pytest
from tests.integration.helpers._common import (
    create_session,
    load_principal,
    process_message,
    send_message,
    services,
)

from roster_agent.domain.catalog import CRITICAL_FIELD_CODES
from roster_agent.infrastructure.db.repositories.reference_repository import (
    ReferenceRepository,
)
from roster_agent.infrastructure.db.session_factory import session_scope
from roster_agent.infrastructure.llm.base import LLMRequest, LLMResponse
from roster_agent.infrastructure.llm.providers.mock import MockProvider

pytestmark = pytest.mark.integration

TEMPLATE_CODE = "hospital_roster_general"
OPEN_ANSWER = "主要是手工排班耗时，夜班经常临时找人，影响正常排班。"


class GuidedReplyProvider(MockProvider):
    """Analysis via MockProvider, plus a reply that echoes the planned question."""

    def analyze(self, request: LLMRequest) -> LLMResponse:
        if request.prompt_code not in {"assistant_reply", "redirect_reply"}:
            return super().analyze(request)
        question = re.search(r"本轮计划主问题 id：([^\n]+)", request.user_content)
        missing = re.search(r"待补充字段（只追问第一个）：([A-Za-z0-9_]+)", request.user_content)
        used_question_id = question.group(1).strip() if question else None
        redirect = request.prompt_code == "redirect_reply"
        payload: dict[str, object] = {
            "schema_version": "1.0",
            "reply_text": ("您好，我们回到排班。" if redirect else "已记录，我们继续下一个问题。"),
            "used_question_id": used_question_id,
            "referenced_values": [],
        }
        if missing and not redirect:
            payload["asked_missing_field"] = missing.group(1)
        return LLMResponse(
            payload=payload,
            provider=self.name,
            model=self.model,
            input_tokens=10,
            output_tokens=20,
            latency_ms=1,
        )


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def _require_v2(principal) -> None:
    with session_scope(principal.tenant_id) as db:
        latest = ReferenceRepository(db).latest_template(TEMPLATE_CODE)
        if latest is None or latest.version != "2.0.0":
            pytest.skip(f"{TEMPLATE_CODE}@2.0.0 is not seeded")


def _answer_message(settings, principal, session_id: uuid.UUID, content: str) -> None:
    message_id = send_message(settings, principal, session_id, content)
    outcome = process_message(settings, principal, session_id, message_id, provider=GuidedReplyProvider())
    assert outcome.status.value == "COMPLETED"


def _node(svc, principal, session_id: uuid.UUID, question_id: str):
    return next(
        node
        for node in svc.nodes.list_for_session(principal.tenant_id, session_id)
        if node.question_id == question_id
    )


def test_greeting_redirect_marks_first_question_asked_then_first_answer_advances(
    principal_bundle,
) -> None:
    settings, principal = principal_bundle
    _require_v2(principal)
    session_id = create_session(settings, principal, title=f"greeting-{uuid.uuid4().hex[:8]}")

    first_message = send_message(settings, principal, session_id, "你好")
    first_outcome = process_message(
        settings, principal, session_id, first_message, provider=GuidedReplyProvider()
    )
    assert first_outcome.status.value == "COMPLETED"

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        assert _node(svc, principal, session_id, "Q-01-01").status == "ASKED"
        assert _node(svc, principal, session_id, "Q-01-02").status == "NOT_STARTED"

    _answer_message(settings, principal, session_id, "我们目前使用的是手动排班，比较耗时间。")

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        assert _node(svc, principal, session_id, "Q-01-01").status == "ENOUGH_INFO"
        assert _node(svc, principal, session_id, "Q-01-02").status == "ASKED"


def test_open_answer_advances_to_the_next_script_question(principal_bundle) -> None:
    settings, principal = principal_bundle
    _require_v2(principal)
    session_id = create_session(settings, principal, title=f"guided-{uuid.uuid4().hex[:8]}")

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        assert session is not None
        assert session.template_version == "2.0.0"
        initial = svc.question_plans.next_question(session, critical_fields=CRITICAL_FIELD_CODES)
        assert initial is not None and initial.main.question_id == "Q-01-01"

    # Turn 1 starts the script: the assistant asks the first open question.
    _answer_message(settings, principal, session_id, "我们现在手工排班，希望减少人工排班时间。")

    # Turn 2 is a substantive answer with no catalog fields; ANSWER mode must advance.
    _answer_message(settings, principal, session_id, OPEN_ANSWER)

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        assert session is not None
        first = _node(svc, principal, session_id, "Q-01-01")
        second = _node(svc, principal, session_id, "Q-01-02")
        assert first.status == "ENOUGH_INFO"
        assert first.answer_coverage_json["partial"] is True
        assert second.status == "ASKED"
        selection = svc.question_plans.next_question(session, critical_fields=CRITICAL_FIELD_CODES)
        assert selection is not None and selection.main.question_id == "Q-01-02"


def test_fields_question_keeps_targeted_follow_up(principal_bundle) -> None:
    settings, principal = principal_bundle
    _require_v2(principal)
    session_id = create_session(settings, principal, title=f"fields-{uuid.uuid4().hex[:8]}")

    # Fast-forward the script to the structured staffing question.
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        for node in svc.nodes.list_for_session(principal.tenant_id, session_id):
            node.status = "ASKED" if node.question_id == "Q-04-05" else "ENOUGH_INFO"
        svc.nodes.session.flush()

    _answer_message(settings, principal, session_id, "普通病区夜班至少 3 个护士。")

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        assert session is not None
        node = _node(svc, principal, session_id, "Q-04-05")
        assert node.status == "ASKED"
        assert "minimum_staff" in node.answer_coverage_json["covered_fields"]
        assert node.answer_coverage_json["missing_fields"] == ["required_headcount"]
        selection = svc.question_plans.next_question(session, critical_fields=CRITICAL_FIELD_CODES)
        assert selection is not None and selection.main.question_id == "Q-04-05"
        assert selection.missing_fields == ("required_headcount",)
        assert selection.is_follow_up is True
