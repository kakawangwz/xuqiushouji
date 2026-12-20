"""One-off ops script: reset legacy PAUSED sessions to COLLECTING.

The chat-only launch no longer exposes HTTP session controls, so a historical
PAUSED session would otherwise be unreachable.  This script is idempotent and
writes one audit event per changed session.
"""

from __future__ import annotations

import argparse
import sys
from typing import Any

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from roster_agent.config.settings import get_settings
from roster_agent.infrastructure.audit.audit_service import AuditService
from roster_agent.infrastructure.db.models.session import Session
from roster_agent.infrastructure.db.repositories.audit_repository import AuditRepository


def reset_paused_sessions(db: Any, *, dry_run: bool = False, audit: Any | None = None) -> int:
    """Reset every PAUSED row to COLLECTING; return the number of rows changed."""
    rows = list(db.execute(select(Session).where(Session.status == "PAUSED")).scalars())
    if dry_run or not rows:
        return len(rows)
    recorder = audit or AuditService(AuditRepository(db))
    for session in rows:
        before = session.status
        session.status = "COLLECTING"
        db.flush()
        recorder.record(
            tenant_id=session.tenant_id,
            action="session.paused_reset",
            resource_type="SESSION",
            resource_id=session.id,
            before={"status": before},
            after={"status": "COLLECTING"},
        )
    return len(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    settings = get_settings()
    engine = create_engine(settings.migration_database_url, future=True)
    session_factory = sessionmaker(bind=engine, future=True)
    db = session_factory()
    try:
        changed = reset_paused_sessions(db, dry_run=args.dry_run)
        if args.dry_run:
            db.rollback()
            print(f"DRY-RUN: {changed} PAUSED session(s) would be reset")  # noqa: T201
        else:
            db.commit()
            print(f"RESET: {changed} PAUSED session(s) moved to COLLECTING")  # noqa: T201
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
