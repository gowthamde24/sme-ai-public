"""A WhatsApp account, a phone-number registration and a phone number are bound by the server's identity, for the person (app/server_calls.py)."""

# ruff: noqa: E501

from __future__ import annotations

import base64
import json
import uuid
from typing import Any

from pydantic import SecretStr

from app.config import Settings
from app.phone_kyc.repository import PostgrestKycRepository
from app.phone_numbers.repository import PostgrestNumbersRepository
from app.server_calls import server_token_of, user_of
from app.whatsapp.repository import PostgrestWhatsAppRepository

USER = "6b1c1b3e-0d5a-4c8e-9d3f-0a1b2c3d4e5f"
TENANT = uuid.UUID(int=7)


def token_of(sub: str) -> str:
    part = base64.urlsafe_b64encode(json.dumps({"sub": sub}).encode()).decode().rstrip("=")
    return f"h.{part}.s"


class Rpc:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((token, function, args))
        return {}


def test_the_person_is_read_from_the_token_and_a_bad_token_names_nobody() -> None:
    assert user_of(token_of(USER)) == USER and user_of("nonsense") is None and user_of("a.!!.c") is None


def test_with_a_server_identity_each_save_goes_through_it_naming_the_person() -> None:
    rpc = Rpc()
    kyc = PostgrestKycRepository("http://x", "k", rpc=rpc, server_token=lambda: "server")  # type: ignore[arg-type]
    kyc.save(token_of(USER), TENANT, uuid.UUID(int=1), "gst", None, None, "accepted", None)
    numbers = PostgrestNumbersRepository("http://x", "k", rpc=rpc, server_token=lambda: "server")  # type: ignore[arg-type]
    numbers.attach(token_of(USER), TENANT, "+919800000001", "ref", "sub")
    assert [(t, f, a["p_user"]) for t, f, a in rpc.calls] == [("server", "phone_kyc_save_for", USER), ("server", "phone_number_attach_for", USER)]


def test_without_one_the_persons_own_token_calls_the_old_function() -> None:
    rpc = Rpc()
    PostgrestKycRepository("http://x", "k", rpc=rpc).save(token_of(USER), TENANT, uuid.UUID(int=1), "gst", None, None, "preparing", None)  # type: ignore[arg-type]
    assert [(t, f) for t, f, _ in rpc.calls] == [(token_of(USER), "phone_kyc_save")] and "p_user" not in rpc.calls[0][2]


def test_the_whatsapp_account_save_uses_the_server_too(monkeypatch: Any) -> None:
    repo = PostgrestWhatsAppRepository("http://x", "k", server_token=lambda: "server")
    seen: list[tuple[str, str, dict[str, Any]]] = []
    def record(token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        seen.append((token, function, args))
        return {}

    monkeypatch.setattr(repo, "_object", record)
    repo.account_save(token_of(USER), TENANT, {"p_waba_id": "1"})
    assert seen[0][:2] == ("server", "whatsapp_account_save_for") and seen[0][2]["p_user"] == USER


def test_the_server_identity_exists_only_where_the_scheduler_account_is_set() -> None:
    class Config:
        supabase_url, anon_key = "http://x", "k"

    assert server_token_of(Settings(api_env="development"), Config()) is None
    assert callable(server_token_of(Settings(api_env="development", scheduler_email="s@example.test", scheduler_password=SecretStr("x" * 12)), Config()))


def test_typing_a_whatsapp_accounts_ids_by_hand_is_off_unless_the_setting_says_so() -> None:
    assert Settings(api_env="development").whatsapp_manual_account is False


class _SecondStepOn:
    def account_security(self, token: str) -> dict[str, Any]:
        return {"second_factor_on": True}


def test_each_route_that_reaches_a_server_save_asks_for_the_second_step_first() -> None:
    from tests.fakes import TENANT_A, auth, make_client

    client, _ = make_client(workspace=_SecondStepOn(), whatsapp=object(), phone_kyc=object(), phone_numbers=object())
    base = f"/v1/tenants/{TENANT_A.id}"
    weak = auth("a_owner", aal="aal1")
    calls = [
        ("post", f"{base}/whatsapp/connect", {"code": "x" * 12, "waba_id": "1", "phone_number_id": "2"}),
        ("put", f"{base}/whatsapp/account", {"waba_id": "1", "phone_number_id": "2", "display_phone": "+91 98765 43210", "coexistence": True, "token_ref": "default"}),
        ("post", f"{base}/phone-kyc", {"kyc_id": str(uuid.uuid4()), "doc_kind": "gst"}),
        ("post", f"{base}/phone-line", {"number": "+919800000001"}),
    ]
    for method, path, body in calls:
        got = getattr(client, method)(path, json=body, headers=weak)
        assert got.status_code == 403 and got.json()["error"]["code"] == "mfa_required", (path, got.status_code, got.text[:200])
