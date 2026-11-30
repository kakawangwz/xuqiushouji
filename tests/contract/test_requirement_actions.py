"""Contract: requirement confirm / withdraw / status / authority verification."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.contract

BASE = "/api/v1"


def _detail(client: TestClient, headers: dict[str, str], requirement_id: str) -> dict:
    response = client.get(f"{BASE}/requirements/{requirement_id}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _confirm(client: TestClient, headers: dict[str, str], requirement_id: str, version: int):
    return client.post(
        f"{BASE}/requirements/{requirement_id}/confirm",
        headers=headers,
        json={
            "expected_version": version,
            "confirmation_method": "WEB_BUTTON",
            "confirmation_note": "契约测试确认",
        },
    )


def _verify(client: TestClient, headers: dict[str, str], requirement_id: str, version: int):
    return client.post(
        f"{BASE}/requirements/{requirement_id}/authority-verifications",
        headers=headers,
        json={
            "version_no": version,
            "source_reference": {
                "title": "护理部排班管理制度",
                "document_no": "HLB-2026-014",
                "version": "V2",
                "clause": "第 5.2 条",
            },
            "verification_result": "AUTHORIZED_VERIFIED",
            "note": "契约测试核验",
        },
    )


def test_confirm_sets_status_but_not_authority(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    response = _confirm(
        api_client,
        business_headers,
        str(requirement["requirement_id"]),
        int(requirement["version_no"]),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "CONFIRMED"
    assert body["authority_status"] == requirement["authority_status"] == "TO_VERIFY"


def test_confirm_with_stale_version_returns_409(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    requirement_id = str(requirement["requirement_id"])
    patched = api_client.patch(
        f"{BASE}/requirements/{requirement_id}",
        headers=business_headers,
        json={
            "expected_version": int(requirement["version_no"]),
            "title": "契约测试-改名",
            "change_reason": "契约测试制造新版本",
        },
    )
    assert patched.status_code == 200, patched.text
    stale = _confirm(
        api_client,
        business_headers,
        requirement_id,
        int(requirement["version_no"]),
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "VERSION_CONFLICT"


def test_withdraw_keeps_history_and_default_list_excludes_it(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    requirement_id = str(requirement["requirement_id"])
    response = api_client.post(
        f"{BASE}/requirements/{requirement_id}/withdraw",
        headers=business_headers,
        json={
            "expected_version": int(requirement["version_no"]),
            "reason": "契约测试撤回",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "WITHDRAWN"
    detail = _detail(api_client, business_headers, requirement_id)
    assert detail["status"] == "WITHDRAWN"
    assert detail["versions"], "withdrawal must preserve the version chain"
    listed = api_client.get(
        f"{BASE}/sessions/{requirement['session_id']}/requirements",
        headers=business_headers,
    )
    assert listed.status_code == 200, listed.text
    assert all(item["requirement_id"] != requirement_id for item in listed.json()["items"]), (
        "withdrawn requirements must not appear in the default list"
    )


def test_status_command_rejects_confirm_target(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    response = api_client.post(
        f"{BASE}/requirements/{requirement['requirement_id']}/status",
        headers=business_headers,
        json={
            "expected_version": int(requirement["version_no"]),
            "target_status": "CONFIRMED",
            "reason": "契约测试",
        },
    )
    assert response.status_code == 422
    assert response.json()["code"] == "DOMAIN_VALIDATION_FAILED"


def test_business_user_cannot_verify_authority(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    response = _verify(
        api_client,
        business_headers,
        str(requirement["requirement_id"]),
        int(requirement["version_no"]),
    )
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"


def test_policy_verifier_can_verify_authority(
    api_client: TestClient, policy_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    requirement_id = str(requirement["requirement_id"])
    response = _verify(api_client, policy_headers, requirement_id, int(requirement["version_no"]))
    assert response.status_code == 201, response.text
    assert response.json()["verification_result"] == "AUTHORIZED_VERIFIED"
    detail = _detail(api_client, policy_headers, requirement_id)
    assert detail["authority_status"] == "AUTHORIZED_VERIFIED"


def test_confirmation_does_not_overwrite_verified_authority(
    api_client: TestClient,
    business_headers: dict[str, str],
    policy_headers: dict[str, str],
    requirement_factory,
) -> None:
    requirement = requirement_factory()
    requirement_id = str(requirement["requirement_id"])
    version = int(requirement["version_no"])
    verified = _verify(api_client, policy_headers, requirement_id, version)
    assert verified.status_code == 201, verified.text
    confirmed = _confirm(api_client, business_headers, requirement_id, version)
    assert confirmed.status_code == 200, confirmed.text
    body = confirmed.json()
    assert body["status"] == "CONFIRMED"
    assert body["authority_status"] == "AUTHORIZED_VERIFIED"


def _versions(client: TestClient, headers: dict[str, str], requirement_id: str):
    return client.get(f"{BASE}/requirements/{requirement_id}/versions", headers=headers)


def _correct(
    client: TestClient,
    headers: dict[str, str],
    analysis_id: str,
    field_id: str,
    *,
    new_value,
    **extra,
):
    payload = {
        "extracted_field_id": field_id,
        "new_value": new_value,
        "reason": "契约测试纠正",
    }
    payload.update(extra)
    return client.post(f"{BASE}/analyses/{analysis_id}/corrections", headers=headers, json=payload)


def test_versions_endpoint_returns_append_only_chain(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    requirement_id = str(requirement["requirement_id"])
    initial = _versions(api_client, business_headers, requirement_id)
    assert initial.status_code == 200, initial.text
    assert [item["version_no"] for item in initial.json()] == [1]

    patched = api_client.patch(
        f"{BASE}/requirements/{requirement_id}",
        headers=business_headers,
        json={
            "expected_version": int(requirement["version_no"]),
            "title": "契约测试-版本链",
            "change_reason": "版本链契约测试",
        },
    )
    assert patched.status_code == 200, patched.text

    versions = _versions(api_client, business_headers, requirement_id)
    assert versions.status_code == 200, versions.text
    body = versions.json()
    assert [item["version_no"] for item in body] == [2, 1]
    assert body[0]["title"] == "契约测试-版本链"
    assert body[0]["fields"], "a new version must carry its field values"


def test_versions_unknown_requirement_returns_404(
    api_client: TestClient, business_headers: dict[str, str]
) -> None:
    response = _versions(api_client, business_headers, str(uuid.uuid4()))
    assert response.status_code == 404
    assert response.json()["code"] == "RESOURCE_NOT_FOUND"


def test_correction_without_apply_only_records_correction(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    analysis_id = str(requirement["analysis_id"])
    field_id = str(requirement["extracted_field_id"])
    requirement_id = str(requirement["requirement_id"])
    before_analysis = api_client.get(
        f"{BASE}/messages/{requirement['message_id']}/analysis", headers=business_headers
    ).json()["current"]
    original_value = next(
        item["normalized_value"]
        for item in before_analysis["fields"]
        if item["extracted_field_id"] == field_id
    )
    before_detail = _detail(api_client, business_headers, requirement_id)

    response = _correct(api_client, business_headers, analysis_id, field_id, new_value=5)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["applied_requirement_id"] is None
    assert body["applied_version_no"] is None

    after_detail = _detail(api_client, business_headers, requirement_id)
    assert after_detail["version_no"] == before_detail["version_no"]
    after_analysis = api_client.get(
        f"{BASE}/messages/{requirement['message_id']}/analysis", headers=business_headers
    ).json()["current"]
    assert any(item["correction_id"] == body["correction_id"] for item in after_analysis["corrections"])
    unchanged = next(item for item in after_analysis["fields"] if item["extracted_field_id"] == field_id)
    assert unchanged["normalized_value"] == original_value


def test_correction_apply_creates_new_requirement_version(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    analysis_id = str(requirement["analysis_id"])
    field_id = str(requirement["extracted_field_id"])
    requirement_id = str(requirement["requirement_id"])
    version = int(requirement["version_no"])

    response = _correct(
        api_client,
        business_headers,
        analysis_id,
        field_id,
        new_value=5,
        apply_to_requirement_id=requirement_id,
        expected_requirement_version=version,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["applied_requirement_id"] == requirement_id
    assert body["applied_version_no"] == version + 1

    after = _detail(api_client, business_headers, requirement_id)
    assert after["version_no"] == version + 1
    assert after["confirmations"] == [], "corrections must never confirm a requirement"
    updated = next(item for item in after["fields"] if item["field_code"] == requirement["field_code"])
    assert int(updated["normalized_value"]) == 5


def test_correction_apply_with_stale_version_returns_409(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    response = _correct(
        api_client,
        business_headers,
        str(requirement["analysis_id"]),
        str(requirement["extracted_field_id"]),
        new_value=5,
        apply_to_requirement_id=str(requirement["requirement_id"]),
        expected_requirement_version=int(requirement["version_no"]) + 99,
    )
    assert response.status_code == 409
    assert response.json()["code"] == "VERSION_CONFLICT"


def test_correction_apply_requires_expected_version(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    response = _correct(
        api_client,
        business_headers,
        str(requirement["analysis_id"]),
        str(requirement["extracted_field_id"]),
        new_value=5,
        apply_to_requirement_id=str(requirement["requirement_id"]),
    )
    assert response.status_code == 422
    assert response.json()["code"] == "EXPECTED_VERSION_REQUIRED"


def test_correction_unknown_field_returns_404(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    response = _correct(
        api_client,
        business_headers,
        str(requirement["analysis_id"]),
        str(uuid.uuid4()),
        new_value=5,
    )
    assert response.status_code == 404
    assert response.json()["code"] == "RESOURCE_NOT_FOUND"
