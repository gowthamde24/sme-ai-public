"""One closed word per thing that can go wrong at a provider (the contract's error codes). Carries no text from the provider."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Literal

Code = Literal["credentials_rejected", "plan_too_low", "rate_limited", "unavailable", "template_not_ready", "invalid_request"]


class ProviderError(Exception):
    def __init__(self, code: Code, *, retry_after_s: int | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.retry_after_s = retry_after_s
