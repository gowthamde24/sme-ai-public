"""The "assistant is away" reply (docs/contracts/away-reply.md; migration 20261231997901, pgTAP 359): the choice of the text, the Owner's switch over HTTP (roles, validation, defaults), and the worker's step.
The database rules (what waits, once per customer in 12 hours, the outbox rules) are pgTAP 359."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.awayreply import texts
from app.awayreply.runner import AwayReplyRunner
from app.tenancy.repository import RepositoryError, TokenRejected
from tests.fakes import TENANT_A, TENANT_B, auth, make_client

URL = f"/v1/tenants/{TENANT_A.id}/ai-assistant/away-reply"


class FakeRepo:
    def __init__(self) -> None:
        self.rows: dict[uuid.UUID, dict[str, Any]] = {}
        self.queue: list[dict[str, Any]] = []
        self.sent: list[tuple[uuid.UUID, str, str]] = []
        self.outcome = "submitted"
        self.fail: Exception | None = None

    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self.rows.get(tenant_id, {"enabled": False, "texts": {}, "changed_at": None, "sent_today": 0, "daily_limit": 200})

    def set(self, token: str, tenant_id: uuid.UUID, enabled: bool, texts: dict[str, str]) -> dict[str, Any]:
        self.rows[tenant_id] = {"enabled": enabled, "texts": texts, "changed_at": "2026-12-09T10:00:00+00:00", "sent_today": 0, "daily_limit": 200}
        return self.rows[tenant_id]

    def pending(self, token: str, limit: int) -> list[dict[str, Any]]:
        return self.queue[:limit]

    def submit(self, token: str, enquiry_id: uuid.UUID, text: str, language: str) -> dict[str, Any]:
        if self.fail is not None:
            raise self.fail
        self.sent.append((enquiry_id, text, language))
        return {"outcome": self.outcome}


# ---- the choice of the text
def test_the_owners_text_in_the_main_language_comes_first_then_his_english_then_the_built_in_sentence() -> None:
    mine = {"te": "  మా టెక్స్ట్  ", "en": "My English"}
    assert texts.choose(mine, "te") == ("మా టెక్స్ట్", "te")
    assert texts.choose(mine, "hi") == ("My English", "en")
    assert texts.choose({}, "te") == (texts.DEFAULTS["te"], "te")
    assert texts.choose(None, "kn") == (texts.DEFAULTS["kn"], "kn")
    assert texts.choose({}, "ta") == (texts.DEFAULTS["en"], "en")   # no built-in sentence for Tamil: English
    assert texts.choose({"te": ""}, "te") == (texts.DEFAULTS["te"], "te")   # an empty saved text counts as none
    assert texts.choose({}, None) == (texts.DEFAULTS["en"], "en") and texts.choose({}, "zz") == (texts.DEFAULTS["en"], "en")
    assert all(len(v) <= texts.MAX_CHARS and v.strip() for v in texts.DEFAULTS.values())
    assert not any(ch.isdigit() for v in texts.DEFAULTS.values() for ch in v), "a built-in sentence carries no number, price or time"


# ---- over HTTP
def world() -> tuple[Any, FakeRepo]:
    repo = FakeRepo()
    client, _ = make_client(away_reply=repo)
    return client, repo


def test_every_member_reads_it_and_it_starts_off_with_the_built_in_sentences_shown() -> None:
    client, _ = world()
    for user in ("a_owner", "a_admin", "a_sales", "a_viewer"):
        r = client.get(URL, headers=auth(user))
        assert r.status_code == 200 and r.json()["enabled"] is False and r.json()["texts"] == {} and set(r.json()["defaults"]) == {"en", "te", "hi", "kn"}, user


def test_only_the_owner_switches_it_and_the_texts_are_checked() -> None:
    client, repo = world()
    body = {"enabled": True, "texts": {"en": "Away.", "te": "ఇప్పుడు లేము."}}
    for user in ("a_admin", "a_sales", "a_viewer"):
        assert client.put(URL, json=body, headers=auth(user)).status_code == 403, user
    assert client.put(URL, json=body, headers=auth("a_owner", aal="aal1")).status_code in (200, 403)   # a person without an authenticator is never asked; one with it is
    ok = client.put(URL, json=body, headers=auth("a_owner"))
    assert ok.status_code == 200 and ok.json()["enabled"] is True and ok.json()["texts"] == body["texts"] and repo.rows[TENANT_A.id]["enabled"] is True
    bad_bodies: list[dict[str, Any]] = [{"enabled": True, "texts": {"xx": "Hi"}}, {"enabled": True, "texts": {"en": ""}}, {"enabled": True, "texts": {"en": "x" * 501}}, {"enabled": True, "texts": {"en": 5}},
                {"enabled": "yes", "texts": {}}, {"texts": {}}, {"enabled": True, "extra": 1}]
    for bad in bad_bodies:
        assert client.put(URL, json=bad, headers=auth("a_owner")).status_code == 422, bad
    assert client.put(URL, json={"enabled": False}, headers=auth("a_owner")).json()["texts"] == {}   # texts may be left out


def test_sign_in_and_the_workspace_are_required_and_a_system_without_it_says_so() -> None:
    client, repo = world()
    assert client.get(URL).status_code == 401
    assert client.get(f"/v1/tenants/{TENANT_B.id}/ai-assistant/away-reply", headers=auth("a_owner")).status_code == 404
    bare, _ = make_client()
    assert bare.get(URL, headers=auth("a_owner")).status_code == 503
    assert repo.rows == {}


# ---- the worker's step
def item(**over: Any) -> dict[str, Any]:
    return {"enquiry_id": str(uuid.uuid4()), "tenant_id": str(TENANT_A.id), "lead_id": str(uuid.uuid4()), "texts": {}, "main_language": "te", **over}


def test_the_runner_sends_one_text_per_waiting_message_in_the_workspaces_language() -> None:
    repo = FakeRepo()
    repo.queue = [item(texts={"te": "మా టెక్స్ట్"}), item(main_language="en"), item(texts={"en": "Away."}, main_language="hi")]
    result = AwayReplyRunner(repo).run("tok")
    assert (result.seen, result.sent, result.skipped) == (3, 3, 0)
    assert [(t, lang) for _, t, lang in repo.sent] == [("మా టెక్స్ట్", "te"), (texts.DEFAULTS["en"], "en"), ("Away.", "en")]


def test_a_refused_message_is_counted_and_never_stops_the_others_and_a_rejected_token_does() -> None:
    repo = FakeRepo()
    repo.queue = [item(), item()]
    repo.outcome = "not_pending"
    assert AwayReplyRunner(repo).run("tok").skipped == 2
    repo.fail = RepositoryError("refused")
    repo.queue = [item(), item()]
    assert AwayReplyRunner(repo).run("tok").skipped == 2
    repo.queue = [{"texts": {}}]   # a malformed row
    repo.fail = None
    assert AwayReplyRunner(repo).run("tok").skipped == 1
    repo.queue = [item()]
    repo.fail = TokenRejected("no")
    with pytest.raises(TokenRejected):
        AwayReplyRunner(repo).run("tok")


def test_a_message_that_fails_is_put_back_with_an_error_line_and_the_next_one_is_sent(caplog: pytest.LogCaptureFixture) -> None:
    class OneFails(FakeRepo):
        def __init__(self) -> None:
            super().__init__()
            self.back: list[tuple[str, uuid.UUID]] = []

        def submit(self, token: str, enquiry_id: uuid.UUID, text: str, language: str) -> dict[str, Any]:
            if str(enquiry_id) == self.queue[0]["enquiry_id"]:
                raise RuntimeError("words of a customer")
            return super().submit(token, enquiry_id, text, language)

        def claim_failed(self, token: str, kind: str, ref: uuid.UUID) -> dict[str, Any]:
            self.back.append((kind, ref))
            raise RepositoryError("down")   # even this never stops the pass

    repo = OneFails()
    repo.queue = [item(), item()]
    result = AwayReplyRunner(repo).run("tok")
    assert (result.sent, result.skipped, result.failed) == (1, 1, 1)
    assert [(k, str(r)) for k, r in repo.back] == [("away_reply", repo.queue[0]["enquiry_id"])]
    assert "words of a customer" not in caplog.text and any(r.levelname == "ERROR" for r in caplog.records)


def test_nothing_waiting_does_nothing() -> None:
    repo = FakeRepo()
    result = AwayReplyRunner(repo).run("tok")
    assert (result.seen, result.sent, result.skipped) == (0, 0, 0) and repo.sent == []
