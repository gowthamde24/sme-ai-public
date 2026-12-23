"""The one real model adapter: the Anthropic Messages API over httpx. Nothing provider-specific
exists outside this file.

Off unless configured (the wiring needs a model id, a key, the prices and the owner's
spend-cap confirmation); every test uses httpx.MockTransport. The adapter puts our own
constant policy text in the `system` field and everything else, with the untrusted block LAST,
in the user turn. It makes one request per call (no retries), maps every provider failure to a
constant code, and never puts the key, the URL, the request or the response body into an
exception or a log line."""

from __future__ import annotations

import base64
import logging
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.agents.llm.interface import (
    LlmBadResponse,
    LlmRateLimited,
    LlmRejected,
    LlmRequest,
    LlmResponse,
    LlmTimeout,
    LlmUnavailable,
    ToolCall,
    Trust,
    Usage,
)

logger = logging.getLogger("app.agents.llm.anthropic")

API_VERSION = "2023-06-01"
# how a call ended, as closed words (the log may keep these; nothing the model wrote)
_STOP_WORDS = {
    "end_turn": "end_turn",
    "tool_use": "tool_use",
    "max_tokens": "max_tokens",
    "refusal": "refusal",
    "stop_sequence": "end_turn",
}
DEFAULT_BASE_URL = "https://api.anthropic.com"


@dataclass(frozen=True)
class AnthropicConfig:
    api_key: str = field(repr=False)
    model: str
    input_micros_per_mtok: int
    output_micros_per_mtok: int
    base_url: str = DEFAULT_BASE_URL
    timeout_seconds: float = 30.0

    def __post_init__(self) -> None:
        if not self.api_key.strip() or not self.model.strip():
            raise ValueError("an API key and a model id are required")
        if self.input_micros_per_mtok <= 0 or self.output_micros_per_mtok <= 0:
            # a zero price would make every call look free to the spend cap: fail closed
            raise ValueError("prices must be positive")
        if self.timeout_seconds <= 0:
            raise ValueError("the timeout must be positive")
        if not self.base_url.startswith("https://"):
            raise ValueError("the base URL must use https")


def _count(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise LlmBadResponse
    return value


# tried in this order until the model accepts one; None: the field is not sent
_THINKING_FORMS: tuple[str | None, ...] = ("disabled", "between_tools", None)


class AnthropicClient:
    supports_attachments = True   # job EC: Claude reads pictures and PDFs (scanned ones too)

    def __init__(self, config: AnthropicConfig, *, client: httpx.Client | None = None) -> None:
        self._config = config
        self._client = client or httpx.Client()
        # how this model is told not to think (`no_thinking`): "disabled", else "between_tools"
        # (the phone client's rule, app/conversation/providers.py), else nothing at all: most
        # newer models refuse both, and a slower answer beats none; learnt once per client
        self._thinking_form: str | None = _THINKING_FORMS[0]

    def __repr__(self) -> str:
        return f"AnthropicClient(model={self._config.model})"

    @property
    def model_id(self) -> str:
        return self._config.model

    # ------------------------------------------------------------------ request
    def _payload(self, request: LlmRequest, form: str | None = None) -> dict[str, Any]:
        system = "\n\n".join(b.text for b in request.blocks if b.trust is Trust.SYSTEM)
        trusted = [b.text for b in request.blocks if b.trust is Trust.TRUSTED]
        untrusted = [b.text for b in request.blocks if b.trust is Trust.UNTRUSTED]
        parts: list[dict[str, Any]] = []
        for a in request.attachments:
            data = base64.b64encode(a.data).decode("ascii")
            source = {"type": "base64", "media_type": a.media_type, "data": data}
            parts.append({"type": a.kind, "source": source})
        parts += [{"type": "text", "text": text} for text in (*trusted, *untrusted)]
        tools = [
            {"name": t.name, "description": t.description, "input_schema": t.input_schema}
            for t in (*request.tools, *([request.final_result] if request.final_result else []))
        ]
        payload: dict[str, Any] = {
            "model": self._config.model,
            "max_tokens": request.max_output_tokens,
            "messages": [{"role": "user", "content": parts}],
            "tools": tools,
            "tool_choice": {"type": "tool", "name": request.final_result.name}
            if request.force_final and request.final_result
            else {"type": "auto"},
        }
        if system:
            payload["system"] = system
        if form is not None and request.no_thinking and _thinks_by_default(self._config.model):
            payload["thinking"] = {"type": form}
        return payload

    def complete(self, request: LlmRequest) -> LlmResponse:
        form = self._thinking_form
        response = self._post(request, form)
        while (
            form is not None
            and response.status_code == 400
            and "thinking" in self._payload(request, form)
            and "thinking" in response.text.lower()
        ):
            form = _THINKING_FORMS[_THINKING_FORMS.index(form) + 1]
            response = self._post(request, form)
        if form != self._thinking_form and response.is_success:
            self._thinking_form = form   # this model's own form: remembered
            logger.info("anthropic: no_thinking is now %s for this model", form or "left out")
        return self._checked(response, request)

    def _post(self, request: LlmRequest, form: str | None) -> httpx.Response:
        try:
            return self._client.post(
                f"{self._config.base_url}/v1/messages",
                headers={
                    "x-api-key": self._config.api_key,
                    "anthropic-version": API_VERSION,
                    "content-type": "application/json",
                },
                json=self._payload(request, form),
                timeout=self._config.timeout_seconds,
            )
        except httpx.TimeoutException:
            logger.warning("anthropic call timed out")
            raise LlmTimeout from None
        except httpx.HTTPError as exc:
            # the text of a transport error can contain the URL and the headers: the class
            # only
            logger.warning("anthropic call failed: %s", exc.__class__.__name__)
            raise LlmUnavailable from None

    def _checked(self, response: httpx.Response, request: LlmRequest) -> LlmResponse:
        if response.status_code == 429:
            logger.warning("anthropic call rate limited")
            raise LlmRateLimited
        if response.status_code >= 500:
            logger.warning("anthropic call failed: http=%s", response.status_code)
            raise LlmUnavailable
        if not response.is_success:
            logger.warning("anthropic call rejected: http=%s", response.status_code)
            raise LlmRejected
        return self._parse(response, request)

    # ------------------------------------------------------------------ response
    def _parse(self, response: httpx.Response, request: LlmRequest) -> LlmResponse:
        try:
            data = response.json()
        except ValueError:
            raise LlmBadResponse from None
        if not isinstance(data, dict) or not isinstance(data.get("content"), list):
            raise LlmBadResponse
        usage = data.get("usage")
        if not isinstance(usage, dict):
            raise LlmBadResponse
        tokens_in, tokens_out = (
            _count(usage.get("input_tokens")),
            _count(usage.get("output_tokens")),
        )
        final_name = request.final_result.name if request.final_result else None
        calls: list[ToolCall] = []
        structured: dict[str, Any] | None = None
        wrote_text = False
        for block in data["content"]:
            if not isinstance(block, dict):
                raise LlmBadResponse
            if block.get("type") != "tool_use":
                is_text = block.get("type") == "text" and str(block.get("text") or "").strip()
                wrote_text = wrote_text or bool(is_text)
                continue  # plain text from the model is never data
            name, arguments = block.get("name"), block.get("input")
            if not isinstance(name, str) or not isinstance(arguments, dict):
                raise LlmBadResponse
            if name == final_name:
                structured = arguments
            else:
                calls.append(ToolCall(name=name, arguments=arguments))
        micros = (
            tokens_in * self._config.input_micros_per_mtok
            + tokens_out * self._config.output_micros_per_mtok
            + 999_999
        ) // 1_000_000
        return LlmResponse(
            tool_calls=tuple(calls),
            structured=structured,
            usage=Usage(tokens_in, tokens_out, micros),
            stop=_STOP_WORDS.get(str(data.get("stop_reason")), "other")
            if data.get("stop_reason")
            else "",
            wrote_text=wrote_text,
        )


def _thinks_by_default(model: str) -> bool:
    """The models that think before they answer unless told not to (the 5.x family)."""
    return model.startswith(
        ("claude-haiku-5", "claude-sonnet-5", "claude-opus-5", "claude-fable-5")
    )
