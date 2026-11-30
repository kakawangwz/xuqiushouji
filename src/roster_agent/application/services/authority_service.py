"""Authority verification endpoint service.

The aggregate rules live on :class:`RequirementService` (it owns the version
binding); this facade exists so the router speaks a single-purpose service and
so the policy-verifier gate is impossible to bypass accidentally.
"""

from __future__ import annotations

import uuid

from roster_agent.application.dto.api_models import AuthorityVerificationRequest
from roster_agent.application.services.requirement_service import RequirementService
from roster_agent.infrastructure.auth.principal import Principal
from roster_agent.infrastructure.db.models.requirement import AuthorityVerification


class AuthorityService:
    def __init__(self, requirements: RequirementService) -> None:
        self.requirements = requirements

    def verify(
        self,
        principal: Principal,
        requirement_id: uuid.UUID,
        request: AuthorityVerificationRequest,
        *,
        request_id: str | None = None,
        source_ip: str | None = None,
    ) -> AuthorityVerification:
        return self.requirements.add_authority_verification(
            principal, requirement_id, request, request_id=request_id, source_ip=source_ip
        )
