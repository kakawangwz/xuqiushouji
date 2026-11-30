"""Versioned DLP scanner (FR-035 / SC-013).

Order of operations (constitution V): authenticate -> authorise -> validate ->
DLP -> persist.  A blocked message never reaches the database, the model or the
ordinary logs; only a safe error code and category counts are returned.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from roster_agent.domain.errors import SensitiveContentRejected
from roster_agent.domain.privacy.policies import (
    DLP_RULESET_VERSION,
    PROHIBITED_CATEGORIES,
    DLPCategory,
    DLPDisposition,
    replacement_for,
)

# Most specific patterns first; overlaps are resolved by category precedence.
_PATTERNS: tuple[tuple[DLPCategory, re.Pattern[str]], ...] = (
    (
        DLPCategory.TREATMENT_RECORD,
        re.compile(r"(?:治疗方案|治疗记录|用药记录|用药方案)(?:[:：]\s*[^\s，。；;]{0,40})?"),
    ),
    (
        DLPCategory.DIAGNOSIS,
        # Requires a real clinical statement, not the bare word "诊断" in a
        # feature description (e.g. "系统需要诊断功能").
        re.compile(
            r"(?:诊断|初步诊断|入院诊断)[:：]\s*[^\s，。；;]{2,30}"
            r"|(?:患有|确诊为)\s*[^\s，。；;]{2,30}"
        ),
    ),
    (DLPCategory.MEDICAL_RECORD_NO, re.compile(r"(?:病历号|住院号|门诊号|MRN)[:：]?\s*[A-Za-z0-9\-]{4,24}")),
    (
        DLPCategory.PATIENT_NAME,
        re.compile(
            r"(?:患者|病人|患儿)(?:姓名)?[:：]?\s*[一-龥]{2,4}"
            r"|姓名[:：]\s*[一-龥]{2,4}"
        ),
    ),
    (DLPCategory.ID_CARD_NO, re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")),
    (DLPCategory.BANK_CARD, re.compile(r"(?<!\d)\d{16,19}(?!\d)")),
    (DLPCategory.PHONE_NO, re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
    (DLPCategory.EMAIL, re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")),
    (
        DLPCategory.PATIENT_ADDRESS,
        re.compile(r"(?:住址|家庭地址|现住址|地址)[:：]?\s*[^\s，。；;]{4,60}"),
    ),
)

_CATEGORY_PRIORITY: dict[DLPCategory, int] = {
    DLPCategory.TREATMENT_RECORD: 0,
    DLPCategory.DIAGNOSIS: 1,
    DLPCategory.MEDICAL_RECORD_NO: 2,
    DLPCategory.PATIENT_NAME: 3,
    DLPCategory.ID_CARD_NO: 4,
    DLPCategory.BANK_CARD: 5,
    DLPCategory.PHONE_NO: 6,
    DLPCategory.EMAIL: 7,
    DLPCategory.PATIENT_ADDRESS: 8,
}


@dataclass(frozen=True, slots=True)
class DLPHit:
    category: DLPCategory
    start: int
    end: int

    @property
    def length(self) -> int:
        return self.end - self.start


@dataclass(frozen=True, slots=True)
class DLPScanResult:
    redacted_text: str
    hits: tuple[DLPHit, ...] = field(default_factory=tuple)
    ruleset_version: str = DLP_RULESET_VERSION

    @property
    def blocked_categories(self) -> tuple[DLPCategory, ...]:
        return tuple(sorted({h.category for h in self.hits if h.category in PROHIBITED_CATEGORIES}))

    @property
    def redacted_categories(self) -> tuple[DLPCategory, ...]:
        return tuple(sorted({h.category for h in self.hits if h.category not in PROHIBITED_CATEGORIES}))

    @property
    def is_blocked(self) -> bool:
        return bool(self.blocked_categories)

    @property
    def was_redacted(self) -> bool:
        return bool(self.hits)


class DLPGuard:
    """Deterministic, rule-set-versioned scanner."""

    def __init__(
        self,
        *,
        ruleset_version: str = DLP_RULESET_VERSION,
        enforcement: str = "block",
    ) -> None:
        self.ruleset_version = ruleset_version
        self.enforcement = enforcement

    def scan(self, text: str) -> DLPScanResult:
        matches: list[DLPHit] = []
        for category, pattern in _PATTERNS:
            for match in pattern.finditer(text):
                matches.append(DLPHit(category=category, start=match.start(), end=match.end()))
        selected = _select_non_overlapping(matches)
        redacted = _redact(text, selected)
        return DLPScanResult(
            redacted_text=redacted, hits=tuple(selected), ruleset_version=self.ruleset_version
        )

    def enforce(self, text: str) -> DLPScanResult:
        result = self.scan(text)
        if result.is_blocked and self.enforcement == "block":
            raise SensitiveContentRejected(
                "消息包含禁止采集的患者敏感信息，请勿输入诊断、治疗记录等内容",
                details={
                    "categories": [c.value for c in result.blocked_categories],
                    "ruleset_version": self.ruleset_version,
                },
            )
        return result


def _select_non_overlapping(matches: list[DLPHit]) -> list[DLPHit]:
    ordered = sorted(matches, key=lambda m: (_CATEGORY_PRIORITY.get(m.category, 99), -m.length, m.start))
    selected: list[DLPHit] = []
    for candidate in ordered:
        if any(_overlaps(candidate, existing) for existing in selected):
            continue
        selected.append(candidate)
    return sorted(selected, key=lambda m: m.start)


def _overlaps(left: DLPHit, right: DLPHit) -> bool:
    return left.start < right.end and right.start < left.end


def _redact(text: str, hits: list[DLPHit]) -> str:
    if not hits:
        return text
    pieces: list[str] = []
    cursor = 0
    for hit in hits:
        pieces.append(text[cursor : hit.start])
        replacement = (
            replacement_for(hit.category) if PROHIBITED_CATEGORIES.isdisjoint({hit.category}) else "[已移除]"
        )
        pieces.append(replacement)
        cursor = hit.end
    pieces.append(text[cursor:])
    return "".join(pieces)


_SENSITIVE_KEY_HINTS = (
    "password",
    "token",
    "secret",
    "authorization",
    "content",
    "prompt",
    "diagnosis",
    "patient",
)


def redact_payload(value: Any, *, _depth: int = 0) -> Any:
    """Recursively strip values that must never reach audit storage or logs."""
    if _depth > 6:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        return {
            str(key): (
                "[REDACTED]"
                if any(hint in str(key).lower() for hint in _SENSITIVE_KEY_HINTS)
                else redact_payload(item, _depth=_depth + 1)
            )
            for key, item in value.items()
        }
    if isinstance(value, list | tuple):
        return [redact_payload(item, _depth=_depth + 1) for item in value[:100]]
    if isinstance(value, str):
        return value if len(value) <= 200 else value[:200] + "…"
    return value


#: Frozen DLP samples live under ``tests/security/fixtures/dlp_frozen_v1``.
PROHIBITED_BLOCK_CATEGORIES = tuple(sorted(PROHIBITED_CATEGORIES, key=lambda c: c.value))
DISPOSITIONS: dict[DLPCategory, DLPDisposition] = {
    category: (DLPDisposition.BLOCK if category in PROHIBITED_CATEGORIES else DLPDisposition.REDACT)
    for category, _ in _PATTERNS
}
