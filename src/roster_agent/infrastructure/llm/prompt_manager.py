"""Versioned prompt loading + content hashing (constitution IV).

Prompts live in ``templates/prompts/<code>/<version>/`` and are Git-managed.
Each analysis records ``prompt_version`` and ``prompt_hash`` so a historical
analysis can always be tied to the exact prompt that produced it.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from roster_agent.domain.errors import DomainError

DEFAULT_PROMPT_ROOT = Path(__file__).resolve().parents[3] / ".." / "templates" / "prompts"
ANALYSIS_PROMPT_CODE = "analysis_proposal"
ANALYSIS_SCHEMA_VERSION = "1.1"
PROMPT_SCHEMA_VERSIONS: dict[str, str] = {
    "analysis_proposal": "1.1",
    "assistant_reply": "1.0",
    "redirect_reply": "1.0",
}


@dataclass(frozen=True, slots=True)
class PromptTemplate:
    code: str
    version: str
    system_prompt: str
    output_schema: dict
    schema_version: str
    content_hash: str


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class PromptManager:
    def __init__(self, root: Path | None = None) -> None:
        resolved = root or DEFAULT_PROMPT_ROOT
        self.root = resolved.resolve()

    def _versions(self, code: str) -> list[str]:
        base = self.root / code
        if not base.is_dir():
            return []
        return sorted((entry.name for entry in base.iterdir() if entry.is_dir()), key=_version_key)

    def get(self, code: str = ANALYSIS_PROMPT_CODE, version: str | None = None) -> PromptTemplate:
        versions = self._versions(code)
        if not versions:
            raise DomainError(
                "No prompt versions found", details={"prompt_code": code, "root": str(self.root)}
            )
        chosen = version or versions[-1]
        directory = self.root / code / chosen
        system_path = directory / "system.md"
        schema_path = directory / "output_schema.json"
        if not system_path.is_file() or not schema_path.is_file():
            raise DomainError(
                "Prompt version is incomplete",
                details={"prompt_code": code, "version": chosen},
            )
        system_prompt = system_path.read_text(encoding="utf-8")
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        content_hash = _sha256(system_prompt + "\n" + json.dumps(schema, sort_keys=True, ensure_ascii=False))
        return PromptTemplate(
            code=code,
            version=chosen,
            system_prompt=system_prompt,
            output_schema=schema,
            schema_version=PROMPT_SCHEMA_VERSIONS.get(code, ANALYSIS_SCHEMA_VERSION),
            content_hash=content_hash,
        )


def _version_key(version: str) -> tuple[int, ...]:
    parts: list[int] = []
    for piece in version.replace("v", "").split("."):
        try:
            parts.append(int(piece))
        except ValueError:
            parts.append(0)
    return tuple(parts)
