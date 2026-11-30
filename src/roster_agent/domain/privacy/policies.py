"""Versioned DLP policy + employee privacy minimisation (FR-035/FR-036/SC-013).

The *category catalogue and dispositions* live here so that they are frozen with
the domain.  Pattern matching lives in ``infrastructure/privacy/dlp.py``.
Changing a disposition requires a new rule-set version, a frozen sample update
and a passing SC-013 suite.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

DLP_RULESET_VERSION = "dlp-2026-11"


class DLPCategory(StrEnum):
    PATIENT_NAME = "PATIENT_NAME"
    MEDICAL_RECORD_NO = "MEDICAL_RECORD_NO"
    ID_CARD_NO = "ID_CARD_NO"
    PHONE_NO = "PHONE_NO"
    PATIENT_ADDRESS = "PATIENT_ADDRESS"
    BANK_CARD = "BANK_CARD"
    EMAIL = "EMAIL"
    DIAGNOSIS = "DIAGNOSIS"
    TREATMENT_RECORD = "TREATMENT_RECORD"


class DLPDisposition(StrEnum):
    #: Reliably maskable -> store only the redacted text and tell the user.
    REDACT = "REDACT"
    #: Must never be collected -> reject the message, store nothing.
    BLOCK = "BLOCK"


@dataclass(frozen=True, slots=True)
class DLPRule:
    category: DLPCategory
    disposition: DLPDisposition
    replacement: str


DLP_RULES: tuple[DLPRule, ...] = (
    DLPRule(DLPCategory.PATIENT_NAME, DLPDisposition.REDACT, "[患者姓名]"),
    DLPRule(DLPCategory.MEDICAL_RECORD_NO, DLPDisposition.REDACT, "[病历号]"),
    DLPRule(DLPCategory.ID_CARD_NO, DLPDisposition.REDACT, "[身份证号]"),
    DLPRule(DLPCategory.PHONE_NO, DLPDisposition.REDACT, "[手机号]"),
    DLPRule(DLPCategory.PATIENT_ADDRESS, DLPDisposition.REDACT, "[地址]"),
    DLPRule(DLPCategory.BANK_CARD, DLPDisposition.REDACT, "[银行卡号]"),
    DLPRule(DLPCategory.EMAIL, DLPDisposition.REDACT, "[邮箱]"),
    # Prohibited collection: the product must not process clinical content at all.
    DLPRule(DLPCategory.DIAGNOSIS, DLPDisposition.BLOCK, ""),
    DLPRule(DLPCategory.TREATMENT_RECORD, DLPDisposition.BLOCK, ""),
)

RULES_BY_CATEGORY: dict[DLPCategory, DLPRule] = {rule.category: rule for rule in DLP_RULES}
PROHIBITED_CATEGORIES: frozenset[DLPCategory] = frozenset(
    rule.category for rule in DLP_RULES if rule.disposition is DLPDisposition.BLOCK
)
REDACTABLE_CATEGORIES: frozenset[DLPCategory] = frozenset(
    rule.category for rule in DLP_RULES if rule.disposition is DLPDisposition.REDACT
)

#: Field codes that would collect private employee reasons.  None of these may
#: exist in the Field Catalog; the guard is defence-in-depth (FR-036).
FORBIDDEN_EMPLOYEE_FIELD_CODES: frozenset[str] = frozenset(
    {
        "diagnosis",
        "medical_diagnosis",
        "private_reason",
        "sick_reason",
        "family_private_reason",
        "health_status",
        "treatment_plan",
    }
)


def is_forbidden_employee_field(field_code: str) -> bool:
    return field_code.strip().lower() in FORBIDDEN_EMPLOYEE_FIELD_CODES


def replacement_for(category: DLPCategory) -> str:
    return RULES_BY_CATEGORY[category].replacement
