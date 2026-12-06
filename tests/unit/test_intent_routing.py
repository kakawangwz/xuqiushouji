import pytest

from roster_agent.application.services.analysis_pipeline import run_pipeline
from roster_agent.domain.enums import (
    DEPRECATED_INTENTS,
    ROUTE_INTENTS,
    Intent,
    normalize_intent,
)
from roster_agent.domain.errors import DomainError
from roster_agent.infrastructure.llm.providers.mock import build_proposal

MESSAGE = "普通病区夜班至少 3 个护士。"


def test_route_intents_are_the_fourteen_canonical_values() -> None:
    assert len(ROUTE_INTENTS) == 14
    assert ROUTE_INTENTS.isdisjoint(DEPRECATED_INTENTS)
    assert Intent.LISTEN in ROUTE_INTENTS
    assert Intent.ASK_QUESTION in ROUTE_INTENTS
    assert Intent.CLOSE_SESSION in ROUTE_INTENTS


@pytest.mark.parametrize(
    ("legacy", "expected"),
    [
        (Intent.ANSWER, Intent.ADD_REQUIREMENT),
        (Intent.ASK_CLARIFICATION, Intent.ASK_QUESTION),
        (Intent.PRODUCT_HELP, Intent.ASK_QUESTION),
        (Intent.PAUSE_LISTEN, Intent.LISTEN),
    ],
)
def test_legacy_intents_normalize_for_display(legacy: Intent, expected: Intent) -> None:
    assert normalize_intent(legacy) is expected


def test_reorder_has_no_chat_route() -> None:
    assert normalize_intent(Intent.REORDER) is Intent.REORDER
    assert Intent.REORDER not in ROUTE_INTENTS


def test_new_proposal_rejects_deprecated_primary_intent() -> None:
    payload = build_proposal(MESSAGE)
    payload["primary_intent"] = "PAUSE_LISTEN"
    with pytest.raises(DomainError):
        run_pipeline(payload, message_text=MESSAGE)


def test_new_proposal_rejects_deprecated_secondary_intent() -> None:
    payload = build_proposal(MESSAGE)
    payload["secondary_intents"] = sorted({*payload["secondary_intents"], "PRODUCT_HELP"})
    with pytest.raises(DomainError):
        run_pipeline(payload, message_text=MESSAGE)
