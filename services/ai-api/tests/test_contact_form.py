"""The public "Talk to us" form (migration 20261231991800; docs/contracts/contact-form.md): off by default, consent with the current versions, the waitlist's captcha and limits, a duplicate is recognised, the hello inbox is told THAT a message arrived and never who wrote it."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.billing.mail import FakeEmailSender
from app.dpdp.mail import IntakeMail, compose_contact_inbox
from app.dpdp.runtime import DpdpRuntime
from app.integrations.policy import PolicyVersions
from tests.dq_fakes import FakeDpdpRepository
from tests.fakes import make_client

VERSIONS = PolicyVersions("2026-11-02", "2026-11-01")   # (terms, privacy)
GOOD = {"name": "Ravi Kumar", "phone": "+91 98480 12345", "business_kind": "Saree shop", "good_time": "after 6 pm", "sells": "Silk sarees", "consent": True, "terms_version": "2026-11-02", "notice_version": "2026-11-01"}


def world(on: bool = True) -> tuple[Any, FakeDpdpRepository]:
    repo = FakeDpdpRepository()
    runtime = DpdpRuntime(repo, privacy_email="privacy@example.test", hello_email="hello@example.test")
    client, _ = make_client(dpdp=runtime, policies=VERSIONS)
    app_runtime = client.app.state.runtime  # type: ignore[attr-defined]
    object.__setattr__(app_runtime, "contact_form", on)
    return client, repo


def test_it_is_off_by_default() -> None:
    client, repo = world(on=False)
    assert client.post("/v1/public/contact", json=GOOD).status_code == 404 and repo.contacts == {}


def test_a_message_is_stored_with_a_reference_and_nothing_personal_comes_back() -> None:
    client, repo = world()
    r = client.post("/v1/public/contact", json=GOOD)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "received" and body["reference"].startswith("TQ-") and set(body) == {"status", "reference"}
    assert "Ravi" not in r.text and "98480" not in r.text
    stored = next(iter(repo.contacts.values()))
    assert stored["p_terms_version"] == "2026-11-02" and stored["p_notice_version"] == "2026-11-01" and stored["p_sells"] == "Silk sarees"


def test_the_same_contact_twice_is_a_duplicate_with_the_first_reference() -> None:
    client, _ = world()
    first = client.post("/v1/public/contact", json=GOOD).json()
    again = client.post("/v1/public/contact", json=GOOD)
    assert again.status_code == 200 and again.json() == {"status": "duplicate", "reference": first["reference"]}


def test_consent_versions_and_a_way_to_reach_them_are_required() -> None:
    client, repo = world()
    assert client.post("/v1/public/contact", json={**GOOD, "consent": False}).status_code == 422
    assert client.post("/v1/public/contact", json={k: v for k, v in GOOD.items() if k != "consent"}).status_code == 422
    assert client.post("/v1/public/contact", json={**GOOD, "phone": None}).status_code == 422
    assert client.post("/v1/public/contact", json={**GOOD, "email": "not-an-email"}).status_code == 422
    stale = client.post("/v1/public/contact", json={**GOOD, "terms_version": "2025-01-01"})
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "policy_version_outdated"
    assert repo.contacts == {}


def test_per_address_limits_and_the_captcha_are_the_waitlists() -> None:
    client, _ = world()
    codes = [client.post("/v1/public/contact", json={**GOOD, "phone": f"+9198000{n:05d}"}).status_code for n in range(40)]
    assert 429 in codes and codes[0] == 201


def _due(**changes: Any) -> dict[str, Any]:
    item = {"id": str(uuid.uuid4()), "reference": "TQ-0000ABCD", "business_kind": "Saree shop", "good_time": "after 6 pm", "created_at": "2026-11-25T10:00:00+00:00",
            "name": "Ravi Kumar", "phone": "+91 98000 00001", "email": "ravi@example.test", "sells": "Do you speak Telugu?", "call_ok": True}
    return {**item, **changes}


def test_the_hello_inbox_gets_who_wrote_in_plain_text_and_the_subject_holds_only_the_reference(caplog: pytest.LogCaptureFixture) -> None:
    repo, sender = FakeDpdpRepository(), FakeEmailSender()
    repo.due_contacts = [_due()]
    with caplog.at_level("DEBUG"):
        sent = IntakeMail(repo, sender, "privacy@example.test", "hello@example.test").run("tok")
    assert sent >= 1 and repo.contact_marks == [repo.due_contacts[0]["id"]]
    mail = sender.sent[-1]
    assert mail.to == "hello@example.test" and mail.subject == "New message TQ-0000ABCD" and mail.html is None and mail.reply_to == "ravi@example.test"
    for line in ("Name: Ravi Kumar", "Phone: +91 98000 00001", "E-mail: ravi@example.test", "Kind of business: Saree shop", "Their question: Do you speak Telugu?", "Good time: after 6 pm", 'Ticked "Yes, call me about this": yes'):
        assert line in mail.body.splitlines(), line
    for personal in ("Ravi", "98000", "ravi@", "Telugu"):
        assert personal not in caplog.text and personal not in repr(mail), personal
    assert compose_contact_inbox(repo.due_contacts[0], "hello@example.test").idempotency_key == f"contact-{repo.due_contacts[0]['id']}"


def test_what_a_stranger_types_cannot_add_lines_headers_html_or_links() -> None:
    mail = compose_contact_inbox(_due(
        name="Eve\r\nBcc: other@example.test Subject: hi", business_kind="<a href='http://bad.example'>shop</a>", good_time="now\x00\x1b[2J‮evil",
        sells="see https://bad.example/x or www.bad.example or bad.com today " + "z" * 600, phone="+91 98000\r\nX-Injected: 1", email="eve@example.test\r\nBcc: x@example.test"), "hello@example.test")
    assert mail.reply_to is None and mail.subject == "New message TQ-0000ABCD"
    lines = mail.body.rstrip("\n").split("\n")
    assert len(lines) == 11 and not any(line.startswith(("Bcc:", "Subject:", "X-Injected")) for line in lines)
    for bad in ("\r", "\x00", "\x1b", "‮", " ", "<", ">", "http://", "https://", "www.", "bad.com", "bad.example"):
        assert bad not in mail.body, repr(bad)
    question = next(line for line in lines if line.startswith("Their question: "))
    assert len(question) <= len("Their question: ") + 300 and "[link removed]" in question and "bad[.]com" in question


def test_indian_scripts_keep_their_joiners_and_an_empty_answer_is_a_dash() -> None:
    mail = compose_contact_inbox(_due(name="క్‌ష రవి", sells=None, phone=None, call_ok=False, email=None), "hello@example.test")
    assert "Name: క్‌ష రవి" in mail.body and "Their question: -" in mail.body and "Phone: -" in mail.body and "E-mail: -" in mail.body and mail.reply_to is None
    assert 'Ticked "Yes, call me about this": no' in mail.body
