"""Production takes payments only from a LIVE account (26 Nov 2026): the fake provider (signature `sig_fake_ok`) and a Razorpay TEST payment would be free money on a real wallet, so a production API without a live
account gets the closed provider and every payment door answers "not available". Development and staging are untouched."""

# ruff: noqa: E501

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from app.billing.errors import NotSupportedError
from app.billing.provider import ClosedBilling, OrderRequest
from app.config import Settings
from app.main import _billing_provider


def settings(**kw: Any) -> Settings:
    return Settings(**kw)


KEYS: dict[str, Any] = {"billing_razorpay_key_id": "rzp_test_ABCDEFGH123456", "billing_razorpay_key_secret": "s" * 24, "billing_razorpay_webhook_secret": "w" * 24}


def test_production_with_the_fake_provider_is_closed() -> None:
    assert isinstance(_billing_provider(settings(api_env="production", billing_provider="fake")), ClosedBilling)


def test_production_with_a_razorpay_test_key_is_closed() -> None:
    assert isinstance(_billing_provider(settings(api_env="production", billing_provider="razorpay", **KEYS)), ClosedBilling)


def test_production_with_a_live_key_and_the_owners_flag_is_the_real_provider() -> None:
    live = {**KEYS, "billing_razorpay_key_id": "rzp_live_ABCDEFGH123456"}   # a fake, synthetic key id (not a real account)
    provider = _billing_provider(settings(api_env="production", billing_provider="razorpay", razorpay_live_ok=True, **live))
    assert provider.mode == "live" and not isinstance(provider, ClosedBilling)


@pytest.mark.parametrize("env", ["development", "staging"])
def test_development_and_staging_keep_the_fake_and_the_test_provider(env: str) -> None:
    assert _billing_provider(settings(api_env=env, billing_provider="fake")).name == "fake"
    assert _billing_provider(settings(api_env=env, billing_provider="razorpay", **KEYS)).mode == "test"


def test_the_closed_provider_pays_nothing_and_credits_nothing() -> None:
    closed = ClosedBilling()
    assert closed.verify_order_payment("order_x", "pay_fake_x", "sig_fake_ok") is False, "the fake provider's own signature is worthless here"
    with pytest.raises(NotSupportedError):
        closed.create_order(OrderRequest(tenant_id="t", purpose="topup", amount_paise=10000, receipt="r"))
    with pytest.raises(NotSupportedError):
        closed.verify_webhook({}, b"{}")
    assert closed.events_until(datetime.now(UTC)) == []


CASHFREE: dict[str, Any] = {"cashfree_app_id": "TEST1138078515901d5c0c792e5f27e058708311", "cashfree_secret_key": "cfsk_ma_test_" + "a" * 24}


def test_the_staging_opt_in_lets_a_test_provider_through_and_nothing_else_does() -> None:
    from app.billing.cashfree import CashfreeBilling

    closed = _billing_provider(settings(api_env="production", billing_provider="cashfree", **CASHFREE))
    assert isinstance(closed, ClosedBilling), "production without the opt-in stays closed, even with a sandbox key"
    opened = _billing_provider(settings(api_env="production", billing_provider="cashfree", billing_test_provider_ok=True, **CASHFREE))
    assert isinstance(opened, CashfreeBilling) and opened.mode == "test"


def test_the_production_declared_settings_never_carry_the_staging_opt_in() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[3] / "deploy" / "settings"
    assert "BILLING_TEST_PROVIDER_OK" not in (root / "production" / "api.env").read_text()
    assert "BILLING_TEST_PROVIDER_OK=true" in (root / "staging" / "api.env").read_text()
