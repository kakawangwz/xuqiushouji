"""Generic repository helpers + opaque cursor pagination."""

from __future__ import annotations

import base64
import binascii
import contextlib
import json
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from sqlalchemy import Select, select, tuple_
from sqlalchemy.orm import Session

from roster_agent.infrastructure.db.base import Base

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 100


def clamp_limit(limit: int | None) -> int:
    if not limit or limit < 1:
        return DEFAULT_PAGE_SIZE
    return min(limit, MAX_PAGE_SIZE)


def encode_cursor(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_cursor(cursor: str | None) -> dict[str, Any] | None:
    if not cursor:
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")))
    except (ValueError, binascii.Error, UnicodeDecodeError) as exc:
        raise ValueError("Invalid pagination cursor") from exc
    if not isinstance(data, dict):
        raise ValueError("Invalid pagination cursor")
    return data


class BaseRepository[ModelT: Base]:
    model: type[ModelT]

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, tenant_id: uuid.UUID, entity_id: uuid.UUID) -> ModelT | None:
        stmt = select(self.model).where(
            self.model.tenant_id == tenant_id,  # type: ignore[attr-defined]
            self.model.id == entity_id,  # type: ignore[attr-defined]
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def require(self, tenant_id: uuid.UUID, entity_id: uuid.UUID) -> ModelT:
        from roster_agent.domain.errors import ResourceNotFound

        entity = self.get(tenant_id, entity_id)
        if entity is None:
            raise ResourceNotFound("Resource not found")
        return entity

    def add(self, entity: ModelT) -> ModelT:
        self.session.add(entity)
        self.session.flush()
        return entity

    def paginate(
        self,
        stmt: Select,
        *,
        limit: int | None,
        order_column: Any,
        id_column: Any,
        cursor: dict[str, Any] | None = None,
        cursor_values: Callable[[Any], dict[str, Any]] | None = None,
        descending: bool = True,
    ) -> tuple[list[Any], str | None]:
        """Keyset pagination over ``(order_column, id_column)``.

        ``cursor`` is the decoded payload; ``cursor_values`` serialises a row into
        the next cursor payload.  Ordering must match the caller's SELECT order.
        """
        size = clamp_limit(limit)
        if cursor is not None:
            key = cursor.get("k")
            last_id = cursor.get("id")
            if key is not None and last_id is not None:
                parsed_key: Any = key
                with contextlib.suppress(ValueError):
                    parsed_key = datetime.fromisoformat(str(key))
                comparison = (
                    tuple_(order_column, id_column) < tuple_(parsed_key, uuid.UUID(str(last_id)))
                    if descending
                    else tuple_(order_column, id_column) > tuple_(parsed_key, uuid.UUID(str(last_id)))
                )
                stmt = stmt.where(comparison)
        rows = list(self.session.execute(stmt.limit(size + 1)).scalars())
        if len(rows) <= size:
            return rows, None
        rows = rows[:size]
        last = rows[-1]
        payload = (
            cursor_values(last)
            if cursor_values is not None
            else {
                "k": (
                    getattr(last, order_column.key).isoformat()
                    if isinstance(getattr(last, order_column.key), datetime)
                    else str(getattr(last, order_column.key))
                ),
                "id": str(getattr(last, id_column.key)),
            }
        )
        return rows, encode_cursor(payload)
