"""Domain-level errors.  Infrastructure/interface layers map these to API codes."""

from __future__ import annotations


class DomainError(Exception):
    """Base class for deterministic domain rejections."""

    code = "DOMAIN_VALIDATION_FAILED"
    http_status = 422

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class InvalidStateTransition(DomainError):
    pass


class VersionConflict(DomainError):
    code = "VERSION_CONFLICT"
    http_status = 409


class SessionClosed(DomainError):
    code = "SESSION_CLOSED"
    http_status = 409


class SequenceBlocked(DomainError):
    code = "MESSAGE_SEQUENCE_BLOCKED"
    http_status = 409


class SensitiveContentRejected(DomainError):
    code = "SENSITIVE_CONTENT_REQUIRES_REDACTION"
    http_status = 422


class AuthorizationDenied(DomainError):
    code = "FORBIDDEN"
    http_status = 403


class ResourceNotFound(DomainError):
    code = "RESOURCE_NOT_FOUND"
    http_status = 404


class Unauthenticated(DomainError):
    code = "UNAUTHENTICATED"
    http_status = 401


class RateLimited(DomainError):
    code = "RATE_LIMITED"
    http_status = 429


class LLMProviderError(DomainError):
    code = "LLM_PROVIDER_ERROR"
    http_status = 502


class EvidenceRequired(DomainError):
    """A requirement/field cannot exist without a locatable source."""


class ConfirmationRuleViolation(DomainError):
    """e.g. AI_SUGGESTION used as confirmation evidence, or auto-confirmation."""
