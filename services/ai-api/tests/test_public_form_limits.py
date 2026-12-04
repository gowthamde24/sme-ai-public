"""The public forms behind a proxy (1 Dec 2026). Before: a form's hourly limit was keyed on the socket's own peer, which behind Cloud Run is the proxy, so ALL visitors together had five forms an hour; and with
Turnstile on, the form routes checked nothing, so a post straight to the API skipped the check box. Now the caller is read as the middleware reads it, the form's own route checks the token, and only a post that passed
counts against an hour's allowance."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

import pytest

from app.dpdp.captcha import FakeCaptcha, TurnstileCaptcha
from app.dpdp.runtime import CHECKED_PER_ADDRESS_PER_HOUR, DpdpRuntime
from app.hardening.clientip import request_address
from app.integrations.policy import PolicyVersions
from tests.dq_fakes import FakeDpdpRepository
from tests.fakes import auth, make_client

VERSIONS = PolicyVersions("2026-10-25", "2026-10-25")
GRIEVANCE = {"name": "Made-up Person", "contact": "someone@example.test", "kind": "erasure", "details": "Please delete my data"}
WEB_SERVER = "203.0.113.50"   # one address for every visitor's form, as our web server posts them


def world(captcha: Any = None, hops: int = 1) -> tuple[Any, FakeDpdpRepository, DpdpRuntime]:
    repo = FakeDpdpRepository()
    runtime = DpdpRuntime(repo, **({"captcha": captcha} if captcha is not None else {}))
    client, _ = make_client(dpdp=runtime, policies=VERSIONS)
    client.app.state.trusted_proxy_hops = hops  # type: ignore[attr-defined]
    object.__setattr__(client.app.state.runtime, "contact_form", True)  # type: ignore[attr-defined]
    return client, repo, runtime


def entry(n: int, token: str | None = None) -> dict[str, Any]:
    return {"name": "Made-up Visitor", "business_type": "textiles", "city": "Guntur", "email": f"visitor{n}@example.test", "language": "en", "notice_version": "2026-10-25", **({"captcha_token": token} if token else {})}


def post(client: Any, body: dict[str, Any], forwarded: str, path: str = "/v1/public/waitlist", headers: dict[str, str] | None = None) -> Any:
    return client.post(path, json=body, headers={"x-forwarded-for": forwarded, **(headers or {})})


def test_each_caller_behind_the_proxy_has_an_allowance_of_its_own() -> None:
    client, _, _ = world()
    assert [post(client, entry(n), f"198.51.100.{n}").status_code for n in range(1, 13)] == [201] * 12


def test_what_a_caller_writes_left_of_the_proxys_own_entry_buys_no_new_allowance() -> None:
    client, _, _ = world()
    codes = [post(client, entry(n), f"192.0.2.{n}, 198.51.100.7").status_code for n in range(1, 8)]
    assert codes == [201] * 5 + [429] * 2


def test_with_the_check_on_the_forms_from_the_web_server_are_not_five_an_hour_for_everybody() -> None:
    client, _, _ = world(captcha=FakeCaptcha())
    assert [post(client, entry(n, "pass"), WEB_SERVER).status_code for n in range(20)] == [201] * 20


def test_the_web_servers_shared_allowance_still_has_a_ceiling() -> None:
    client, _, runtime = world(captcha=FakeCaptcha())
    for _ in range(CHECKED_PER_ADDRESS_PER_HOUR):
        assert runtime.by_checked_address.allow("addr:" + WEB_SERVER)
    over = post(client, entry(1, "pass"), WEB_SERVER)
    assert over.status_code == 429 and int(over.headers["retry-after"]) > 0


def test_a_post_with_no_token_or_a_bad_one_spends_nobodys_allowance() -> None:
    client, repo, runtime = world(captcha=FakeCaptcha())
    for n in range(10):
        assert post(client, entry(1, "wrong" if n % 2 else None), WEB_SERVER).json()["error"]["code"] == "captcha_failed"
    assert runtime.by_checked_address.count("addr:" + WEB_SERVER) == 0 and runtime.by_contact.count("contact:visitor1@example.test") == 0 and repo.calls == []
    assert post(client, entry(1, "pass"), WEB_SERVER).status_code == 201, "the person whose address was named in the junk is not locked out"


@pytest.mark.parametrize("path", ["/v1/public/waitlist", "/v1/public/contact"])
def test_with_turnstile_a_post_straight_to_the_api_is_checked_on_every_form(path: str) -> None:
    from app.config import Settings
    from app.dpdp.wiring import build_dpdp

    built = build_dpdp(Settings(captcha_provider="turnstile", captcha_secret="made-up"), "http://rest.invalid", "anon")  # type: ignore[arg-type]
    assert isinstance(built.captcha, TurnstileCaptcha)
    seen: list[tuple[str | None, str | None]] = []

    class Siteverify:
        name = "turnstile"

        def ok(self, token: str | None, remote_ip: str | None) -> bool:
            seen.append((token, remote_ip))
            return token == "good-token-1234"

    client, repo, _ = world(captcha=Siteverify())
    body = {"/v1/public/waitlist": entry(1),
            "/v1/public/contact": {"name": "Made-up Visitor", "email": "visitor@example.test", "consent": True, "terms_version": "2026-10-25", "notice_version": "2026-10-25"}}[path]
    refused = post(client, body, "198.51.100.9", path)
    assert refused.status_code == 400 and refused.json()["error"]["code"] == "captcha_failed" and repo.calls == [] and repo.contacts == {}
    assert post(client, {**body, "captcha_token": "good-token-1234"}, "198.51.100.9", path).status_code == 201
    assert seen == [(None, None), ("good-token-1234", None)], "no address goes along: ours is not the visitor's when the web posts the form"


def test_a_grievance_with_no_proof_stays_open_from_one_small_allowance_for_everybody_that_costs_nobody_else() -> None:
    client, _, _ = world(captcha=FakeCaptcha())
    unproven = [post(client, {**GRIEVANCE, "contact": f"u{n}@example.test"}, f"198.51.100.{n}", "/v1/privacy/grievance").status_code for n in range(1, 8)]
    assert unproven == [201] * 5 + [429] * 2, "five an hour for all of them together, however many addresses"
    assert post(client, {**GRIEVANCE, "contact": "me@example.test"}, WEB_SERVER, "/v1/privacy/grievance", auth("a_owner")).status_code == 201
    assert post(client, {**GRIEVANCE, "contact": "seen@example.test", "captcha_token": "pass"}, WEB_SERVER, "/v1/privacy/grievance").status_code == 201
    assert post(client, {**GRIEVANCE, "captcha_token": "wrong"}, WEB_SERVER, "/v1/privacy/grievance").json()["error"]["code"] == "captcha_failed", "a bad token is not 'no token'"


def test_a_signed_in_persons_grievance_needs_no_check_box_and_has_their_own_five_an_hour() -> None:
    client, _, runtime = world(captcha=FakeCaptcha())
    mine = [post(client, {**GRIEVANCE, "contact": f"c{n}@example.test"}, WEB_SERVER, "/v1/privacy/grievance", auth("a_owner")).status_code for n in range(7)]
    assert mine == [201] * 5 + [429] * 2
    theirs = post(client, {**GRIEVANCE, "contact": "other@example.test"}, WEB_SERVER, "/v1/privacy/grievance", auth("a_sales"))
    assert theirs.status_code == 201, "another person, the same web server"
    assert runtime.by_checked_address.count("addr:" + WEB_SERVER) == 0


def test_a_grievance_with_a_token_that_does_not_verify_is_a_401_and_nothing_is_stored() -> None:
    client, repo, _ = world(captcha=FakeCaptcha())
    r = post(client, {**GRIEVANCE, "captcha_token": "pass"}, WEB_SERVER, "/v1/privacy/grievance", {"Authorization": "Bearer made-up"})
    assert r.status_code == 401 and repo.calls == []


def test_a_sign_in_does_not_open_the_other_forms_without_the_check() -> None:
    client, repo, _ = world(captcha=FakeCaptcha())
    assert post(client, entry(1), WEB_SERVER, headers=auth("a_owner")).status_code == 400 and repo.calls == []


def test_the_notice_says_where_the_check_box_token_goes() -> None:
    assert world(captcha=FakeCaptcha())[0].get("/v1/privacy/notice").json()["form_check"] == "in_form"
    assert world()[0].get("/v1/privacy/notice").json()["form_check"] == "none"


def test_a_route_reads_the_caller_as_far_as_the_trusted_hops_go() -> None:
    from types import SimpleNamespace

    def request(hops: int) -> Any:
        scope = {"client": ("10.0.0.1", 1), "headers": [(b"x-forwarded-for", b"192.0.2.1, 198.51.100.7")]}
        return SimpleNamespace(scope=scope, app=SimpleNamespace(state=SimpleNamespace(trusted_proxy_hops=hops)))

    assert request_address(request(0)) == "10.0.0.1" and request_address(request(1)) == "198.51.100.7"
