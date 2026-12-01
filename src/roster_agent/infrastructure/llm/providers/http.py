"""HTTP provider for an OpenAI-compatible model endpoint.

Supports two structured-output modes:

* ``json_schema`` -- strict structured output (OpenAI and compatible gateways);
* ``json_object`` -- JSON mode used by DeepSeek and others.  The schema is
  appended to the system prompt because JSON mode does not accept one.

The provider is deliberately dumb: send prompt + schema, parse JSON, return it.
All validation and decision-making happens in the application layer.  Errors
never include prompt text, message text or credentials.
"""

from __future__ import annotations

import json
import time
from typing import Any

import httpx

from roster_agent.domain.errors import LLMProviderError
from roster_agent.infrastructure.llm.base import LLMRequest, LLMResponse
from roster_agent.infrastructure.observability.metrics import record_llm
from roster_agent.infrastructure.observability.tracing import span

_JSON_FENCE = "```"


class HttpProvider:
    name = "http"

    def __init__(
        self,
        *,
        endpoint: str,
        api_key: str | None,
        model: str,
        timeout_seconds: float = 20.0,
        response_format: str = "json_schema",
        max_tokens: int = 4096,
    ) -> None:
        if response_format not in {"json_schema", "json_object"}:
            raise ValueError("response_format must be 'json_schema' or 'json_object'")
        self.endpoint = endpoint
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.response_format = response_format
        self.max_tokens = max_tokens

    def _body(self, request: LLMRequest) -> dict[str, Any]:
        system_prompt = request.system_prompt
        if self.response_format == "json_object":
            schema_text = json.dumps(request.output_schema, ensure_ascii=False)
            system_prompt = (
                f"{system_prompt}\n\n# 输出 JSON Schema（必须严格遵守；只输出 JSON）\n{schema_text}"
            )
            response_format: dict[str, Any] = {"type": "json_object"}
        else:
            response_format = {
                "type": "json_schema",
                "json_schema": {
                    "name": "AnalysisProposal",
                    "strict": True,
                    "schema": request.output_schema,
                },
            }
        return {
            "model": self.model,
            "temperature": 0,
            "max_tokens": self.max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": request.user_content},
            ],
            "response_format": response_format,
        }

    def analyze(self, request: LLMRequest) -> LLMResponse:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        started = time.perf_counter()
        try:
            with span("llm.analyze", provider=self.name, model=self.model):
                response = httpx.post(
                    self.endpoint,
                    json=self._body(request),
                    headers=headers,
                    timeout=min(request.timeout_seconds, self.timeout_seconds),
                )
                response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            record_llm(self.name, "FAILED", (time.perf_counter() - started) * 1000, None)
            raise LLMProviderError(
                "Model endpoint returned an error",
                details={"status_code": exc.response.status_code},
            ) from exc
        except httpx.HTTPError as exc:
            record_llm(self.name, "FAILED", (time.perf_counter() - started) * 1000, None)
            raise LLMProviderError("Model endpoint failed") from exc
        elapsed = int((time.perf_counter() - started) * 1000)
        try:
            data = response.json()
        except json.JSONDecodeError as exc:
            raise LLMProviderError("Model endpoint returned non-JSON") from exc
        try:
            content = data["choices"][0]["message"]["content"]
            payload = json.loads(_strip_fences(content)) if isinstance(content, str) else content
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise LLMProviderError("Model response did not contain a JSON proposal") from exc
        usage = data.get("usage") or {}
        record_llm(self.name, "SUCCESS", elapsed, usage.get("prompt_tokens"))
        return LLMResponse(
            payload=payload,
            provider=self.name,
            model=str(data.get("model") or self.model),
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
            latency_ms=elapsed,
        )


def _strip_fences(content: str) -> str:
    """Some OpenAI-compatible servers still wrap JSON in Markdown fences."""
    text = content.strip()
    if not text.startswith(_JSON_FENCE):
        return text
    text = text[len(_JSON_FENCE) :]
    if text.startswith("json"):
        text = text[4:]
    return text.strip().removesuffix(_JSON_FENCE).strip()
