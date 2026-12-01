"""Scope label normalization for authorization.

The hospital's organization dictionary is an open decision (research Open
Decisions).  For the MVP demo we normalize the known unit labels to the same
codes used by ``membership_scopes``; unknown labels are kept as *unknown* and
denied for principals that have ORG_UNIT grants, because they cannot be
verified.  Replace this dictionary with the hospital reference data before
production.
"""

from __future__ import annotations

from collections.abc import Iterable

#: MVP demo labels -> organization unit codes used by membership scopes.
ORG_UNIT_LABEL_TO_CODE: dict[str, str] = {
    "普通病区": "WARD_GENERAL",
    "普通病房": "WARD_GENERAL",
    "ICU": "ICU",
    "急诊": "急诊",
    "手术室": "手术室",
    "门诊": "门诊",
}


def org_unit_codes_from_labels(labels: Iterable[object]) -> tuple[set[str], set[str]]:
    """Return ``(known_codes, unknown_labels)`` for session scope labels."""
    codes: set[str] = set()
    unknown: set[str] = set()
    for item in labels:
        label = str(item).strip()
        if not label:
            continue
        code = ORG_UNIT_LABEL_TO_CODE.get(label)
        if code is None:
            unknown.add(label)
        else:
            codes.add(code)
    return codes, unknown
