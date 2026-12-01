"""Bounded, redaction-safe source-quote excerpts for requirement lists."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

_WHITESPACE = re.compile(r"\s+")


def quote_excerpt(text: str | None, limit: int = 120) -> str | None:
    """Collapse whitespace and bound a quote for display.

    The stored evidence quote is already redacted; this function only formats it
    and never reads or reconstructs original message text.
    """

    if text is None:
        return None
    collapsed = _WHITESPACE.sub(" ", text).strip()
    if not collapsed:
        return None
    if limit <= 0:
        return None
    characters = list(collapsed)
    if len(characters) <= limit:
        return collapsed
    return "".join(characters[:limit]).rstrip() + "…"


def select_source_quote(
    evidences: Iterable[Any],
    current_version: int,
) -> tuple[str | None, str | None]:
    """Pick the current-version user quote, falling back to the latest one."""

    user_message = [
        evidence
        for evidence in evidences
        if getattr(evidence, "evidence_type", None) == "USER_MESSAGE"
        and getattr(evidence, "quote_redacted", None)
        and str(evidence.quote_redacted).strip()
    ]
    if not user_message:
        return None, None
    current = [
        evidence
        for evidence in user_message
        if getattr(evidence, "requirement_version_no", None) == current_version
    ]
    chosen = (current or user_message)[-1]
    excerpt = quote_excerpt(chosen.quote_redacted)
    if excerpt is None:
        return None, None
    source_message_id = getattr(chosen, "source_message_id", None)
    return excerpt, str(source_message_id) if source_message_id else None
