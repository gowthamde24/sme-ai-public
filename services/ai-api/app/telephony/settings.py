"""The deployment's telephony switches as the gate reads them (job phone-calls part 1)."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

from app.connectors.phone import normalise
from app.telephony.gate import Mode, Settings


def gate_settings(settings: Any) -> Settings:
    """From the app settings. Anything but the three known modes is `off`; a sandbox number that is not a number is ignored (it can never be rung)."""
    mode: Mode = settings.telephony_mode if settings.telephony_mode in ("off", "sandbox", "live") else "off"
    numbers = frozenset(n for n in (normalise(part) for part in str(settings.telephony_sandbox_numbers).split(",")) if n)
    shop = frozenset(n for n in (normalise(part) for part in str(getattr(settings, "telephony_shop_numbers", "")).split(",")) if n)
    return Settings(mode=mode, live_confirmed=bool(settings.telephony_live_confirmed), sandbox_numbers=numbers, shop_numbers=shop, max_concurrent=max(1, int(settings.telephony_max_concurrent)),
                    outbound=bool(getattr(settings, "telephony_outbound", False)), return_calls=bool(getattr(settings, "hung_up_auto_call", False) and getattr(settings, "hung_up_call_back", False)), sandbox_ignores_hours=bool(getattr(settings, "telephony_sandbox_ignores_hours", False)), outbound_real=bool(getattr(settings, "outbound_real", False)))


def phone_llm_choice(settings: Any) -> tuple[str, float]:
    """(\"haiku\" | \"sarvam\", the first-token deadline in seconds). Anything but \"sarvam\" is Haiku; the deadline is kept between half a second and four."""
    choice = "sarvam" if settings.telephony_llm == "sarvam" else "haiku"
    return choice, max(0.5, min(4.0, int(settings.telephony_first_token_ms) / 1000.0))
