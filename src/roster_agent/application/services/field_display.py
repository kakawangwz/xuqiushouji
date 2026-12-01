"""Readable field-value formatting for DTOs and requirement text."""

from __future__ import annotations

from typing import Any

_EMPTY = (None, "")


def _is_present(value: Any) -> bool:
    if value is None or value == "":
        return False
    return not (isinstance(value, (list, tuple, dict)) and len(value) == 0)


def _format_scalar(value: Any) -> str | None:
    if isinstance(value, bool):
        return "是" if value else "否"
    text = str(value).strip()
    return text or None


def _format_value(value: Any, value_type: str) -> str | None:
    normalized_type = value_type.upper()
    if normalized_type == "RANGE":
        if isinstance(value, dict):
            start = value.get("start")
            end = value.get("end")
            if start in _EMPTY and end in _EMPTY:
                return None
            if start in _EMPTY:
                return f"至 {end}"
            if end in _EMPTY:
                return f"{start} 起"
            return f"{start} 至 {end}"
        return _format_scalar(value)
    if normalized_type == "ARRAY":
        if isinstance(value, (list, tuple)):
            parts = [item for item in (_format_scalar(entry) for entry in value) if item]
            return "、".join(parts) or None
        return _format_scalar(value)
    if normalized_type == "OBJECT":
        if isinstance(value, dict):
            parts = [
                f"{key}: {formatted}"
                for key, entry in value.items()
                if (formatted := _format_scalar(entry)) is not None
            ]
            return ", ".join(parts) or None
        return _format_scalar(value)
    if normalized_type == "BOOLEAN":
        return _format_scalar(value)
    return _format_scalar(value)


def format_field_value(
    *,
    normalized_value: Any,
    value_type: str,
    unit_code: str | None = None,
    raw_value: Any = None,
    raw_text: str | None = None,
) -> str | None:
    """Return a user-readable value, preferring normalized data.

    ``raw_text`` is already a source phrase and is returned as-is; unit codes
    are appended only to normalized/raw JSON values.
    """

    candidates = (
        (normalized_value, False),
        (raw_value, False),
        (raw_text, True),
    )
    for candidate, from_text in candidates:
        if not _is_present(candidate):
            continue
        formatted = _format_value(candidate, value_type)
        if formatted is None or not formatted.strip():
            continue
        if not from_text and unit_code and unit_code != "CLOCK":
            return f"{formatted} {unit_code}"
        return formatted
    return None
