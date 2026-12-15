# ruff: noqa: E501
"""Turnstile: the hostname check, a replayed or wrong token is ok:false (not an error), and an unreachable Cloudflare is told apart (15 Dec 2026)."""

from __future__ import annotations

import httpx

from app.dpdp.captcha import TurnstileCaptcha, build_captcha

HOSTS = frozenset({"app.stack19.com", "ops.stack19.com", "stack19.com"})


def verifier(answer: dict[str, object] | None = None, status: int = 200, hosts: frozenset[str] = HOSTS, boom: bool = False) -> TurnstileCaptcha:
    def handler(request: httpx.Request) -> httpx.Response:
        if boom:
            raise httpx.ConnectError("down")
        return httpx.Response(status, json=answer if answer is not None else {})

    return TurnstileCaptcha("secret", client=httpx.Client(transport=httpx.MockTransport(handler)), allowed_hosts=hosts)


def test_a_good_token_from_our_site_is_ok() -> None:
    assert verifier({"success": True, "hostname": "app.stack19.com"}).check("t", None) == "ok"
    assert verifier({"success": True, "hostname": "OPS.stack19.com"}).ok("t", "1.2.3.4") is True


def test_a_token_from_another_site_is_refused_as_bad() -> None:
    assert verifier({"success": True, "hostname": "evil.example"}).check("t", None) == "bad"
    assert verifier({"success": True}).check("t", None) == "bad"   # no hostname given: refused when a list is set


def test_no_list_means_no_hostname_check() -> None:
    assert verifier({"success": True, "hostname": "anything.test"}, hosts=frozenset()).check("t", None) == "ok"


def test_a_replayed_or_bad_token_is_bad_not_an_error() -> None:
    assert verifier({"success": False, "error-codes": ["timeout-or-duplicate"]}).check("t", None) == "bad"
    assert verifier({"success": False}, status=200).ok("t", None) is False
    assert verifier({"success": True, "hostname": "app.stack19.com"}).check("", None) == "bad"
    assert verifier({"success": True, "hostname": "app.stack19.com"}).check(None, None) == "bad"


def test_an_unreachable_cloudflare_is_told_apart() -> None:
    assert verifier(boom=True).check("t", None) == "unreachable"
    assert verifier({}, status=503).check("t", None) == "unreachable"
    assert verifier({}, status=503).ok("t", None) is False   # the old yes/no is still closed


def test_the_builder_reads_the_comma_list() -> None:
    built = build_captcha("turnstile", "secret", " app.stack19.com , Stack19.com ,")
    assert isinstance(built, TurnstileCaptcha) and built._hosts == frozenset({"app.stack19.com", "stack19.com"})  # noqa: SLF001
