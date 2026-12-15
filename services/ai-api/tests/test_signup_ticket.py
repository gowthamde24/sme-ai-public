# ruff: noqa: E501
"""The sign-up ticket route (15 Dec 2026): a ticket only after Turnstile passed, calm {ok:false} otherwise, unreachable told apart, one rate limit."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.deps import get_runtime
from app.dpdp.captcha import FakeCaptcha
from app.errors import install_error_handlers
from app.integrations.ratelimit import SlidingWindow
from app.signup_ticket import public_router


class Checker(FakeCaptcha):
    def check(self, token: str | None, remote_ip: str | None) -> str:
        if token == "down":
            return "unreachable"
        return "ok" if token == "pass" else "bad"


class FakeService:
    def __init__(self, fail: bool = False) -> None:
        self.asked: list[str] = []
        self.fail = fail

    def issue(self, email: str) -> dict[str, Any]:
        if self.fail:
            raise RuntimeError("database said no")
        self.asked.append(email)
        return {"ticket": "t" * 64, "expires_at": "2026-12-15T18:00:00Z"}


def client(service: Any = None, per_minute: int = 60) -> tuple[TestClient, Any]:
    app = FastAPI()
    install_error_handlers(app)
    app.include_router(public_router)
    runtime = SimpleNamespace(signup_ticket=service, dpdp=SimpleNamespace(checker=Checker(), by_check=SlidingWindow(per_minute, 60.0)))
    app.dependency_overrides[get_runtime] = lambda: runtime
    return TestClient(app), runtime


def test_a_good_token_gets_a_ticket_for_the_lower_cased_address() -> None:
    service = FakeService()
    c, _ = client(service)
    r = c.post("/v1/public/signup-ticket", json={"token": "pass", "email": " Asha@Example.COM ", "ip": "1.2.3.4"})
    assert r.status_code == 200 and r.json() == {"ticket": "t" * 64, "expires_at": "2026-12-15T18:00:00Z"} and service.asked == ["asha@example.com"]
    assert r.headers["cache-control"] == "no-store"


def test_a_bad_or_replayed_token_is_a_calm_no_and_asks_the_database_nothing() -> None:
    service = FakeService()
    c, _ = client(service)
    r = c.post("/v1/public/signup-ticket", json={"token": "nope", "email": "asha@example.com"})
    assert r.status_code == 200 and r.json() == {"ok": False} and service.asked == []


def test_cloudflare_down_is_told_apart() -> None:
    c, _ = client(FakeService())
    assert c.post("/v1/public/signup-ticket", json={"token": "down", "email": "asha@example.com"}).json() == {"ok": False, "unreachable": True}


def test_a_database_refusal_is_a_calm_no_and_leaks_nothing() -> None:
    c, _ = client(FakeService(fail=True))
    r = c.post("/v1/public/signup-ticket", json={"token": "pass", "email": "asha@example.com"})
    assert r.status_code == 200 and r.json() == {"ok": False} and "database" not in r.text


def test_the_route_is_unavailable_without_the_servers_own_sign_in_and_is_rate_limited() -> None:
    c, _ = client(None)
    assert c.post("/v1/public/signup-ticket", json={"token": "pass", "email": "asha@example.com"}).status_code == 503
    c2, _ = client(FakeService(), per_minute=2)
    codes = [c2.post("/v1/public/signup-ticket", json={"token": "pass", "email": "asha@example.com", "ip": "9.9.9.9"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_the_body_is_strict() -> None:
    c, _ = client(FakeService())
    assert c.post("/v1/public/signup-ticket", json={"token": "pass", "email": "a@b.co", "extra": 1}).status_code == 422
    assert c.post("/v1/public/signup-ticket", json={"token": "pass"}).status_code == 422
