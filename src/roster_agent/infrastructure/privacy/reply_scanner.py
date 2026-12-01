"""DLP adapter for assistant reply text (outbound scan)."""

from __future__ import annotations

from roster_agent.application.dto.reply import ReplyScanResult
from roster_agent.infrastructure.privacy.dlp import DLPGuard


class DLPReplyTextScanner:
    def __init__(self, guard: DLPGuard) -> None:
        self.guard = guard

    def scan(self, text: str) -> ReplyScanResult:
        result = self.guard.scan(text)
        if result.is_blocked:
            return ReplyScanResult(text="", status="BLOCKED")
        if result.hits:
            return ReplyScanResult(text=result.redacted_text, status="REDACTED")
        return ReplyScanResult(text=result.redacted_text, status="SAFE")
