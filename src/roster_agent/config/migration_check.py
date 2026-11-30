"""CI guard: the live database must match the ORM metadata.

Because the initial migration is metadata-bound, this check catches the failure
mode that matters: a model changed without a corresponding migration.
``alembic upgrade head`` on an empty database then ``python -m
roster_agent.config.migration_check`` must report no differences.
"""

from __future__ import annotations

import sys

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

from roster_agent.config.settings import get_settings
from roster_agent.infrastructure.db import models  # noqa: F401  (registers tables)
from roster_agent.infrastructure.db.base import Base


def main() -> int:
    settings = get_settings()
    engine = create_engine(settings.migration_database_url, future=True)
    with engine.connect() as connection:
        context = MigrationContext.configure(connection)
        differences = compare_metadata(context, Base.metadata)
    if not differences:
        print("OK: database matches ORM metadata")
        return 0
    print(f"DRIFT: {len(differences)} difference(s) between models and database")
    for difference in differences:
        print(f" - {difference}")
    return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
