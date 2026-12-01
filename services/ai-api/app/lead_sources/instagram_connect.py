"""What "Connect Instagram" does (docs/contracts/instagram-dm.md). Built only when INSTAGRAM_CONNECT is on, beside "Connect with Facebook" (the same Meta app, the same secret store, the same worker
account, the same webhook address and removal/data-deletion calls, the same list of workspaces). The rules of meta_connect.py hold here too:
  * a business gets an account only after Meta itself listed it for the person who just signed in, and the database tie is the server's own step;
  * a connection missing any required permission keeps NOTHING.
And two of its own:
  * a REPLY is written and sent by a person. The database decides whether it may go (the 24-hour window, a stop, the sending switch); it is sent once. When Meta may or may not have it ("unknown")
    it is never sent again by itself;
  * one app subscription per Page carries both features, and Meta REPLACES its field list at each subscribe: every subscribe names everything this business still uses on that Page.

No name, username, message, token or id of a customer is logged: closed words, counts and Meta's own numbers."""

# ruff: noqa: E501

from __future__ import annotations

import dataclasses
import hmac
import logging
import re
import threading
import uuid
from collections.abc import Callable
from typing import Any

from app.errors import ApiError, not_found
from app.google_calendar.state import StateSigner
from app.lead_sources import meta_gate
from app.lead_sources.instagram_events import events_of
from app.lead_sources.instagram_graph import (
    MAX_REPLY_BYTES,
    MESSAGE_TASKS,
    REQUIRED_PERMISSIONS,
    InstagramAccount,
    InstagramApi,
)
from app.lead_sources.instagram_repository import InstagramRepository, InstagramStateError
from app.lead_sources.instagram_secrets import InstagramSecrets
from app.lead_sources.meta import MetaError
from app.lead_sources.meta_graph import LEADGEN_FIELD, MESSAGES_FIELD, TokenInfo
from app.scheduler.session import SignInError
from app.tenancy.repository import Forbidden, RepositoryError, TokenRejected
from app.whatsapp import optout
from app.workspace_secrets import SecretStoreError

logger = logging.getLogger("app.lead_sources.instagram")

RETURN_PATH = "/integrations/instagram/return"   # Meta sends the browser to this WEB page, which finishes through the API with the signed-in person's own session
CHECKS_PER_TICK = 5
MAX_BY_ID = 25   # granted Pages that me/accounts did not list, read one by one
NO_MESSAGE_ACCESS = "NO_MESSAGE_ACCESS"   # a Page read by id whose conversations Meta refuses: listed, never chosen
CLEAN_NOW = 100
_IG_ID = re.compile(r"[0-9]{1,32}")

SIGNIN_EXPIRED = (409, "instagram_signin_expired", "The sign-in has run out. Press Connect Instagram again.")
ACCOUNT_UNAVAILABLE = (409, "instagram_account_unavailable", "That Instagram account was not shared with us. Connect again and choose it on Facebook.")
NO_MESSAGING = (409, "instagram_no_messaging", "You cannot reply to messages for the Facebook Page of that account. Ask a Page admin for message access.")
TAKEN = (409, "instagram_taken", "That Instagram account or its Facebook Page is connected to another business. It must be disconnected there first.")
DISCONNECT_FIRST = (409, "instagram_disconnect_first", "Disconnect the account you have connected before you choose another one.")
PERMISSION_MISSING = (409, "instagram_permission_missing", "Meta did not give a permission we need. Connect again and allow every permission.")
TRY_LATER = (429, "instagram_try_later", "Too many connection attempts. Try again in a few minutes.")
META_DOWN = (502, "instagram_unavailable", "Instagram did not answer. Try again in a moment.")
SECRETS_DOWN = (503, "instagram_secret_unavailable", "The connection's key store did not answer. Try again in a moment.")
NOT_CONNECTED = (409, "instagram_not_connected", "Connect Instagram first.")
RECEIVING_DOWN = (503, "instagram_receiving_unavailable", "Not available right now.")
# why a reply may not go, as the database words it
REPLY_REFUSALS: dict[str, tuple[int, str, str]] = {
    "not_connected": NOT_CONNECTED,
    "no_conversation": (409, "instagram_no_conversation", "This person has not written to the connected Instagram account."),
    "stopped": (409, "contact_stopped", "This person asked not to be contacted."),
    "switched_off": (409, "sending_switched_off", "Sending is switched off right now."),
    "read_only": (403, "workspace_read_only", "This workspace is read-only because its plan has ended. You can still sign in, view and export your data. Choose a plan to continue."),
    "window_closed": (409, "instagram_window_closed", "Instagram allows a reply only within 24 hours of their message."),
    "too_many": (429, "instagram_too_many", "Too many replies to this person just now. Try again in a few minutes."),
}


def _thread(run: Callable[[], None]) -> None:
    threading.Thread(target=run, name="instagram-names", daemon=True).start()


class InstagramService:
    def __init__(self, repo: InstagramRepository, graph: InstagramApi, secrets: InstagramSecrets, scheduler: Any, *, app_id: str, app_secret: str, web_base_url: str,
                 allowed: frozenset[uuid.UUID] | None = frozenset(), user_hash: Callable[[str], str]) -> None:
        self.repo = repo
        self.graph = graph
        self.secrets = secrets
        self.scheduler = scheduler
        self.app_id = app_id
        self.allowed = allowed
        self.user_hash = user_hash   # the same hash as "Connect with Facebook": Meta's removal and data-deletion calls name one person for both
        self.signer = StateSigner(f"instagram|{app_secret}".encode())
        self.redirect_uri = web_base_url.rstrip("/") + RETURN_PATH
        self.spawn: Callable[[Callable[[], None]], None] = _thread

    def __repr__(self) -> str:
        return "InstagramService(<configured>)"

    def allows(self, tenant_id: uuid.UUID) -> bool:
        return meta_gate.allows(self.allowed, tenant_id)

    def _worker(self) -> str:
        try:
            return str(self.scheduler.token())
        except SignInError:
            raise ApiError(*RECEIVING_DOWN) from None

    # ------------------------------------------------------------------------------------------------------------- the one Page subscription
    def uses_page(self, worker_token: str, tenant_id: uuid.UUID, page_id: str) -> bool:
        return self.repo.page_uses(worker_token, tenant_id, page_id).get("instagram") is True

    def _fields(self, worker_token: str, tenant_id: uuid.UUID, page_id: str) -> tuple[str, ...]:
        """What the Page must be subscribed to for an Instagram connection: messages, and the leads too when this business reads that Page's leads."""
        leads = self.repo.page_uses(worker_token, tenant_id, page_id).get("leads") is True
        return (LEADGEN_FIELD, MESSAGES_FIELD) if leads else (MESSAGES_FIELD,)

    # ------------------------------------------------------------------------------------------------------------- what a person sees
    def status(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        found = self.repo.status(token, tenant_id)   # Owner or Admin of THIS business: the database checks
        state = found.get("status") if found.get("status") in ("connected", "needs_attention") else "not_connected"
        held = state != "not_connected"
        return {"state": state, "account": {"username": found.get("username") or ""} if held else None, "problem": found.get("problem") if held else None,
                "last_message_at": found.get("last_message_at") if held else None, "conversations_7d": int(found.get("conversations_7d") or 0) if held else 0}

    def holds(self, token: str, tenant_id: uuid.UUID) -> bool:
        found = self.repo.status(token, tenant_id)   # Owner or Admin of THIS business: the database checks
        return bool(found.get("page_id") or found.get("signin"))

    # ------------------------------------------------------------------------------------------------------------- start and the return
    def connect(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        try:
            started = self.repo.connect_start(token, tenant_id)
        except InstagramStateError:
            raise ApiError(*TRY_LATER, headers={"Retry-After": "600"}) from None
        state = self.signer.sign(tenant_id, uuid.UUID(str(started["member_id"])), uuid.UUID(str(started["nonce"])))
        return {"authorize_url": self.graph.authorize_url(state=state, redirect_uri=self.redirect_uri)}

    def finish(self, user_id: uuid.UUID, code: str | None, state: str | None, error: str | None) -> tuple[uuid.UUID | None, str]:
        """(the business, a closed word: connected, denied, missing_permission, not_professional, expired, error). The business is None whenever the caller may not learn it."""
        parsed = self.signer.verify(state or "")
        if parsed is None:
            return None, "expired"
        if parsed.member_id != user_id:
            logger.warning("instagram connect: a sign-in was brought back by another person than who started it: refused")
            return None, "error"
        if not self.allows(parsed.tenant_id):
            return None, "error"
        sched = self._worker()
        try:
            self.repo.state_use(sched, parsed.nonce, parsed.tenant_id, parsed.member_id)
        except InstagramStateError:
            return parsed.tenant_id, "expired"
        except Forbidden:
            return parsed.tenant_id, "error"
        if error or not code:
            return parsed.tenant_id, "denied"
        return parsed.tenant_id, self._signed_in(sched, parsed.tenant_id, parsed.member_id, parsed.nonce, code)

    def _signed_in(self, sched: str, tenant_id: uuid.UUID, member_id: uuid.UUID, nonce: uuid.UUID, code: str) -> str:
        try:
            user_token = self.graph.long_lived_token(self.graph.exchange_code(code, self.redirect_uri))
            info = self.graph.inspect_token(user_token)
            if not info.valid or info.app_id != self.app_id or not info.user_id:
                logger.warning("instagram connect: the token was not one of our app's")
                return "error"
            if not set(REQUIRED_PERMISSIONS) <= info.scopes:
                logger.info("instagram connect: %d required permissions were not given", len(set(REQUIRED_PERMISSIONS) - info.scopes))
                return "missing_permission"
            accounts = self._shared_accounts(user_token, info)
        except MetaError as exc:
            logger.info("instagram connect: refused: reason=%s %s", exc.reason, exc.detail)
            return "missing_permission" if exc.reason == "permission" else "error"
        who = self.user_hash(info.user_id)
        try:
            held = self.repo.connection(sched, tenant_id).get("ig_id")
            if held:   # connecting again: the account this business holds must be among those just shared, or nothing is kept
                account = next((a for a in accounts if a.ig_id == held), None)
                if account is None:
                    return "missing_permission"
                record = lambda: self.repo.authorized(sched, tenant_id, member_id, who, nonce)  # noqa: E731
                return "connected" if self._attach(sched, tenant_id, member_id, account, record) == "claimed" else "error"
            if not accounts:   # no shared Page has an Instagram professional account linked to it: nothing is kept
                return "not_professional"
            # the sign-in is recorded FIRST: whatever happens next, the worker knows there is a token to delete within the hour
            self.repo.authorized(sched, tenant_id, member_id, who, nonce)
            try:
                self.secrets.put_signin(tenant_id, user_token, who, member_id)
            except SecretStoreError:
                self._purge_signin(sched, tenant_id)
                raise
        except MetaError as exc:
            logger.info("instagram connect: the Page could not be subscribed: reason=%s %s", exc.reason, exc.detail)
            return "missing_permission" if exc.reason == "permission" else "error"
        except (InstagramStateError, SecretStoreError) as exc:
            logger.warning("instagram connect: not stored (%s)", exc.__class__.__name__)
            return "error"
        logger.info("instagram connect: signed in, accounts=%d", len(accounts))
        return "connected"

    def _shared_accounts(self, user_token: str, info: TokenInfo) -> list[InstagramAccount]:
        """The accounts of this sign-in: those of the Pages me/accounts lists, and of every granted Page it leaves out, read by its id (the same rules as the lead ads fallback, meta_connect.py).
        `info` is debug_token's answer for THIS token, already checked. A Page read by id carries no tasks, so it counts as one whose messages may be answered only when Meta lets its token read its
        Instagram conversations. Anything that goes wrong is raised: never part of a list."""
        listed = self.graph.accounts(user_token)
        missing = sorted(info.page_ids - {a.page.id for a in listed})[:MAX_BY_ID]
        found: list[InstagramAccount] = []
        for page_id in missing:
            account = self.graph.account_by_page_id(page_id, user_token)
            if account is not None and account.page.id == page_id:
                allowed = self.graph.messages_readable(account.page.id, account.page.token)
                found.append(dataclasses.replace(account, page=dataclasses.replace(account.page, tasks=frozenset({"MESSAGING" if allowed else NO_MESSAGE_ACCESS}))))
        logger.info("instagram connect: accounts listed=%d granted_pages=%d read_by_id=%d", len(listed), len(info.page_ids), len(found))
        return listed + found

    def _attach(self, sched: str, tenant_id: uuid.UUID, member_id: uuid.UUID, account: InstagramAccount, once_subscribed: Callable[[], object] | None = None) -> str:
        page = account.page
        self.graph.subscribe(page.id, page.token, self._fields(sched, tenant_id, page.id))
        if once_subscribed is not None:
            once_subscribed()
        result = self.repo.claim(sched, tenant_id, member_id, account.ig_id, page.id, account.username)
        if result != "claimed":
            return result
        try:
            self.secrets.put_page(tenant_id, page.id, page.token)
        except SecretStoreError:
            self.repo.flag(sched, tenant_id, account.ig_id, "expired")   # held but without a token: the card says to connect again
            raise
        self._purge_signin(sched, tenant_id)
        logger.info("instagram connect: an account is connected")
        return result

    def _purge_signin(self, sched: str, tenant_id: uuid.UUID) -> None:
        try:
            signin_at = self.repo.connection(sched, tenant_id).get("signin_at")
            self.secrets.delete_signin(tenant_id)
            self.repo.purged(sched, tenant_id, False, True, signin_at)
        except (SecretStoreError, RepositoryError) as exc:
            logger.warning("instagram connect: the sign-in token waits to be deleted (%s)", exc.__class__.__name__)

    # ------------------------------------------------------------------------------------------------------------- the account list and the choice
    def _signin_accounts(self, tenant_id: uuid.UUID, member_id: uuid.UUID) -> list[InstagramAccount] | None:
        """The accounts of the sign-in in flight, or None when there is none or it is not THIS member's."""
        try:
            record = self.secrets.signin_record(tenant_id)
        except SecretStoreError:
            raise ApiError(*SECRETS_DOWN) from None
        if record is None or record[2] != str(member_id):
            return None
        user_token, who, _by = record
        try:
            info = self.graph.inspect_token(user_token)
            if info.valid and info.app_id == self.app_id and info.user_id and hmac.compare_digest(self.user_hash(info.user_id), who) and set(REQUIRED_PERMISSIONS) <= info.scopes:
                return self._shared_accounts(user_token, info)
            logger.warning("instagram connect: the kept sign-in token did not check out: only the listed accounts are offered")
            return self.graph.accounts(user_token)
        except MetaError as exc:
            raise ApiError(*(SIGNIN_EXPIRED if exc.reason == "token" else PERMISSION_MISSING if exc.reason == "permission" else META_DOWN)) from None

    def accounts(self, token: str, tenant_id: uuid.UUID, member_id: uuid.UUID) -> dict[str, Any]:
        """`{items: [{id, name, selected}]}`: the accounts of a fresh sign-in; afterwards the connected one. `id` is the account's, `name` its username."""
        found = self.repo.status(token, tenant_id)   # Owner or Admin of THIS business, before any secret is read
        held = found.get("ig_id")
        if found.get("signin"):
            shared = self._signin_accounts(tenant_id, member_id)
            if shared is not None:
                return {"items": [{"id": a.ig_id, "name": a.username or a.page.name, "selected": a.ig_id == held} for a in shared]}
        if held:
            return {"items": [{"id": held, "name": found.get("username") or held, "selected": True}]}
        raise ApiError(*(SIGNIN_EXPIRED if found.get("signin") else NOT_CONNECTED))

    def select(self, token: str, tenant_id: uuid.UUID, member_id: uuid.UUID, ig_id: str) -> dict[str, Any]:
        if not _IG_ID.fullmatch(ig_id):
            raise not_found()
        found = self.repo.status(token, tenant_id)
        held = found.get("ig_id")
        if held and held != ig_id:
            raise ApiError(*DISCONNECT_FIRST)
        if not found.get("signin"):
            if held == ig_id and found.get("status") == "connected":
                return self.status(token, tenant_id)   # a second press
            raise ApiError(*SIGNIN_EXPIRED)
        shared = self._signin_accounts(tenant_id, member_id)
        if shared is None:
            raise ApiError(*SIGNIN_EXPIRED)
        account = next((a for a in shared if a.ig_id == ig_id), None)
        if account is None:
            raise ApiError(*ACCOUNT_UNAVAILABLE)
        if account.page.tasks and not account.page.tasks & MESSAGE_TASKS:
            raise ApiError(*NO_MESSAGING)
        sched = self._worker()
        try:
            if not self.repo.free(sched, tenant_id, account.ig_id, account.page.id):
                raise ApiError(*TAKEN)
            result = self._attach(sched, tenant_id, member_id, account)
        except TokenRejected:   # OUR worker sign-in was refused, not the person's
            self.scheduler.invalidate()
            raise ApiError(*RECEIVING_DOWN) from None
        except MetaError as exc:
            logger.info("instagram connect: the Page could not be subscribed: reason=%s %s", exc.reason, exc.detail)
            raise ApiError(*(SIGNIN_EXPIRED if exc.reason == "token" else PERMISSION_MISSING if exc.reason == "permission" else META_DOWN)) from None
        except InstagramStateError:
            raise ApiError(*SIGNIN_EXPIRED) from None
        except SecretStoreError:
            raise ApiError(*SECRETS_DOWN) from None
        if result != "claimed":
            raise ApiError(*{"taken": TAKEN, "disconnect_first": DISCONNECT_FIRST}.get(result, META_DOWN))
        return self.status(token, tenant_id)

    # ------------------------------------------------------------------------------------------------------------- disconnect
    def disconnect(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """The Page stops sending messages (it goes on sending leads when this business reads them), the connection is given up and the tokens are deleted. Conversations stay."""
        found = self.repo.status(token, tenant_id)
        page_id = found.get("page_id")
        if page_id:
            try:   # changed WHILE this business still holds the Page. Best effort: messages for an account nobody holds are ignored
                page_token = self.secrets.page_token(tenant_id, str(page_id))
                if page_token is not None:
                    if self.repo.page_uses(self._worker(), tenant_id, str(page_id)).get("leads") is True:
                        self.graph.subscribe(str(page_id), page_token, (LEADGEN_FIELD,))
                    else:
                        self.graph.unsubscribe(str(page_id), page_token)
            except MetaError as exc:
                logger.info("instagram disconnect: the Page subscription was not changed: reason=%s %s", exc.reason, exc.detail)
            except (SecretStoreError, RepositoryError, ApiError) as exc:   # unsure what else uses the Page: it is left as it is
                logger.warning("instagram disconnect: the Page subscription was left as it is (%s)", exc.__class__.__name__)
        self.repo.disconnect(token, tenant_id)
        try:
            self.clean_secrets(str(self.scheduler.token()), limit=CLEAN_NOW)
        except TokenRejected:
            self.scheduler.invalidate()
        except (SignInError, RepositoryError) as exc:
            logger.warning("instagram disconnect: the tokens wait to be deleted (%s)", exc.__class__.__name__)
        logger.info("instagram disconnected")
        return self.status(token, tenant_id)

    # ------------------------------------------------------------------------------------------------------------- a person's reply
    def reply(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, text: str, key: uuid.UUID) -> dict[str, Any]:
        """`{reply_id, status: sent | failed | unknown | sending, failure}`. The database decides whether it may go, before anything is sent; the same `key` never sends twice."""
        words = text.strip()
        if not words or len(words.encode("utf-8")) > MAX_REPLY_BYTES:
            raise ApiError(422, "instagram_too_long", "An Instagram message holds 1,000 bytes: about 1,000 English letters, or about 330 Telugu or Hindi letters.")
        sched = self._worker()   # before the reply is begun: without our own sign-in its end could not be recorded
        begun = self.repo.reply_begin(token, tenant_id, lead_id, words, key)
        outcome = str(begun.get("outcome"))
        if outcome == "replayed":
            return {"reply_id": begun.get("reply_id"), "status": begun.get("status"), "failure": begun.get("failure")}
        if outcome == "not_found":
            raise not_found()
        if outcome != "ready":
            raise ApiError(*REPLY_REFUSALS.get(outcome, META_DOWN))
        reply_id = uuid.UUID(str(begun["reply_id"]))
        status, mid, failure = self._send(sched, tenant_id, str(begun["ig_id"]), str(begun["page_id"]), str(begun["to"]), str(begun["text"]))
        try:
            self.repo.reply_finish(sched, reply_id, status, mid, failure)
        except TokenRejected:
            self.scheduler.invalidate()
            logger.error("instagram reply: how it went was not recorded (sign-in refused)")
        except RepositoryError as exc:   # it then reads as "unknown" after two minutes, and Meta's echo settles it
            logger.error("instagram reply: how it went was not recorded (%s)", exc.__class__.__name__)
        logger.info("instagram reply: status=%s failure=%s", status, failure or "-")
        return {"reply_id": str(reply_id), "status": status, "failure": failure}

    def _send(self, sched: str, tenant_id: uuid.UUID, ig_id: str, page_id: str, to: str, text: str) -> tuple[str, str | None, str | None]:
        """(status, Meta's message id, why not). Whatever goes wrong AFTER the request may have left is "unknown", never "failed": a failed reply invites a second one."""
        try:
            page_token = self.secrets.page_token(tenant_id, page_id)
        except SecretStoreError:
            return "failed", None, "secret_store"
        if page_token is None:
            self._flag_quietly(sched, tenant_id, ig_id, "expired")
            return "failed", None, "no_token"
        try:
            return "sent", self.graph.send_text(page_token, to, text), None
        except MetaError as exc:
            logger.info("instagram reply: refused: reason=%s %s", exc.reason, exc.detail)
            if exc.reason == "unreachable":
                return "unknown", None, "unreachable"
            if exc.reason == "token":
                self._flag_quietly(sched, tenant_id, ig_id, "expired")
            return "failed", None, exc.reason
        except Exception as exc:  # noqa: BLE001 - only the class is logged
            logger.error("instagram reply: the send ended oddly (%s)", exc.__class__.__name__)
            return "unknown", None, "error"

    def _flag_quietly(self, sched: str, tenant_id: uuid.UUID, ig_id: str, problem: str) -> None:
        try:
            self.repo.flag(sched, tenant_id, ig_id, problem)
        except RepositoryError as exc:
            logger.warning("instagram: the problem was not recorded (%s)", exc.__class__.__name__)

    # ------------------------------------------------------------------------------------------------------------- messages in
    def receive(self, worker_token: str, payload: object) -> dict[str, int]:
        """Every message of a delivery is in the database BEFORE Meta is answered 200 (a RepositoryError makes Meta send it again; a message already kept is not kept twice). Names are asked afterwards."""
        events = events_of(payload)
        totals = {"events": len(events), "stored": 0, "duplicate": 0, "other": 0}
        unnamed: dict[tuple[str, str], tuple[str, str]] = {}
        for event in events:
            if event.what == "unsent":
                out = self.repo.unsent(worker_token, event.ig_id, event.mid)
            elif event.what == "echo":
                out = self.repo.echo(worker_token, event.ig_id, event.mid, event.other, event.kind, event.text, event.sent_at)
            else:
                out = self.repo.inbound(worker_token, event.ig_id, event.mid, event.other, event.kind, event.text, event.sent_at, event.kind == "text" and optout.is_optout(event.text))
                if out.get("outcome") == "stored" and out.get("need_name") and not out.get("optout"):
                    unnamed[(str(out.get("tenant_id")), str(out.get("lead_id")))] = (event.other, event.ig_id)
            word = str(out.get("outcome"))
            totals["stored" if word in ("stored", "matched", "deleted") else "duplicate" if word == "duplicate" else "other"] += 1
        logger.info("instagram webhook: events=%d stored=%d duplicate=%d other=%d", totals["events"], totals["stored"], totals["duplicate"], totals["other"])
        if unnamed:
            self.spawn(lambda: self._name(unnamed))
        return totals

    def _name(self, unnamed: dict[tuple[str, str], tuple[str, str]]) -> None:
        """The public name of a person who wrote for the first time. Best effort: without it the chat keeps its placeholder."""
        for (tenant, lead), (igsid, _ig_id) in unnamed.items():
            try:
                sched = str(self.scheduler.token())
                tenant_id = uuid.UUID(tenant)
                page_id = str(self.repo.connection(sched, tenant_id).get("page_id") or "")
                page_token = self.secrets.page_token(tenant_id, page_id) if page_id else None
                if page_token is None:
                    continue
                name, username = self.graph.profile(igsid, page_token)
                self.repo.person_name(sched, tenant_id, uuid.UUID(lead), name, username)
            except TokenRejected:
                self.scheduler.invalidate()
            except Exception as exc:  # noqa: BLE001 - only the class is logged
                logger.info("instagram: a name was not read (%s)", exc.__class__.__name__)

    # ------------------------------------------------------------------------------------------------------------- Meta's removal and data-deletion calls
    def removed(self, worker_token: str, who: str, when: str | None) -> None:
        self.repo.removed(worker_token, who, when)

    def delete_data(self, worker_token: str, who: str, when: str | None) -> None:
        self.repo.delete_data(worker_token, who, when)

    # ------------------------------------------------------------------------------------------------------------- the worker's pass
    def clean_secrets(self, worker_token: str, limit: int = 20) -> int:
        done = 0
        for item in self.repo.purges(worker_token, limit):
            tenant_id = uuid.UUID(str(item["tenant_id"]))
            token, signin = item.get("token") is True, item.get("signin") is True
            try:
                if token:
                    self.secrets.delete_page(tenant_id)
                if signin:
                    self.secrets.delete_signin(tenant_id)
            except SecretStoreError as exc:
                logger.warning("instagram: a token waits to be deleted (%s)", exc.__class__.__name__)
                continue
            self.repo.purged(worker_token, tenant_id, token, signin, item.get("signin_at"))
            done += 1
        return done

    def check_health(self, worker_token: str) -> None:
        """Once a day for each connected account: does the token work, and is the app still sent its messages? A missing subscription is made again; what only a person can put right goes to
        "needs attention"; a passing trouble changes nothing."""
        for item in self.repo.checks_due(worker_token, CHECKS_PER_TICK):
            tenant_id, ig_id, page_id = uuid.UUID(str(item["tenant_id"])), str(item["ig_id"]), str(item["page_id"])
            if not self.allows(tenant_id):
                continue
            try:
                page_token = self.secrets.page_token(tenant_id, page_id)
                if page_token is None:
                    self.repo.flag(worker_token, tenant_id, ig_id, "expired")
                    continue
                if not self.graph.is_subscribed(page_id, page_token, MESSAGES_FIELD):
                    self.graph.subscribe(page_id, page_token, self._fields(worker_token, tenant_id, page_id))
            except SecretStoreError:
                continue
            except MetaError as exc:
                logger.info("instagram check: reason=%s %s", exc.reason, exc.detail)
                if exc.reason in ("token", "permission"):
                    self.repo.flag(worker_token, tenant_id, ig_id, "expired" if exc.reason == "token" else "permission_removed")
