"""UTF-16 offset helpers.

``source_start_utf16`` / ``source_end_utf16`` are contractually UTF-16 code unit
offsets (the unit used by JavaScript ``String.length`` and PostgreSQL text
functions supplied by the UI).  Python strings are code points, so every span
crossing the boundary goes through these helpers.
"""

from __future__ import annotations

from roster_agent.domain.errors import EvidenceRequired


def utf16_length(text: str) -> int:
    return sum(2 if ord(char) > 0xFFFF else 1 for char in text)


def index_from_utf16(text: str, offset: int) -> int:
    """Convert a UTF-16 offset to a Python string index (clamped to the end)."""
    if offset <= 0:
        return 0
    units = 0
    for index, char in enumerate(text):
        if units >= offset:
            return index
        units += 2 if ord(char) > 0xFFFF else 1
    return len(text)


def slice_utf16(text: str, start: int, end: int) -> str:
    if start < 0 or end < 0 or end < start:
        raise ValueError("Invalid UTF-16 span")
    return text[index_from_utf16(text, start) : index_from_utf16(text, end)]


def span_is_locatable(text: str, *, start: int, end: int) -> bool:
    return 0 <= start < end <= utf16_length(text)


def locate_span(text: str, raw_text: str, *, hint_utf16: int = 0) -> tuple[int, int] | None:
    """Find ``raw_text`` in ``text`` and return its UTF-16 span.

    Real models are unreliable at computing UTF-16 offsets.  Evidence integrity
    still holds because the quote must occur verbatim; only the position is
    recomputed (nearest occurrence to the model's hint when it occurs twice).
    """
    if not raw_text:
        return None
    first = text.find(raw_text)
    if first < 0:
        return None
    hint_index = index_from_utf16(text, max(0, hint_utf16))
    best = first
    best_distance = abs(first - hint_index)
    index = text.find(raw_text, first + 1)
    while index >= 0:
        distance = abs(index - hint_index)
        if distance < best_distance:
            best, best_distance = index, distance
        index = text.find(raw_text, index + 1)
    start = utf16_length(text[:best])
    return start, start + utf16_length(raw_text)


def ensure_span_matches(text: str, *, raw_text: str, start: int, end: int, field_code: str = "") -> None:
    """The extracted span must equal the text the model claims it read.

    This is the last line of defence against fabricated quotes (constitution I).
    """
    if not span_is_locatable(text, start=start, end=end):
        raise EvidenceRequired(
            "Source span is outside the message",
            details={"field_code": field_code, "start": start, "end": end},
        )
    actual = slice_utf16(text, start, end)
    if actual != raw_text:
        raise EvidenceRequired(
            "Extracted raw_text does not match the message span",
            details={
                "field_code": field_code,
                "expected": actual[:200],
                "provided": raw_text[:200],
            },
        )
