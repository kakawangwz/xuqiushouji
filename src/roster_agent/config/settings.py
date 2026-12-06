"""Environment validation (FR-038, constitution: secrets never defaulted in prod)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET_PREFIX = "dev-only"
_MIN_LOCAL_SECRET_LENGTH = 32
_DEFAULT_DEV_SUBJECTS = (
    "wang.nurse",
    "li.editor",
    "zhao.policy",
    "admin.tenant",
    "admin.platform.one",
    "admin.platform.two",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        # Let validators handle comma-separated values instead of forcing JSON.
        enable_decoding=False,
    )

    app_env: Literal["local", "test", "staging", "production"] = "local"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://app_runtime:change-me-runtime@localhost:5432/roster"
    migration_database_url: str = "postgresql+psycopg://app_migrator:change-me-migrator@localhost:5432/roster"
    #: 20 + 20 per process covers 100 concurrent requests with short units of
    #: work while staying under PostgreSQL's default max_connections when the
    #: API and one worker run side by side (40 + 40).
    db_pool_size: int = 20
    db_max_overflow: int = 20
    db_pool_timeout: float = 30.0
    db_pool_recycle: int = 1800
    db_echo: bool = False

    redis_url: str = "redis://localhost:6379/0"

    auth_mode: Literal["local", "oidc"] = "local"
    local_auth_secret: str = "dev-only-change-me-at-least-32-bytes-long"
    local_auth_token_ttl_seconds: int = 8 * 3600
    oidc_issuer: str | None = None
    oidc_audience: str | None = None
    oidc_jwks_url: str | None = None
    cookie_secure: bool = False

    #: Local Web harness only: passwordless dev login and user switching.
    dev_auto_login_default_subject: str = "wang.nurse"
    dev_auto_login_subjects: list[str] = Field(default_factory=lambda: list(_DEFAULT_DEV_SUBJECTS))

    llm_provider: Literal["mock", "http"] = "mock"
    llm_http_endpoint: str | None = None
    llm_http_api_key: str | None = None
    llm_http_model: str = "mock-roster-model"
    #: ``json_schema`` for providers with strict structured output; ``json_object``
    #: for OpenAI-compatible providers such as DeepSeek that only support JSON mode.
    llm_response_format: Literal["json_schema", "json_object"] = "json_schema"
    llm_max_tokens: int = 4096
    llm_timeout_seconds: float = 20.0
    assistant_reply_enabled: bool = True
    assistant_reply_timeout_seconds: float = Field(default=10.0, ge=1.0, le=60.0)
    assistant_reply_max_attempts: int = Field(default=2, ge=1, le=3)

    dlp_ruleset_version: str = "dlp-2026-11"
    dlp_enforcement: Literal["block", "redact"] = "block"
    retention_policy_version: str = "1.0"
    retention_automatic_purge: bool = False

    cors_allow_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    msg_max_chars: int = 2000

    #: Session lease duration for the drain worker.
    session_lease_seconds: int = 60
    #: How many recent turns the context builder may include.
    context_recent_turns: int = 20

    @field_validator("cors_allow_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("dev_auto_login_subjects", mode="before")
    @classmethod
    def _split_dev_subjects(cls, value: object) -> object:
        if isinstance(value, str):
            items = [item.strip() for item in value.split(",") if item.strip()]
            return list(dict.fromkeys(items))
        if isinstance(value, (list, tuple)):
            items = [str(item).strip() for item in value if str(item).strip()]
            return list(dict.fromkeys(items))
        return value

    @property
    def is_production(self) -> bool:
        return self.app_env in {"staging", "production"}

    @property
    def dev_auto_login_allowed(self) -> bool:
        return self.app_env in {"local", "test"} and self.auth_mode == "local"

    @model_validator(mode="after")
    def _validate_production_safety(self) -> Settings:
        if not self.dev_auto_login_subjects:
            raise ValueError("DEV_AUTO_LOGIN_SUBJECTS must contain at least one subject")
        if self.dev_auto_login_default_subject not in self.dev_auto_login_subjects:
            raise ValueError("DEV_AUTO_LOGIN_DEFAULT_SUBJECT must be present in DEV_AUTO_LOGIN_SUBJECTS")
        if self.auth_mode == "local":
            if len(self.local_auth_secret) < _MIN_LOCAL_SECRET_LENGTH:
                raise ValueError(f"LOCAL_AUTH_SECRET must be at least {_MIN_LOCAL_SECRET_LENGTH} characters")
            if self.is_production and self.local_auth_secret.startswith(_DEV_SECRET_PREFIX):
                raise ValueError("The development LOCAL_AUTH_SECRET must never be used in production")
        if self.auth_mode == "oidc":
            missing = [
                name
                for name, value in (
                    ("OIDC_ISSUER", self.oidc_issuer),
                    ("OIDC_AUDIENCE", self.oidc_audience),
                    ("OIDC_JWKS_URL", self.oidc_jwks_url),
                )
                if not value
            ]
            if missing:
                raise ValueError(f"AUTH_MODE=oidc requires {', '.join(missing)}")
        if self.llm_provider == "http" and not self.llm_http_endpoint:
            raise ValueError("LLM_PROVIDER=http requires LLM_HTTP_ENDPOINT")
        if self.llm_max_tokens <= 0 or self.llm_max_tokens > 65536:
            raise ValueError("LLM_MAX_TOKENS must be between 1 and 65536")
        if self.dlp_enforcement != "block":
            # Redaction-only is not an accepted production posture (SC-013).
            raise ValueError("DLP_ENFORCEMENT must be 'block'")
        if self.retention_automatic_purge:
            raise ValueError(
                "Automatic purge is out of scope for the MVP; use the controlled deletion workflow (FR-042)"
            )
        if self.msg_max_chars <= 0 or self.msg_max_chars > 10_000:
            raise ValueError("MSG_MAX_CHARS must be between 1 and 10000")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
