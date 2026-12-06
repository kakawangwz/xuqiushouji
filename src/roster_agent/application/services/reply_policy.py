"""Deterministic reply-mode selection (ReplyRouter)."""

from __future__ import annotations

from enum import StrEnum


class ReplyMode(StrEnum):
    NONE = "NONE"
    SAFETY_FIXED = "SAFETY_FIXED"
    ASK_QUESTION_LLM = "ASK_QUESTION_LLM"
    REDIRECT_LLM = "REDIRECT_LLM"
    SUBSTANTIVE_LLM = "SUBSTANTIVE_LLM"


_LISTENING = frozenset({"LISTENING", "PAUSED"})


class ReplyPolicy:
    """Resolve what kind of reply (if any) a turn should produce."""

    def resolve(self, session_status: str, intents: frozenset[str]) -> ReplyMode:
        if "LISTEN" in intents:
            return ReplyMode.NONE
        if session_status == "CLOSED":
            return ReplyMode.NONE
        if session_status in _LISTENING:
            # Silent suppression wins over every reply type, including safety.
            # A privacy/control mix must not call the reply LLM while listening.
            if "SENSITIVE_PRIVACY" in intents:
                return ReplyMode.NONE
            # REPORT/RESUME exit listening before composition; if the status is
            # still LISTENING here, only those explicit controls may reply.
            if intents & {"REPORT", "RESUME"}:
                return ReplyMode.SUBSTANTIVE_LLM
            return ReplyMode.NONE
        if "SENSITIVE_PRIVACY" in intents:
            return ReplyMode.SAFETY_FIXED
        if intents & {"ASK_QUESTION", "PRODUCT_HELP", "ASK_CLARIFICATION"}:
            return ReplyMode.ASK_QUESTION_LLM
        if intents & {"OFF_TOPIC", "OUT_OF_SCOPE"}:
            return ReplyMode.REDIRECT_LLM
        return ReplyMode.SUBSTANTIVE_LLM

    @staticmethod
    def escalate_redirect(consecutive_off_topic: int, threshold: int = 2) -> bool:
        return consecutive_off_topic >= threshold
