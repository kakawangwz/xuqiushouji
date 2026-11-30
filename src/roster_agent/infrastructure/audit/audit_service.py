"""Append-only audit service (FR-037, data-model ``audit_events``).

Before/after payloads are redacted *before* they are written.  ``source_ip`` is
optional and follows hospital policy; it is never logged in application logs.
"""

from __future__ import annotations

import uuid
from typing import Any

from roster_agent.domain.enums import AuditResultStatus
from roster_agent.infrastructure.db.models.audit import AuditEvent
from roster_agent.infrastructure.db.repositories.audit_repository import AuditRepository
from roster_agent.infrastructure.privacy.dlp import redact_payload


class AuditService:
    def __init__(self, repository: AuditRepository) -> None:
        self.repository = repository

    def record(
        self,
        *,
        tenant_id: uuid.UUID,
        action: str,
        resource_type: str,
        result_status: AuditResultStatus = AuditResultStatus.SUCCESS,
        actor_user_id: uuid.UUID | None = None,
        resource_id: str | uuid.UUID | None = None,
        request_id: str | None = None,
        source_ip: str | None = None,
        before: dict[str, Any] | None = None,
        after: dict[str, Any] | None = None,
    ) -> AuditEvent:
        event = AuditEvent(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            request_id=request_id,
            result_status=result_status.value,
            source_ip=source_ip,
            before_json_redacted=redact_payload(before) if before is not None else None,
            after_json_redacted=redact_payload(after) if after is not None else None,
        )
        return self.repository.append(event)
