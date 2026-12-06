"""New sessions use the latest published question template version."""

from __future__ import annotations

import pytest
from sqlalchemy import text
from tests.integration.helpers._common import create_session, load_principal, services

from roster_agent.infrastructure.db.repositories.reference_repository import (
    ReferenceRepository,
)
from roster_agent.infrastructure.db.session_factory import session_scope

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def test_new_session_uses_latest_published_template(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal, title="template-version-check")

    with session_scope(principal.tenant_id) as db:
        latest = ReferenceRepository(db).latest_template("hospital_roster_general")
        assert latest is not None
        expected_version = latest.version
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        assert session is not None
        assert session.template_version == expected_version
        nodes = svc.nodes.list_for_session(principal.tenant_id, session_id)
        assert nodes
        assert all(node.template_version == expected_version for node in nodes)


def test_existing_session_keeps_its_template_version(principal_bundle) -> None:
    _settings, principal = principal_bundle

    with session_scope(principal.tenant_id) as db:
        existing = db.execute(
            text(
                "SELECT id, template_version FROM sessions "
                "WHERE tenant_id = :tenant_id AND template_version = '1.0.0' LIMIT 1"
            ),
            {"tenant_id": str(principal.tenant_id)},
        ).first()
        if existing is None:
            pytest.skip("no 1.0.0 session available to verify compatibility")

        node_versions = set(
            db.execute(
                text(
                    "SELECT DISTINCT template_version FROM session_question_nodes "
                    "WHERE tenant_id = :tenant_id AND session_id = :session_id"
                ),
                {"tenant_id": str(principal.tenant_id), "session_id": str(existing.id)},
            ).scalars()
        )

    assert existing.template_version == "1.0.0"
    assert node_versions == {"1.0.0"}
