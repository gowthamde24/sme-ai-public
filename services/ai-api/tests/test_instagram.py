"""Connect Instagram (docs/contracts/instagram-dm.md): the webhook's two envelopes, the sign-in and the account choice, the one Page subscription it shares with "Connect with Facebook", a person's reply
(sent once; "unknown" is never "failed"), messages in, clean-up, and that nothing exists while the flag is off. An in-memory Meta and database; no network. Every value is invented."""

# ruff: noqa: E501
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import uuid
from typing import Any

import pytest

from app.config import ConfigurationError, Settings
from app.connector_vault import ConnectorVault
from app.errors import ApiError
from app.lead_sources.instagram_connect import REPLY_REFUSALS, InstagramService
from app.lead_sources.instagram_events import events_of
from app.lead_sources.instagram_graph import (
    REQUIRED_PERMISSIONS,
    FakeInstagramGraph,
    InstagramGraph,
    account_of,
)
from app.lead_sources.instagram_repository import InstagramStateError, PostgrestInstagramRepository
from app.lead_sources.instagram_secrets import InstagramSecrets
from app.lead_sources.meta import MetaError
from app.lead_sources.meta_connect import MetaLeadsService, user_hash
from app.lead_sources.meta_graph_fake import FAKE_APP_ID, FakeMetaGraph
from app.lead_sources.meta_secrets import MetaLeadsSecrets
from app.lead_sources.meta_wiring import build_meta_leads
from app.workspace_secrets import FakeSecretStore, SecretStoreError

TENANT = uuid.UUID(int=0x1B0E)
MEMBER = uuid.UUID(int=0x3E3)
LEAD = uuid.UUID(int=0x1EAD)
IG = "170000000000001"
PAGE = "100000000000001"
CUSTOMER = "88000000000042"
APP_SECRET = "test-meta-app-secret"
SIGNIN_AT = "2026-12-01T10:00:00+00:00"


class FakeRepo:
    """The database's answers, as the migrations give them. `calls` keeps what was asked, in order."""

    def __init__(self) -> None:
        self.row: dict[str, Any] = {"status": "not_connected", "ig_id": None, "page_id": None, "username": None, "problem": None, "signin": False, "signin_at": None, "last_message_at": None, "conversations_7d": 0}
        self.leads_page: str | None = None
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self.claim_result = "claimed"
        self.page_is_free = True
        self.begin: dict[str, Any] = {"outcome": "ready", "reply_id": str(uuid.UUID(int=7)), "ig_id": IG, "page_id": PAGE, "to": CUSTOMER, "text": "Yes, we have it."}
        self.answers: dict[str, list[dict[str, Any]]] = {}
        self.to_purge: list[dict[str, Any]] = []
        self.due: list[dict[str, Any]] = []
        self.fail: dict[str, Exception] = {}

    def _note(self, name: str, *args: Any) -> None:
        self.calls.append((name, args))
        if name in self.fail:
            raise self.fail[name]

    def named(self, name: str) -> list[tuple[Any, ...]]:
        return [a for n, a in self.calls if n == name]

    def status(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._note("status")
        return dict(self.row)

    def connect_start(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._note("connect_start")
        return {"nonce": str(uuid.UUID(int=99)), "member_id": str(MEMBER)}

    def disconnect(self, token: str, tenant_id: uuid.UUID) -> None:
        self._note("disconnect")
        self.row.update(status="disconnected", ig_id=None, page_id=None, username=None, signin=False)

    def reply_begin(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, text: str, key: uuid.UUID) -> dict[str, Any]:
        self._note("reply_begin", token, lead_id, text, key)
        return dict(self.begin)

    def page_uses(self, worker_token: str, tenant_id: uuid.UUID, page_id: str) -> dict[str, Any]:
        self._note("page_uses", page_id)
        return {"leads": self.leads_page == page_id, "instagram": self.row.get("page_id") == page_id}

    def state_use(self, worker_token: str, nonce: uuid.UUID, tenant_id: uuid.UUID, member_id: uuid.UUID) -> None:
        self._note("state_use", nonce)

    def connection(self, worker_token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._note("connection")
        return dict(self.row)

    def authorized(self, worker_token: str, tenant_id: uuid.UUID, member_id: uuid.UUID, user_hash: str, nonce: uuid.UUID) -> None:
        self._note("authorized", user_hash)
        self.row.update(signin=True, signin_at=SIGNIN_AT)

    def free(self, worker_token: str, tenant_id: uuid.UUID, ig_id: str, page_id: str) -> bool:
        self._note("free", ig_id, page_id)
        return self.page_is_free

    def claim(self, worker_token: str, tenant_id: uuid.UUID, member_id: uuid.UUID, ig_id: str, page_id: str, username: str) -> str:
        self._note("claim", ig_id, page_id, username)
        if self.claim_result == "claimed":
            self.row.update(status="connected", ig_id=ig_id, page_id=page_id, username=username)
        return self.claim_result

    def flag(self, worker_token: str, tenant_id: uuid.UUID, ig_id: str, problem: str) -> None:
        self._note("flag", ig_id, problem)

    def removed(self, worker_token: str, user_hash: str, issued_at: str | None) -> None:
        self._note("removed", user_hash)

    def delete_data(self, worker_token: str, user_hash: str, issued_at: str | None) -> None:
        self._note("delete_data", user_hash)

    def purges(self, worker_token: str, limit: int) -> list[dict[str, Any]]:
        self._note("purges")
        out, self.to_purge = self.to_purge, []
        return out

    def purged(self, worker_token: str, tenant_id: uuid.UUID, token: bool, signin: bool, signin_at: str | None) -> None:
        self._note("purged", token, signin)
        if signin:
            self.row.update(signin=False, signin_at=None)

    def checks_due(self, worker_token: str, limit: int) -> list[dict[str, Any]]:
        self._note("checks_due")
        return list(self.due)

    def _answer(self, name: str, default: dict[str, Any]) -> dict[str, Any]:
        queued = self.answers.get(name)
        return queued.pop(0) if queued else default

    def inbound(self, worker_token: str, ig_id: str, mid: str, sender: str, kind: str, text: str | None, sent_at: str | None, optout: bool) -> dict[str, Any]:
        self._note("inbound", ig_id, mid, sender, kind, text, sent_at, optout)
        return self._answer("inbound", {"outcome": "stored", "tenant_id": str(TENANT), "lead_id": str(LEAD), "need_name": True, "optout": optout})

    def echo(self, worker_token: str, ig_id: str, mid: str, to: str, kind: str, text: str | None, sent_at: str | None) -> dict[str, Any]:
        self._note("echo", ig_id, mid, to, kind, text)
        return {"outcome": "matched"}

    def unsent(self, worker_token: str, ig_id: str, mid: str) -> dict[str, Any]:
        self._note("unsent", ig_id, mid)
        return {"outcome": "deleted"}

    def person_name(self, worker_token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, name: str, username: str) -> None:
        self._note("person_name", lead_id, name, username)

    def reply_finish(self, worker_token: str, reply_id: uuid.UUID, status: str, mid: str | None, failure: str | None) -> None:
        self._note("reply_finish", status, mid, failure)


class Scheduler:
    def __init__(self) -> None:
        self.invalidated = 0

    def token(self) -> str:
        return "meta-worker-token"   # the lead ads fake knows this one as the registered worker's

    def invalidate(self) -> None:
        self.invalidated += 1


class World:
    def __init__(self, *, allowed: frozenset[uuid.UUID] | None = frozenset({TENANT})) -> None:
        self.repo = FakeRepo()
        self.graph = FakeInstagramGraph()
        self.store = FakeSecretStore()
        self.secrets = InstagramSecrets(ConnectorVault(self.store))
        self.scheduler = Scheduler()
        self.ig = InstagramService(self.repo, self.graph, self.secrets, self.scheduler, app_id=FAKE_APP_ID, app_secret=APP_SECRET, web_base_url="https://web.test", allowed=allowed, user_hash=user_hash)
        self.later: list[Any] = []
        self.ig.spawn = self.later.append

    def signed_in(self) -> str:
        started = self.ig.connect("person", TENANT)
        state = started["authorize_url"].split("state=")[1].split("&")[0]
        from urllib.parse import unquote

        _, result = self.ig.finish(MEMBER, "a-code", unquote(state), None)
        return result

    def connected(self) -> None:
        assert self.signed_in() == "connected"
        assert self.ig.select("person", TENANT, MEMBER, IG)["state"] == "connected"


def code_of(info: pytest.ExceptionInfo[ApiError]) -> tuple[int, str]:
    return info.value.status_code, info.value.code


# ------------------------------------------------------------------------------------------------------------------ the webhook's envelopes
def message(sender: str = CUSTOMER, recipient: str = IG, **body: Any) -> dict[str, Any]:
    return {"sender": {"id": sender}, "recipient": {"id": recipient}, "timestamp": 1_796_000_000_000, "message": {"mid": "m-1", "text": "Is the green saree there?", **body}}


def delivery(*items: Any, ig_id: str = IG) -> dict[str, Any]:
    return {"object": "instagram", "entry": [{"id": ig_id, "time": 1, "messaging": list(items)}]}


def test_both_documented_envelopes_are_read_the_same() -> None:
    one = events_of(delivery(message()))
    other = events_of({"object": "instagram", "entry": [{"id": IG, "changes": [{"field": "messages", "value": {**message(), "timestamp": "1796000000"}}]}]})
    assert one == other and len(one) == 1
    event = one[0]
    assert (event.what, event.ig_id, event.mid, event.other, event.kind, event.text) == ("inbound", IG, "m-1", CUSTOMER, "text", "Is the green saree there?")
    assert event.sent_at is not None and event.sent_at.startswith("2026-")
    assert CUSTOMER not in repr(event) and "saree" not in repr(event), "an event never prints the customer or the words"


def test_echoes_deletions_media_and_what_is_left_out() -> None:
    echo = events_of(delivery(message(IG, CUSTOMER, is_echo=True)))
    assert [(e.what, e.other) for e in echo] == [("echo", CUSTOMER)]
    assert [(e.what, e.mid, e.text) for e in events_of(delivery(message(is_deleted=True)))] == [("unsent", "m-1", None)]
    photo = events_of(delivery(message(text=None, attachments=[{"type": "image", "payload": {"url": "https://x.test/a.jpg"}}])))
    assert (photo[0].kind, photo[0].text) == ("image", None)
    odd = events_of(delivery(message(text=None, attachments=[{"type": "IG Reel!"}]), message(text=None, is_unsupported=True, mid="m-2")))
    assert [e.kind for e in odd] == ["attachment", "unsupported"]
    left_out = [
        {"sender": {"id": CUSTOMER}, "recipient": {"id": IG}, "read": {"mid": "m-1"}},
        {"sender": {"id": CUSTOMER}, "recipient": {"id": IG}, "reaction": {"mid": "m-1"}},
        {"sender": {"id": CUSTOMER}, "recipient": {"id": IG}, "postback": {"mid": "m-1", "title": "x"}},
        message(IG, IG, is_echo=True),
        message(is_self=True),
        message(text="   "),
        message(mid="x" * 601),
        message(sender="not-a-number"),
        message(recipient="170000000000002"),   # not this entry's account
        message(IG, CUSTOMER),                  # sent BY the account without the echo mark
        None,
        "text",
    ]
    assert events_of(delivery(*left_out)) == []
    for bad in (None, [], {"object": "page", "entry": []}, {"object": "instagram"}, {"object": "instagram", "entry": [None, {"id": "x"}]}):  # type: ignore[var-annotated]
        assert events_of(bad) == []
    assert len(events_of(delivery(*[message(mid=f"m-{i}") for i in range(600)]))) == 500
    long = events_of(delivery(message(text="a" * 5000)))
    assert long[0].text is not None and len(long[0].text) == 4096


# ------------------------------------------------------------------------------------------------------------------ the sign-in and the choice
def test_the_sign_in_goes_back_to_the_web_and_a_choice_connects_one_account() -> None:
    world = World()
    url = world.ig.connect("person", TENANT)["authorize_url"]
    assert "redirect_uri=https%3A%2F%2Fweb.test%2Fintegrations%2Finstagram%2Freturn" in url
    assert world.signed_in() == "connected"
    assert world.repo.named("authorized") == [(user_hash(world.graph.user_id),)]
    assert world.secrets.signin_token(TENANT) == "long-fake-user-token-for-a-code"
    assert world.ig.accounts("person", TENANT, MEMBER) == {"items": [{"id": IG, "name": "invented.sample.shop", "selected": False}]}
    out = world.ig.select("person", TENANT, MEMBER, IG)
    assert out == {"state": "connected", "account": {"username": "invented.sample.shop"}, "problem": None, "last_message_at": None, "conversations_7d": 0}
    assert world.graph.fields[PAGE] == ("messages",)
    assert world.secrets.page_token(TENANT, PAGE) == "fake-page-token-1" and world.secrets.signin_token(TENANT) is None, "the sign-in token is deleted once it did its work"
    assert world.ig.select("person", TENANT, MEMBER, IG)["state"] == "connected", "a second press changes nothing"
    with pytest.raises(ApiError) as other:
        world.ig.select("person", TENANT, MEMBER, "170000000000002")
    assert code_of(other) == (409, "instagram_disconnect_first")


def test_a_sign_in_that_lacks_something_keeps_nothing() -> None:
    for change, word in (
        (lambda w: w.graph.scopes.discard("instagram_manage_messages"), "missing_permission"),
        (lambda w: setattr(w.graph, "my_accounts", []), "not_professional"),
        (lambda w: setattr(w.graph, "token_app_id", "999"), "error"),
        (lambda w: w.graph.fail.update(accounts=MetaError("unreachable")), "error"),
        (lambda w: w.repo.fail.update(state_use=InstagramStateError("used")), "expired"),
    ):
        world = World()
        change(world)
        assert world.signed_in() == word
        assert world.repo.named("authorized") == [] and world.secrets.signin_token(TENANT) is None and world.graph.subscribed == set(), word
    assert set(REQUIRED_PERMISSIONS) == {"instagram_basic", "instagram_manage_messages", "pages_manage_metadata", "pages_messaging", "pages_show_list"}


def test_only_who_started_a_sign_in_can_finish_it_and_a_workspace_off_the_list_gets_nothing() -> None:
    from urllib.parse import unquote

    world = World()
    state = unquote(world.ig.connect("person", TENANT)["authorize_url"].split("state=")[1].split("&")[0])
    assert world.ig.finish(uuid.UUID(int=5), "a-code", state, None) == (None, "error")
    assert world.ig.finish(MEMBER, "a-code", state + "x", None) == (None, "expired")
    assert world.repo.named("state_use") == [] and world.graph.calls == ["authorize_url"], "neither touched the code or the state"
    assert world.ig.finish(MEMBER, None, state, "access_denied") == (TENANT, "denied")
    off = World(allowed=frozenset())
    assert off.ig.finish(MEMBER, "a-code", state, None) == (None, "error") and off.repo.calls == []


def test_an_account_taken_or_without_message_access_is_refused() -> None:
    world = World()
    assert world.signed_in() == "connected"
    world.repo.page_is_free = False
    with pytest.raises(ApiError) as taken:
        world.ig.select("person", TENANT, MEMBER, IG)
    assert code_of(taken) == (409, "instagram_taken") and world.graph.subscribed == set()
    world.repo.page_is_free = True
    account = world.graph.my_accounts[0]
    page = account.page.__class__(account.page.id, account.page.name, account.page.token, frozenset({"ADVERTISE"}))
    world.graph.my_accounts = [account.__class__(account.ig_id, account.username, page)]
    with pytest.raises(ApiError) as silent:
        world.ig.select("person", TENANT, MEMBER, IG)
    assert code_of(silent) == (409, "instagram_no_messaging")
    with pytest.raises(ApiError) as unknown:
        world.ig.select("person", TENANT, MEMBER, "170000000000009")
    assert code_of(unknown) == (409, "instagram_account_unavailable")


def test_a_token_that_cannot_be_stored_leaves_the_card_asking_to_connect_again() -> None:
    world = World()
    assert world.signed_in() == "connected"
    real = world.store.put

    def refuse(name: str, value: str, *, ttl_s: int | None = None) -> None:
        if name.endswith("-conn-instagram"):
            raise SecretStoreError("no")
        real(name, value, ttl_s=ttl_s)

    world.store.put = refuse  # type: ignore[method-assign]
    with pytest.raises(ApiError) as failed:
        world.ig.select("person", TENANT, MEMBER, IG)
    assert code_of(failed) == (503, "instagram_secret_unavailable") and world.repo.named("flag") == [(IG, "expired")]


def test_disconnect_gives_up_the_page_and_the_tokens() -> None:
    world = World()
    world.connected()
    world.repo.to_purge = [{"tenant_id": str(TENANT), "token": True, "signin": False, "signin_at": None}]
    assert world.ig.disconnect("person", TENANT)["state"] == "not_connected"
    assert world.graph.subscribed == set() and world.secrets.page_token(TENANT, PAGE) is None
    assert ("purged", (True, False)) in world.repo.calls



def test_another_member_never_lists_or_chooses_from_someone_elses_sign_in() -> None:
    world = World()
    assert world.signed_in() == "connected"
    other = uuid.UUID(int=0x999)
    for attempt in (lambda: world.ig.accounts("person", TENANT, other), lambda: world.ig.select("person", TENANT, other, IG)):
        with pytest.raises(ApiError) as refused:
            attempt()  # type: ignore[no-untyped-call]
        assert code_of(refused) == (409, "instagram_signin_expired")
    assert world.graph.subscribed == set() and world.repo.named("claim") == []
    assert world.ig.select("person", TENANT, MEMBER, IG)["state"] == "connected"


def test_a_granted_page_the_list_leaves_out_is_read_by_id_and_chosen_only_when_its_messages_can_be_read() -> None:
    world = World()
    world.graph.unlisted = {PAGE}
    world.graph.granted_page_ids = {PAGE}
    assert world.signed_in() == "connected"
    assert [a["id"] for a in world.ig.accounts("person", TENANT, MEMBER)["items"]] == [IG]
    world.graph.no_message_access = {PAGE}
    with pytest.raises(ApiError) as silent:
        world.ig.select("person", TENANT, MEMBER, IG)
    assert code_of(silent) == (409, "instagram_no_messaging") and world.graph.subscribed == set()
    world.graph.no_message_access = set()
    assert world.ig.select("person", TENANT, MEMBER, IG)["state"] == "connected"
    without = World()
    without.graph.unlisted = {PAGE}
    assert without.signed_in() == "not_professional", "no grant names the Page: nothing is read by id"
    assert "account_by_page_id" not in without.graph.calls


def test_a_kept_token_of_another_person_reads_no_page_by_id() -> None:
    world = World()
    world.graph.unlisted = {PAGE}
    world.graph.granted_page_ids = {PAGE}
    assert world.signed_in() == "connected"
    world.graph.user_id = "9000000000002"
    world.graph.calls.clear()
    assert world.ig.accounts("person", TENANT, MEMBER) == {"items": []} and "account_by_page_id" not in world.graph.calls


# ------------------------------------------------------------------------------------------------------------------ one Page, two features
def leads_service(world: World) -> tuple[MetaLeadsService, FakeMetaGraph, Any]:
    from tests.meta_leads_fakes import (
        FakeMetaRepo as LeadsRepo,  # the lead ads database's answers, as its own tests give them
    )

    repo = LeadsRepo()
    graph = FakeMetaGraph()
    graph.subscribed, graph.fields = world.graph.subscribed, world.graph.fields   # one Meta
    secrets = MetaLeadsSecrets(ConnectorVault(world.store))
    service = MetaLeadsService(repo, graph, secrets, world.scheduler, app_id=FAKE_APP_ID, app_secret=APP_SECRET, verify_token="v", allowed=frozenset({TENANT}))  # type: ignore[arg-type]
    service.instagram = world.ig
    return service, graph, repo


def test_a_page_both_features_use_stays_subscribed_to_both_and_each_disconnect_leaves_the_other() -> None:
    world = World()
    world.repo.leads_page = PAGE
    world.connected()
    assert world.graph.fields[PAGE] == ("leadgen", "messages"), "connecting Instagram keeps the leads coming"
    world.ig.disconnect("person", TENANT)
    assert world.graph.fields[PAGE] == ("leadgen",) and PAGE in world.graph.subscribed, "disconnecting Instagram keeps the leads coming"


def test_unsure_what_else_uses_the_page_the_subscription_is_left_alone() -> None:
    from app.tenancy.repository import RepositoryError

    world = World()
    world.connected()
    world.repo.fail["page_uses"] = RepositoryError("down")
    assert world.ig.disconnect("person", TENANT)["state"] == "not_connected"
    assert world.graph.fields[PAGE] == ("messages",)


# ------------------------------------------------------------------------------------------------------------------ a person's reply
def test_a_reply_is_begun_sent_once_and_recorded() -> None:
    world = World()
    world.connected()
    key = uuid.UUID(int=0xABC)
    out = world.ig.reply("person", TENANT, LEAD, "  Yes, we have it.  ", key)
    assert out == {"reply_id": str(uuid.UUID(int=7)), "status": "sent", "failure": None}
    assert world.repo.named("reply_begin") == [("person", LEAD, "Yes, we have it.", key)], "the database decides with the PERSON's sign-in"
    assert world.graph.sent == [(CUSTOMER, "Yes, we have it.")] and world.repo.named("reply_finish") == [("sent", "fake-mid-out-1", None)]
    world.repo.begin = {"outcome": "replayed", "reply_id": str(uuid.UUID(int=7)), "status": "sent", "failure": None}
    assert world.ig.reply("person", TENANT, LEAD, "Yes, we have it.", key)["status"] == "sent" and len(world.graph.sent) == 1, "the same press never sends twice"


@pytest.mark.parametrize("outcome", sorted(REPLY_REFUSALS))
def test_every_refusal_of_the_database_sends_nothing(outcome: str) -> None:
    world = World()
    world.connected()
    world.repo.begin = {"outcome": outcome}
    with pytest.raises(ApiError) as refused:
        world.ig.reply("person", TENANT, LEAD, "hello", uuid.uuid4())
    assert code_of(refused) == REPLY_REFUSALS[outcome][:2] and world.graph.sent == [] and world.repo.named("reply_finish") == []


def test_what_may_have_left_is_unknown_never_failed_and_a_clear_refusal_is_failed() -> None:
    for error, status, failure, flagged in (
        (MetaError("unreachable"), "unknown", "unreachable", []),
        (RuntimeError("odd"), "unknown", "error", []),
        (MetaError("permission"), "failed", "permission", []),
        (MetaError("rate"), "failed", "rate", []),
        (MetaError("refused"), "failed", "refused", []),
        (MetaError("token"), "failed", "token", [(IG, "expired")]),
    ):
        world = World()
        world.connected()
        world.graph.fail["send_text"] = error  # type: ignore[assignment]
        out = world.ig.reply("person", TENANT, LEAD, "hello", uuid.uuid4())
        assert (out["status"], out["failure"]) == (status, failure), error
        assert world.repo.named("reply_finish") == [(status, None, failure)] and world.repo.named("flag") == flagged


def test_no_token_or_no_key_store_fails_before_anything_is_sent_and_a_reply_that_is_too_long_never_begins() -> None:
    world = World()
    world.connected()
    world.secrets.delete_page(TENANT)
    out = world.ig.reply("person", TENANT, LEAD, "hello", uuid.uuid4())
    assert (out["status"], out["failure"]) == ("failed", "no_token") and world.graph.sent == [] and world.repo.named("flag") == [(IG, "expired")]
    world = World()
    world.connected()
    for text in ("", "   ", "క" * 334):   # 334 Telugu letters are 1,002 bytes
        with pytest.raises(ApiError) as long:
            world.ig.reply("person", TENANT, LEAD, text, uuid.uuid4())
        assert code_of(long) == (422, "instagram_too_long")
    assert world.repo.named("reply_begin") == []
    assert world.ig.reply("person", TENANT, LEAD, "క" * 333, uuid.uuid4())["status"] == "sent"


def test_a_send_that_could_not_be_recorded_still_says_how_it_went() -> None:
    from app.tenancy.repository import RepositoryError

    world = World()
    world.connected()
    world.repo.fail["reply_finish"] = RepositoryError("down")
    assert world.ig.reply("person", TENANT, LEAD, "hello", uuid.uuid4())["status"] == "sent"


def test_a_success_without_a_message_id_is_unknown() -> None:
    import httpx

    seen: list[tuple[str, Any]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, json.loads(request.content)))
        return httpx.Response(200, json={"recipient_id": CUSTOMER})

    graph = InstagramGraph(FAKE_APP_ID, APP_SECRET, "55", client=httpx.Client(transport=httpx.MockTransport(answer)))
    with pytest.raises(MetaError) as unsure:
        graph.send_text("page-token", CUSTOMER, "hello")
    assert unsure.value.reason == "unreachable"
    assert seen == [("/v25.0/me/messages", {"recipient": {"id": CUSTOMER}, "message": {"text": "hello"}})]
    assert "config_id=55" in graph.authorize_url(state="s", redirect_uri="https://web.test/integrations/instagram/return")


def test_only_a_page_with_a_professional_account_is_an_account() -> None:
    good = {"id": PAGE, "name": "Invented", "access_token": "t", "tasks": ["MESSAGING"], "instagram_business_account": {"id": IG, "username": "a.shop"}}
    account = account_of(good)
    assert account is not None and (account.ig_id, account.username, account.page.id) == (IG, "a.shop", PAGE)
    assert "t" != repr(account.page) and "token=" not in repr(account)
    for bad in (None, {}, {**good, "instagram_business_account": None}, {**good, "access_token": ""}, {**good, "id": "x"}, {**good, "instagram_business_account": {"id": "x"}}):
        assert account_of(bad) is None
    odd = account_of({**good, "instagram_business_account": {"id": IG, "username": "not a name!"}})
    assert odd is not None and odd.username == ""


# ------------------------------------------------------------------------------------------------------------------ messages in
def test_every_message_is_kept_before_the_answer_stop_is_noted_and_the_name_is_asked_afterwards(caplog: pytest.LogCaptureFixture) -> None:
    world = World()
    world.connected()
    world.graph.profiles[CUSTOMER] = ("Invented Person", "invented.person")
    payload = delivery(message(), message(IG, CUSTOMER, is_echo=True, mid="m-2"), message(is_deleted=True, mid="m-3"), message(mid="m-4", text="STOP"), message(mid="m-5", text="please stop by tomorrow"))
    with caplog.at_level(logging.INFO):
        totals = world.ig.receive("worker-token", payload)
    assert totals == {"events": 5, "stored": 5, "duplicate": 0, "other": 0}
    assert [a[1] for a in world.repo.named("inbound")] == ["m-1", "m-4", "m-5"] and [a[6] for a in world.repo.named("inbound")] == [False, True, False]
    assert [a[1] for a in world.repo.named("echo")] == ["m-2"] and [a[1] for a in world.repo.named("unsent")] == ["m-3"]
    assert world.repo.named("person_name") == [], "Meta is answered first"
    for job in world.later:
        job()
    assert world.repo.named("person_name") == [(LEAD, "Invented Person", "invented.person")], "asked once for one person"
    for private in (CUSTOMER, "saree", "Invented Person", "invented.person"):
        assert private not in caplog.text, private


def test_a_stop_asks_for_no_name_and_a_failed_name_changes_nothing() -> None:
    world = World()
    world.connected()
    world.repo.answers["inbound"] = [{"outcome": "stored", "tenant_id": str(TENANT), "lead_id": str(LEAD), "need_name": True, "optout": True}]
    world.ig.receive("worker-token", delivery(message(text="STOP")))
    assert world.later == []
    world.graph.fail["profile"] = MetaError("permission")
    world.ig.receive("worker-token", delivery(message(mid="m-9")))
    world.later[0]()
    assert world.repo.named("person_name") == []


# ------------------------------------------------------------------------------------------------------------------ the app's one webhook, removal and data deletion
def signed(body: bytes) -> str:
    return "sha256=" + hmac.new(APP_SECRET.encode(), body, hashlib.sha256).hexdigest()


def signed_request(user_id: str) -> str:
    import base64

    body = base64.urlsafe_b64encode(json.dumps({"algorithm": "HMAC-SHA256", "user_id": user_id, "issued_at": 1_796_000_000}).encode()).decode().rstrip("=")
    mac = base64.urlsafe_b64encode(hmac.new(APP_SECRET.encode(), body.encode(), hashlib.sha256).digest()).decode().rstrip("=")
    return f"{mac}.{body}"


def test_the_one_webhook_takes_instagram_only_when_signed_and_drops_it_while_instagram_is_off() -> None:
    from app.tenancy.repository import RepositoryError

    world = World()
    world.connected()
    leads, _, _ = leads_service(world)
    body = json.dumps(delivery(message())).encode()
    with pytest.raises(ApiError) as unsigned:
        leads.receive(body, "sha256=" + "0" * 64, json.loads(body))
    assert unsigned.value.status_code == 401 and world.repo.named("inbound") == []
    leads.receive(body, signed(body), json.loads(body))
    assert len(world.repo.named("inbound")) == 1
    world.repo.fail["inbound"] = RepositoryError("down")
    with pytest.raises(ApiError) as down:
        leads.receive(body, signed(body), json.loads(body))
    assert down.value.status_code == 503, "Meta sends it again"
    leads.instagram = None
    leads.receive(body, signed(body), json.loads(body))   # off: answered, and nothing is asked of the database
    assert len(world.repo.named("inbound")) == 2


def test_removal_and_data_deletion_reach_both_features_and_the_sweep_cleans_both() -> None:
    world = World()
    world.connected()
    leads, _, leads_repo = leads_service(world)
    leads.deauthorize(signed_request("9000000000001"))
    leads.delete_data(signed_request("9000000000001"))
    assert world.repo.named("removed") == [(user_hash("9000000000001"),)] and world.repo.named("delete_data") == [(user_hash("9000000000001"),)]
    world.repo.to_purge = [{"tenant_id": str(TENANT), "token": True, "signin": False, "signin_at": None}]
    assert leads.sweep_for("meta-worker-token") >= 1 and world.secrets.page_token(TENANT, PAGE) is None
    assert leads_repo is not None


# ------------------------------------------------------------------------------------------------------------------ the daily look
def test_the_daily_check_heals_a_missing_subscription_and_flags_what_only_a_person_can_put_right() -> None:
    world = World()
    world.connected()
    world.repo.due = [{"tenant_id": str(TENANT), "ig_id": IG, "page_id": PAGE}]
    world.graph.fields[PAGE] = ("leadgen",)
    world.ig.check_health("worker-token")
    assert world.graph.fields[PAGE] == ("messages",) and world.repo.named("flag") == []
    for reason, problem in (("token", "expired"), ("permission", "permission_removed")):
        world.repo.calls.clear()
        world.graph.fail["is_subscribed"] = MetaError(reason)
        world.ig.check_health("worker-token")
        assert world.repo.named("flag") == [(IG, problem)]
    world.repo.calls.clear()
    world.graph.fail["is_subscribed"] = MetaError("unreachable")
    world.ig.check_health("worker-token")
    assert world.repo.named("flag") == []


# ------------------------------------------------------------------------------------------------------------------ the database's names
def test_the_repository_calls_the_migrations_functions() -> None:
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[3] / "supabase" / "migrations"
    sql = "".join(p.read_text() for p in sorted(root.glob("202612319*_instagram*.sql")))
    declared = {m.group(1): m.group(2) for m in re.finditer(r"create (?:or replace )?function public\.(\w+)\(([^)]*)\)", sql)}

    class Rpc:
        def __init__(self) -> None:
            self.seen: list[tuple[str, set[str]]] = []

        def object(self, token: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
            self.seen.append((name, set(args)))
            return {"result": "claimed"}

        def call(self, token: str, name: str, args: dict[str, Any]) -> Any:
            self.seen.append((name, set(args)))
            return True

        def array(self, token: str, name: str, args: dict[str, Any]) -> list[Any]:
            self.seen.append((name, set(args)))
            return []

    rpc = Rpc()
    repo = PostgrestInstagramRepository("http://x", "k", rpc=rpc)  # type: ignore[arg-type]
    i = uuid.UUID(int=1)
    repo.status("t", i), repo.connect_start("t", i), repo.disconnect("t", i), repo.reply_begin("t", i, i, "x", i), repo.page_uses("t", i, "1"), repo.state_use("t", i, i, i), repo.connection("t", i)  # type: ignore[func-returns-value]
    repo.authorized("t", i, i, "h", i), repo.free("t", i, "1", "2"), repo.claim("t", i, i, "1", "2", "u"), repo.flag("t", i, "1", "expired"), repo.removed("t", "h", None), repo.delete_data("t", "h", None)  # type: ignore[func-returns-value]
    repo.purges("t", 1), repo.purged("t", i, True, False, None), repo.checks_due("t", 1), repo.inbound("t", "1", "m", "2", "text", "x", None, False), repo.echo("t", "1", "m", "2", "text", "x", None)  # type: ignore[func-returns-value]
    repo.unsent("t", "1", "m"), repo.person_name("t", i, i, "n", "u"), repo.reply_finish("t", i, "sent", "m", None)  # type: ignore[func-returns-value]
    assert len(rpc.seen) == 21
    for name, args in rpc.seen:
        params = {part.split()[0] for part in declared[name].split(",") if part.strip()}
        assert args <= params, (name, args - params)
        required = {part.split()[0] for part in declared[name].split(",") if part.strip() and "default" not in part}
        assert required <= args, (name, required - args)


# ------------------------------------------------------------------------------------------------------------------ the switch
def settings(**over: Any) -> Settings:
    base: dict[str, Any] = dict(app_env="development", meta_leads_connect="on", meta_lead_provider="fake", meta_connect_tenants=str(TENANT), workspace_secrets="fake",
                                scheduler_email="worker@demo.example.test", scheduler_password="x" * 20, public_base_url="http://localhost:8000", public_web_base_url="http://localhost:3000")
    return Settings(**{**base, **over})


def test_off_by_default_on_only_beside_connect_with_facebook_and_never_with_a_shared_configuration() -> None:
    off = build_meta_leads(settings(), "http://rest", "http://auth", "anon")
    assert off is not None and off.instagram is None
    on = build_meta_leads(settings(instagram_connect="on"), "http://rest", "http://auth", "anon")
    assert on is not None and on.instagram is not None and on.instagram.allows(TENANT) and not on.instagram.allows(uuid.UUID(int=2))
    assert on.instagram.redirect_uri == "http://localhost:3000/integrations/instagram/return"
    with pytest.raises(ConfigurationError, match="needs META_LEADS_CONNECT=on"):
        build_meta_leads(settings(instagram_connect="on", meta_leads_connect="off"), "http://rest", "http://auth", "anon")
    real = dict(app_env="staging", meta_lead_provider="graph", workspace_secrets="gcp", workspace_secrets_project="p-test", public_base_url="https://api.test", public_web_base_url="https://web.test",
                meta_leads_app_id="111", meta_leads_app_secret="s" * 32, meta_leads_config_id="222", meta_leads_verify_token="v" * 32, instagram_connect="on")
    with pytest.raises(ConfigurationError, match="META_INSTAGRAM_CONFIG_ID"):
        build_meta_leads(settings(**real), "http://rest", "http://auth", "anon")
    with pytest.raises(ConfigurationError, match="own sign-in configuration"):
        build_meta_leads(settings(**real, meta_instagram_config_id="222"), "http://rest", "http://auth", "anon")
    worker = build_meta_leads(settings(**real), "http://rest", "http://auth", "anon", for_api=False)
    assert worker is not None and worker.instagram is not None, "the worker needs no sign-in configuration"
