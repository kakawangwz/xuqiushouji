"""Per-request / per-task session factory.

Every unit of work opens its own ``Session``.  When a tenant is known the
transaction begins with ``set_config('app.tenant_id', ..., true)`` so PostgreSQL
RLS policies can enforce isolation even if an application filter is forgotten.
``SET LOCAL``/``set_config(..., true)`` are transaction-scoped, so the connection
returned to the pool cannot leak a tenant id to the next request.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from roster_agent.config.settings import Settings, get_settings

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def build_engine(settings: Settings | None = None, *, url: str | None = None) -> Engine:
    settings = settings or get_settings()
    return create_engine(
        url or settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_recycle=settings.db_pool_recycle,
        pool_pre_ping=True,
        echo=settings.db_echo,
        future=True,
    )


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = build_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(), autoflush=False, expire_on_commit=False, future=True
        )
    return _session_factory


def configure_engine(engine: Engine) -> None:
    """Test hook: inject an engine (and reset the cached factory)."""
    global _engine, _session_factory
    _engine = engine
    _session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def dispose_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


@contextmanager
def session_scope(tenant_id: uuid.UUID | str | None = None) -> Iterator[Session]:
    """Transactional unit of work.

    Commits on success, rolls back on any exception.  ``tenant_id`` must come
    from the authenticated membership -- never from request input.
    """
    session = get_session_factory()()
    try:
        if tenant_id is not None:
            session.execute(
                text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
                {"tenant_id": str(tenant_id)},
            )
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


@contextmanager
def read_scope(
    tenant_id: uuid.UUID | str | None = None, *, isolation: str = "READ COMMITTED"
) -> Iterator[Session]:
    """Read-only unit of work; used by report snapshots (REPEATABLE READ)."""
    session = get_session_factory()()
    try:
        # SET TRANSACTION must be the first statement in the transaction.
        if isolation != "READ COMMITTED":
            session.execute(text(f"SET TRANSACTION ISOLATION LEVEL {isolation}"))
        if tenant_id is not None:
            session.execute(
                text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
                {"tenant_id": str(tenant_id)},
            )
        yield session
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()
