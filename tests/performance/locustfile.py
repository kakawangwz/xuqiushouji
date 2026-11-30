"""SC-009 load model: 100 concurrent active sessions.

Read-only traffic by default so a local smoke run never calls the model.
Set ``LOCUST_ENABLE_WRITES=1`` to include message intake (2,000-char payload);
that requires a mock/approved model endpoint for the workers.

Example:
    uv run locust -f tests/performance/locustfile.py --headless \
      -u 100 -r 10 --run-time 5m --host http://127.0.0.1:8000
"""

from __future__ import annotations

import os
import uuid

from locust import HttpUser, between, task

BASE = "/api/v1"
SUBJECT = os.environ.get("LOCUST_SUBJECT", "wang.nurse")
PASSWORD = os.environ.get("LOCUST_PASSWORD", "Pilot-Ward-2026!")
ENABLE_WRITES = os.environ.get("LOCUST_ENABLE_WRITES", "0") == "1"
#: SC-009 cap: a single message is at most 2,000 characters.
MESSAGE_2000 = ("普通病区夜班至少 3 个护士；连续夜班不超过 3 天；休息至少 11 小时。" * 40)[:2000]


class RosterUser(HttpUser):
    wait_time = between(0.2, 1.0)

    def on_start(self) -> None:
        with self.client.post(
            f"{BASE}/auth/login",
            json={"issuer": "local", "subject": SUBJECT, "password": PASSWORD},
            name="POST /auth/login",
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(f"login failed: {response.status_code}")
                self.headers: dict[str, str] = {}
                self.session_id: str | None = None
                return
            self.headers = {"Authorization": f"Bearer {response.json()['access_token']}"}

        self.session_id: str | None = None
        if ENABLE_WRITES:
            # SC-009 models 100 concurrent *active sessions*: one per user.
            created = self.client.post(
                f"{BASE}/sessions",
                headers={**self.headers, "Idempotency-Key": str(uuid.uuid4())},
                json={
                    "title": f"locust-{uuid.uuid4().hex[:8]}",
                    "template_code": "hospital_roster_general",
                    "scenario_type": "NEW_SYSTEM",
                    "scope": {},
                },
                name="POST /sessions",
            )
            if created.status_code == 201:
                self.session_id = created.json().get("session_id")
            return

        listed = self.client.get(f"{BASE}/sessions", headers=self.headers, name="GET /sessions")
        items = listed.json().get("items", []) if listed.status_code == 200 else []
        self.session_id = items[0]["session_id"] if items else None

    @task(5)
    def list_sessions(self) -> None:
        if self.headers:
            self.client.get(f"{BASE}/sessions", headers=self.headers, name="GET /sessions")

    @task(3)
    def list_requirements(self) -> None:
        if self.headers and self.session_id:
            self.client.get(
                f"{BASE}/sessions/{self.session_id}/requirements",
                headers=self.headers,
                name="GET /sessions/{id}/requirements",
            )

    @task(2)
    def list_messages(self) -> None:
        if self.headers and self.session_id:
            self.client.get(
                f"{BASE}/sessions/{self.session_id}/messages",
                headers=self.headers,
                name="GET /sessions/{id}/messages",
            )

    @task(1)
    def send_message(self) -> None:
        if not ENABLE_WRITES or not self.headers or not self.session_id:
            return
        self.client.post(
            f"{BASE}/sessions/{self.session_id}/messages",
            headers={**self.headers, "Idempotency-Key": str(uuid.uuid4())},
            json={"content": MESSAGE_2000},
            name="POST /sessions/{id}/messages (2000 chars)",
        )
