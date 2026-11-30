"""Redis Pub/Sub wake-ups.

Events themselves live in ``session_events``; Redis only tells an open SSE
connection "there might be a new fact, go read the database".  If Redis is down
the client still recovers via polling/``Last-Event-ID``.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from dataclasses import dataclass

import redis

_CHANNEL_PREFIX = "session-events"


def channel_for(session_id: uuid.UUID | str) -> str:
    return f"{_CHANNEL_PREFIX}:{session_id}"


@dataclass(frozen=True, slots=True)
class Wakeup:
    session_id: str
    latest_event_seq: int | None = None


class Notifier:
    def __init__(self, redis_url: str) -> None:
        self.redis_url = redis_url
        self._client = redis.Redis.from_url(redis_url, decode_responses=True)

    def publish(self, session_id: uuid.UUID | str, latest_event_seq: int | None = None) -> None:
        payload = json.dumps({"session_id": str(session_id), "latest_event_seq": latest_event_seq})
        try:
            self._client.publish(channel_for(session_id), payload)
        except redis.RedisError:
            # Wake-ups are best effort; the SSE loop also polls session_events.
            return

    def listen(self, session_id: uuid.UUID | str, *, timeout: float = 15.0) -> Iterator[Wakeup]:
        client = redis.Redis.from_url(self.redis_url, decode_responses=True)
        pubsub = client.pubsub(ignore_subscribe_messages=True)
        pubsub.subscribe(channel_for(session_id))
        try:
            while True:
                message = pubsub.get_message(timeout=timeout)
                if message is None:
                    yield Wakeup(session_id=str(session_id), latest_event_seq=None)
                    continue
                try:
                    data = json.loads(message["data"])
                except (KeyError, json.JSONDecodeError):
                    continue
                yield Wakeup(
                    session_id=str(data.get("session_id", session_id)),
                    latest_event_seq=data.get("latest_event_seq"),
                )
        finally:
            pubsub.close()
            client.close()


class NullNotifier:
    """No-op notifier for tests and single-process runs."""

    def publish(self, session_id: uuid.UUID | str, latest_event_seq: int | None = None) -> None:
        return None

    def listen(self, session_id: uuid.UUID | str, *, timeout: float = 15.0) -> Iterator[Wakeup]:
        import time

        while True:
            time.sleep(timeout)
            yield Wakeup(session_id=str(session_id))
