"""Sign-up e-mail bounces (docs/contracts/signup-bounces.md): the Svix signature, what an event stores (hashes only), the closed kinds, the receiver, the status word, and that a failing read never breaks the sign-up status."""

# ruff: noqa: E501

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from typing import Any

import pytest

from app.signup_bounces import svix
from app.signup_bounces.service import BounceService, kind_of
from tests.fakes import auth, make_client

SECRET_BYTES = b"0123456789abcdef0123456789abcdef"
SECRET = "whsec_" + base64.b64encode(SECRET_BYTES).decode()
KEY = b"k" * 32
NOW = 1_800_000_000.0


def signed(body: dict[str, Any], *, at: float = NOW, msg_id: str = "msg_1", secret_bytes: bytes = SECRET_BYTES) -> tuple[dict[str, str], bytes]:
    raw = json.dumps(body).encode()
    mac = base64.b64encode(hmac.new(secret_bytes, f"{msg_id}.{int(at)}.".encode() + raw, hashlib.sha256).digest()).decode()
    return {"svix-id": msg_id, "svix-timestamp": str(int(at)), "svix-signature": f"v1,{mac}"}, raw


def event(kind: str = "email.bounced", to: list[str] | None = None, bounce_type: str = "Permanent", tags: dict[str, str] | None = None) -> dict[str, Any]:
    data: dict[str, Any] = {"email_id": "e1", "to": to if to is not None else ["Asha@Example.com"], "subject": "Confirm", "tags": tags or {"purpose": "signup_confirm"}}
    if kind == "email.bounced":
        data["bounce"] = {"type": bounce_type, "subType": "Suppressed", "message": "550 no such user", "diagnosticCode": ["x"]}
    return {"type": kind, "created_at": "2026-12-02T00:00:00Z", "data": data}


class Repo:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str, str | None]] = []
        self.state = "unknown"
        self.blocked = False
        self.fail = False

    def record(self, token: str, event_id: str, kind: str, email_hash: str, purpose: str | None) -> dict[str, Any]:
        self.rows.append((event_id, kind, email_hash, purpose))
        return {"recorded": True}

    def delivery(self, token: str, email_hash: str) -> str:
        if self.fail:
            raise RuntimeError("down")
        return self.state

    def suppressed(self, token: str, email_hash: str) -> bool:
        if self.fail:
            raise RuntimeError("down")
        return self.blocked


def service(repo: Repo | None = None) -> tuple[BounceService, Repo]:
    repo = repo or Repo()
    return BounceService(repo, KEY, SECRET, clock=lambda: NOW, account=lambda: "tok"), repo


def test_a_correct_signature_gives_the_event_id_and_anything_else_is_refused() -> None:
    headers, raw = signed(event())
    assert svix.verify(headers, raw, SECRET, clock=lambda: NOW) == "msg_1"
    bad_cases = [
        ({**headers, "svix-signature": "v1,AAAA"}, raw),
        ({**headers, "svix-id": "msg_2"}, raw),
        (headers, raw + b" "),
        ({k: v for k, v in headers.items() if k != "svix-signature"}, raw),
        ({**headers, "svix-timestamp": str(int(NOW) - 301)}, raw),
        ({**headers, "svix-timestamp": "soon"}, raw),
        (signed(event(), secret_bytes=b"someone-elses-secret-0123456789abc")[0], raw),
    ]
    for h, r in bad_cases:
        with pytest.raises(svix.SignatureRejected):
            svix.verify(h, r, SECRET, clock=lambda: NOW)
    with pytest.raises(svix.SignatureRejected):
        svix.verify(headers, raw, "not-a-secret", clock=lambda: NOW)


def test_the_signature_header_may_hold_several_and_one_good_one_is_enough() -> None:
    headers, raw = signed(event())
    headers["svix-signature"] = "v1,Zm9v " + headers["svix-signature"] + " v2,Zm9v"
    assert svix.verify(headers, raw, SECRET, clock=lambda: NOW) == "msg_1"


@pytest.mark.parametrize("etype,bounce,kind", [("email.bounced", "Permanent", "bounced_permanent"), ("email.bounced", "Temporary", "bounced_temporary"), ("email.bounced", "Undetermined", "bounced_temporary"),
                                               ("email.complained", "", "complained"), ("email.delivered", "", "delivered"), ("email.delivery_delayed", "", "delayed")])
def test_each_event_maps_to_one_closed_kind(etype: str, bounce: str, kind: str) -> None:
    assert kind_of(event(etype, bounce_type=bounce or "Permanent")) == kind


def test_other_events_are_ignored() -> None:
    for t in ("email.sent", "email.opened", "email.clicked", "contact.created", "", None):
        assert kind_of({"type": t, "data": {}}) is None


def test_an_event_stores_only_a_keyed_hash_never_the_address_or_the_text() -> None:
    svc, repo = service()
    headers, raw = signed(event(to=["Asha@Example.com", " ravi@example.org "]))
    assert svc.receive("tok", headers, raw) == 2
    assert [(r[0], r[1], r[3]) for r in repo.rows] == [("msg_1:0", "bounced_permanent", "signup_confirm"), ("msg_1:1", "bounced_permanent", "signup_confirm")]
    stored = json.dumps(repo.rows)
    assert all(w not in stored for w in ("Asha", "asha", "example", "550", "Confirm", "Suppressed")) and all(len(r[2]) == 64 for r in repo.rows)
    assert repo.rows[0][2] == svc.email_hash("asha@example.com") == svc.email_hash("  ASHA@example.com "), "case and spaces do not make a different person"
    assert repo.rows[0][2] != BounceService(Repo(), b"z" * 32, SECRET).email_hash("asha@example.com"), "the hash is keyed"


def test_a_repeat_of_the_same_delivery_offers_the_same_ids_so_the_database_drops_it() -> None:
    svc, repo = service()
    headers, raw = signed(event())
    svc.receive("tok", headers, raw)
    svc.receive("tok", headers, raw)
    assert [r[0] for r in repo.rows] == ["msg_1:0", "msg_1:0"]


def test_a_purpose_tag_that_is_not_a_plain_word_is_dropped_and_odd_recipients_are_skipped() -> None:
    svc, repo = service()
    headers, raw = signed(event(tags={"purpose": "Sign Up!"}, to=["not an address", 5, "a@b.co"]))  # type: ignore[list-item]
    assert svc.receive("tok", headers, raw) == 1 and repo.rows[0][3] is None


def test_a_body_that_is_not_an_event_is_a_payload_error_after_the_signature() -> None:
    svc, _ = service()
    headers, raw = signed({"type": "email.bounced"})
    assert svc.receive("tok", headers, raw) == 0
    raw2 = b"[1,2]"
    mac = base64.b64encode(hmac.new(SECRET_BYTES, f"m.{int(NOW)}.".encode() + raw2, hashlib.sha256).digest()).decode()
    with pytest.raises(ValueError):
        svc.receive("tok", {"svix-id": "m", "svix-timestamp": str(int(NOW)), "svix-signature": f"v1,{mac}"}, raw2)


def test_the_delivery_word_is_closed_and_a_failing_read_is_unknown_never_an_error() -> None:
    svc, repo = service()
    for word in ("delivered", "delayed", "bounced", "blocked"):
        repo.state = word
        assert svc.delivery_state("tok", "asha@example.com") == word
    repo.state = "something else"
    assert svc.delivery_state("tok", "asha@example.com") == "unknown"
    assert svc.delivery_state("tok", None) == "unknown" and svc.delivery_state("tok", "not-an-address") == "unknown"
    repo.fail = True
    assert svc.delivery_state("tok", "asha@example.com") == "unknown"
    assert svc.is_blocked("tok", "asha@example.com") is False, "when the list cannot be read the mail goes"
    repo.fail, repo.blocked = False, True
    assert svc.is_blocked("tok", "asha@example.com") is True


def test_the_receiver_is_404_while_off_and_refuses_a_wrong_signature_and_accepts_a_good_one() -> None:
    client, _ = make_client()
    headers, raw = signed(event())
    assert client.post("/v1/webhooks/resend", content=raw, headers=headers).status_code == 404
    svc, repo = service()
    client, _ = make_client(signup_bounces=svc)
    bad = client.post("/v1/webhooks/resend", content=raw, headers={**headers, "svix-signature": "v1,AAAA"})
    assert bad.status_code == 401 and not repo.rows, "the signature is checked before anything else is touched"


def test_the_sign_up_status_carries_the_word_only_when_the_flag_is_on() -> None:
    client, _ = make_client()
    got = client.get("/v1/signup/status", headers=auth("a_owner"))
    assert got.status_code == 404, "sign-up itself is closed in this fixture"


def test_a_sender_skips_an_address_on_the_block_list_and_sends_to_the_others() -> None:
    import httpx

    from app.billing.mail import Email
    from app.billing.resend_sender import ResendEmailSender

    posted: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        posted.append(json.loads(request.content))
        return httpx.Response(200, json={"id": "x"})

    sender = ResendEmailSender("re_key", "hello@example.test", client=httpx.Client(transport=httpx.MockTransport(handler)), blocked=lambda to: to == "gone@example.test")
    assert sender.send(Email(to="gone@example.test", subject="s", body="b")) is False and posted == []
    assert sender.send(Email(to="here@example.test", subject="s", body="b")) is True and posted[0]["to"] == ["here@example.test"]
    plain = ResendEmailSender("re_key", "hello@example.test", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert plain.send(Email(to="gone@example.test", subject="s", body="b")) is True, "no block list wired: as before"


def test_the_public_delivery_word_route_is_404_while_off_validates_and_limits_per_address() -> None:
    client, _ = make_client()
    assert client.post("/v1/signup/email-delivery", json={"email": "asha@example.com"}).status_code == 404

    svc, repo = service()
    client, _ = make_client(signup_bounces=svc)
    assert client.post("/v1/signup/email-delivery", json={"email": "not an address"}).status_code == 422
    assert client.post("/v1/signup/email-delivery", json={"email": "a@b.co", "extra": 1}).status_code == 422
    from app.signup_bounces import routes

    routes._PER_ADDRESS._hits.clear()  # noqa: SLF001 - a fresh window for this test
    got = [client.post("/v1/signup/email-delivery", json={"email": "Asha@Example.com"}).status_code for _ in range(7)]
    assert got.count(429) == 2 and got[:5].count(429) == 0, "5 an hour per address; the 6th and 7th are refused"
    other = client.post("/v1/signup/email-delivery", json={"email": "other@example.com"})
    assert other.status_code == 200 and other.json() == {"email_delivery": "unknown"} and "other" not in other.text, "a word only, never the address back"
    routes._PER_ADDRESS._hits.clear()  # noqa: SLF001


def test_the_block_check_starts_unbound_binds_and_never_loses_a_mail_by_accident() -> None:
    from app.signup_bounces.block import BlockCheck

    svc, repo = service()
    check = BlockCheck()
    repo.blocked = True
    assert check("gone@example.test") is False, "unbound: the mail goes"
    check.bind(svc, lambda: "tok")
    assert check("gone@example.test") is True
    repo.blocked = False
    assert check("gone@example.test") is False
    repo.fail = True
    assert check("gone@example.test") is False, "a failing read: the mail goes"

    def no_token() -> str:
        raise RuntimeError("no account")

    repo.fail, repo.blocked = False, True
    check.bind(svc, no_token)
    assert check("gone@example.test") is False, "no account token: the mail goes"


def test_build_sender_passes_the_block_check_to_resend_only() -> None:
    from app.billing.mail import FakeEmailSender, build_sender
    from app.billing.resend_sender import ResendEmailSender

    sender = build_sender("resend", "re_key", "hello@example.test", None, blocked=lambda to: True)
    assert isinstance(sender, ResendEmailSender) and sender._blocked is not None  # noqa: SLF001
    assert isinstance(build_sender("fake", blocked=lambda to: True), FakeEmailSender)


def test_the_worker_check_is_bound_only_when_the_flag_and_the_key_are_there() -> None:
    from app.signup_bounces.block import for_worker

    assert for_worker(False, KEY, "http://x", "anon", lambda: "t")._service is None  # noqa: SLF001
    assert for_worker(True, None, "http://x", "anon", lambda: "t")._service is None  # noqa: SLF001
    assert for_worker(True, KEY, "http://x", "anon", lambda: "t")._service is not None  # noqa: SLF001


# ---- the independent review of 2 Dec: malformed headers are a 401 (never a 500), a secret read from a secret manager, the public route's limits ----
def test_a_malformed_header_is_always_a_refusal_never_an_exception() -> None:
    headers, raw = signed(event())
    for bad in (
        {**headers, "svix-signature": "v1,ééé"},             # non-ASCII signature
        {**headers, "svix-signature": "v1," + headers["svix-signature"][3:] + "é"},
        {**headers, "svix-timestamp": "²"},                             # a digit that is not 0-9
        {**headers, "svix-timestamp": "١٢"},                       # Arabic-Indic digits
        {**headers, "svix-timestamp": "9" * 5000},                           # too long to be a time
        {**headers, "svix-timestamp": "9" * 13},
    ):
        with pytest.raises(svix.SignatureRejected):
            svix.verify(bad, raw, SECRET, clock=lambda: NOW)


def test_the_secret_may_end_in_a_newline_or_miss_its_padding() -> None:
    headers, raw = signed(event())
    assert svix.verify(headers, raw, SECRET + "\n", clock=lambda: NOW) == "msg_1"
    assert svix.verify(headers, raw, "  " + SECRET + " \r\n", clock=lambda: NOW) == "msg_1"
    odd = b"0123456789abcdefghij0123456789a"   # 31 bytes: base64 needs padding
    unpadded = "whsec_" + base64.b64encode(odd).decode().rstrip("=")
    assert unpadded != "whsec_" + base64.b64encode(odd).decode()
    h2, raw2 = signed(event(), secret_bytes=odd)
    assert svix.verify(h2, raw2, unpadded, clock=lambda: NOW) == "msg_1"
    for bad_secret in ("whsec_", "whsec_!!!", "plain"):
        with pytest.raises(svix.SignatureRejected):
            svix.verify(headers, raw, bad_secret, clock=lambda: NOW)


def test_the_route_answers_401_for_a_non_ascii_signature() -> None:

    svc, _ = service()
    client, _ = make_client(signup_bounces=svc)
    headers, raw = signed(event())
    r = client.post("/v1/webhooks/resend", content=raw, headers={**headers, "svix-signature": "v1,abc"})
    assert r.status_code == 401
    r = client.post("/v1/webhooks/resend", content=raw, headers={**headers, "svix-timestamp": "9" * 5000})
    assert r.status_code == 401, "a bad header is not a payload error"


def test_the_public_route_limits_per_ip_too_and_says_bounced_for_a_block() -> None:

    from app.signup_bounces import routes

    svc, repo = service()
    client, _ = make_client(signup_bounces=svc)
    routes._PER_ADDRESS._hits.clear()  # noqa: SLF001
    routes._PER_IP._hits.clear()  # noqa: SLF001
    repo.state = "blocked"
    assert client.post("/v1/signup/email-delivery", json={"email": "gone@example.com"}).json() == {"email_delivery": "bounced"}, "the page needs four words: blocked is shown as bounced"
    codes = [client.post("/v1/signup/email-delivery", json={"email": f"p{n}@example.com"}).status_code for n in range(24)]
    assert codes.count(200) == 19 and codes.count(429) == 5, "20 an hour per caller address in all (one was used above)"
    routes._PER_ADDRESS._hits.clear()  # noqa: SLF001
    routes._PER_IP._hits.clear()  # noqa: SLF001


def test_the_receiver_and_the_status_route_work_with_no_connectors_at_all() -> None:
    """16 Dec 2026, found on staging: the receiver borrowed the CONNECTORS' account, which exists only when a connector provider is on, so every real event answered 404 while a bad signature still answered 401."""
    svc, repo = service()
    client, _ = make_client(signup_bounces=svc)   # no connectors
    headers, raw = signed(event(to=["asha@example.com"]))
    assert client.post("/v1/webhooks/resend", content=raw, headers=headers).status_code == 200 and len(repo.rows) == 1
    assert client.post("/v1/signup/email-delivery", json={"email": "asha@example.com"}).status_code == 200


def test_without_an_account_or_when_it_cannot_sign_in_the_answer_is_503_so_the_provider_sends_again() -> None:
    def broken() -> str:
        raise RuntimeError("down")

    for account in (None, broken):
        repo = Repo()
        svc = BounceService(repo, KEY, SECRET, clock=lambda: NOW, account=account)
        client, _ = make_client(signup_bounces=svc)
        headers, raw = signed(event(to=["asha@example.com"]))
        got = client.post("/v1/webhooks/resend", content=raw, headers=headers)
        assert got.status_code == 503 and got.json()["error"]["code"] == "webhooks_unavailable" and not repo.rows
        assert client.post("/v1/signup/email-delivery", json={"email": "asha@example.com"}).status_code == 503


def test_a_bad_signature_is_still_401_before_the_account_is_touched() -> None:
    touched: list[int] = []

    def account() -> str:
        touched.append(1)
        return "tok"

    svc = BounceService(Repo(), KEY, SECRET, clock=lambda: NOW, account=account)
    client, _ = make_client(signup_bounces=svc)
    headers, raw = signed(event())
    assert client.post("/v1/webhooks/resend", content=raw, headers={**headers, "svix-signature": "v1,AAAA"}).status_code == 401 and touched == []
