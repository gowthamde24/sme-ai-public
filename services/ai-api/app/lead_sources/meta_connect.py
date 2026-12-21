"""What "Connect with Facebook" does (docs/contracts/meta-lead-ads.md pieces 5 and 7): start, the callback Facebook sends the browser to, the Page list, the Page choice, disconnect. Built only when
META_LEADS_CONNECT is on (wiring.build_meta_leads). Facebook's tokens leave this module only to the secret store (meta_secrets.py) and to Meta (meta_graph.py).

Two rules everything here keeps:
  * a business gets a Page only after Meta itself listed that Page for the person who just signed in, and the database tie is the server's own step (the registered worker account);
  * a connection missing any required permission keeps NOTHING."""

# ruff: noqa: E501

from __future__ import annotations

import base64
import dataclasses
import hashlib
import hmac
import json
import logging
import re
import secrets
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol, TypeVar

from app.errors import ApiError, not_found
from app.google_calendar.state import StateSigner
from app.lead_sources import meta_gate
from app.lead_sources.instagram_connect import InstagramService
from app.lead_sources.meta import MetaError, signature_ok
from app.lead_sources.meta_graph import (
    ADVERTISE_TASK,
    LEADGEN_FIELD,
    MESSAGES_FIELD,
    REQUIRED_PERMISSIONS,
    MetaLeadsApi,
    MetaPageAccess,
    TokenInfo,
)
from app.lead_sources.meta_inbox import BATCH, Arrivals, MetaLeadsInbox
from app.lead_sources.meta_repository import MetaLeadsRepository, MetaLinkStateError
from app.lead_sources.meta_secrets import MetaLeadsSecrets
from app.scheduler.session import SignInError
from app.tenancy.repository import Forbidden, RepositoryError, TokenRejected
from app.workspace_secrets import SecretStoreError

logger = logging.getLogger("app.lead_sources.meta_connect")

# Facebook sends the browser back to a WEB page, which finishes through the API with the signed-in person's own session (1 Dec 2026): only who started a sign-in can finish it, so a sign-in link sent to somebody else gives
# the sender nothing of theirs
RETURN_PATH = "/integrations/meta-leads/return"
DATA_DELETION_PATH = "/v1/webhooks/meta-leads/data-deletion"
SWEEP_PATH = "/v1/integrations/meta-leads/sweep"   # the worker asks the API to delete what must go
WORKER_ROUNDS = 3   # batches of leads one tick fetches
CHECKS_PER_TICK = 5   # connected Pages one tick looks at (each once a day)
CLEAN_NOW = 100   # tokens deleted in the request that cut a connection
MAX_BY_ID = 25   # granted Pages that me/accounts did not list, read one by one
FETCH_FORMS = 25   # "fetch recent leads": at most this many of the Page's forms,
FETCH_PER_FORM = 50   # this many leads asked of each,
FETCH_TOTAL = 50   # and this many handed on in one press (the newest)
PRESS_SLACK = timedelta(seconds=5)   # the API's clock against the database's: a press is counted from a little before it
SETTLE_S = 2.0     # after a press, wait up to this long for the worker's first pass so the answer already says what became of the leads (3 Dec 2026)
_SKIP_TEXT = {"no_contact": "the form answers had no phone number or e-mail", "invalid": "the phone number or e-mail could not be read", "other": "Meta did not give the lead; try again"}


def outcome_view(raw: dict[str, Any]) -> dict[str, Any]:
    """What became of the queued leads, with a closed `summary` word and one plain sentence (3 Dec 2026: a '1 new' that ended as a drop was shown as a success). `raw` is the database's numbers."""
    skipped_raw = raw.get("skipped")
    skipped_in: dict[str, Any] = skipped_raw if isinstance(skipped_raw, dict) else {}
    skipped = {key: int(skipped_in.get(key) or 0) for key in ("no_contact", "invalid", "other")}
    queued, pending, stored = int(raw.get("queued") or 0), int(raw.get("pending") or 0), int(raw.get("stored") or 0)
    lost = sum(skipped.values())
    reason = max(skipped, key=lambda key: skipped[key]) if lost else None
    if queued == 0:
        summary, plain = "nothing", "No new lead since the connection."
    elif pending > 0:
        summary, plain = "waiting", f"{queued} found, being read now."
    elif lost == 0:
        summary, plain = "all_stored", f"{stored} lead{'s' if stored != 1 else ''} added."
    else:
        summary = "none_stored" if stored == 0 else "some_stored"
        plain = f"{queued} found, {stored} added; {lost} skipped: {_SKIP_TEXT[reason or 'other']}."
    return {"queued": queued, "pending": pending, "stored": stored, "skipped": skipped, "summary": summary, "reason": reason, "plain": plain}
NO_LEAD_ACCESS = "NO_LEAD_ACCESS"   # a Page read by id whose lead forms Meta refuses: listed, never chosen
_DELETION_CODE = re.compile(r"[0-9a-f]{32}")
T = TypeVar("T")
_PAGE_ID = re.compile(r"[0-9]{1,32}")

# the refusals of the Page list and the Page choice: (status, code, message)
SIGNIN_EXPIRED = (409, "meta_signin_expired", "The Facebook sign-in has run out. Press Continue with Facebook again.")
PAGE_UNAVAILABLE = (409, "meta_page_unavailable", "Facebook did not share that Page with us. Connect again and choose it on Facebook.")
NO_ADVERTISE = (409, "meta_page_no_advertise", "You cannot advertise on that Page, so its leads cannot be read. Ask a Page admin for advertiser access.")
PAGE_TAKEN = (409, "meta_page_taken", "That Page is connected to another business. It must be disconnected there first.")
DISCONNECT_FIRST = (409, "meta_disconnect_first", "Disconnect the Page you have connected before you choose another one.")
PERMISSION_MISSING = (409, "meta_permission_missing", "Facebook did not give a permission we need. Connect again and allow every permission.")
SOURCE_LIMIT = (409, "meta_source_limit", "This workspace has too many lead sources to add another one.")
TRY_LATER = (429, "meta_try_later", "Too many connection attempts. Try again in a few minutes.")
META_DOWN = (502, "meta_unavailable", "Facebook did not answer. Try again in a moment.")
SECRETS_DOWN = (503, "meta_secret_unavailable", "The connection's key store did not answer. Try again in a moment.")
NOT_CONNECTED = (409, "not_connected", "Connect with Facebook first.")
RECEIVING_DOWN = (503, "meta_receiving_unavailable", "Not available right now.")


class TokenSource(Protocol):
    def token(self) -> str: ...
    def invalidate(self) -> None: ...


def _instant(value: object) -> datetime | None:
    """A time as the database or Meta writes it (an offset with or without the colon); None for anything else or one without an offset."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def _unbase64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def signed_request_of(signed_request: str, app_secret: str) -> dict[str, Any] | None:
    """Meta's `signed_request` (`<base64url HMAC-SHA256>.<base64url JSON>`, signed over the second part as sent, with the app secret): the payload, or None for anything else."""
    if len(signed_request) > 4000 or signed_request.count(".") != 1:
        return None
    signature, body = signed_request.split(".")
    try:
        given = _unbase64(signature)
        if not hmac.compare_digest(given, hmac.new(app_secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()):
            return None
        payload = json.loads(_unbase64(body))
    except (ValueError, UnicodeError):
        return None
    if not isinstance(payload, dict) or str(payload.get("algorithm") or "").upper() != "HMAC-SHA256":
        return None
    return payload


def user_hash(app_scoped_user_id: str) -> str:
    """Meta's app-scoped id of the person who signed in, as it is kept: a SHA-256 (enough to find the connection when Meta names the person again)."""
    return hashlib.sha256(f"meta-leads-user|{app_scoped_user_id}".encode()).hexdigest()


class MetaLeadsService:
    def __init__(self, repo: MetaLeadsRepository, graph: MetaLeadsApi, secrets: MetaLeadsSecrets, scheduler: TokenSource, *, app_id: str, app_secret: str,
                 verify_token: str | None = None, public_base_url: str = "", web_base_url: str = "",
                 allowed: frozenset[uuid.UUID] | None = frozenset(), sweeper: Callable[[str], None] | None = None) -> None:
        self.allowed = allowed   # META_CONNECT_TENANTS (meta_gate.py): empty = nobody, None = every workspace
        self.sweeper = sweeper   # the WORKER only: asks the API to delete what must go (the worker may read the secret store and not delete from it)
        self.repo = repo
        self.graph = graph
        self.secrets = secrets
        self.scheduler = scheduler
        self.app_id = app_id
        self.app_secret = app_secret
        self.verify_token = verify_token
        self.signer = StateSigner(f"meta-leads|{app_secret}".encode())   # the same signed, ten-minute, one-time state as the calendar's, under a key of its own
        self.base = public_base_url.rstrip("/")
        self.redirect_uri = web_base_url.rstrip("/") + RETURN_PATH
        self.inbox: MetaLeadsInbox | None = None
        self.instagram: InstagramService | None = None   # "Connect Instagram" (INSTAGRAM_CONNECT); None while off, and then nothing here asks the database about it

    def allows(self, tenant_id: uuid.UUID) -> bool:
        return meta_gate.allows(self.allowed, tenant_id)

    def holds(self, token: str, tenant_id: uuid.UUID) -> bool:
        """Does this workspace hold a Page or a sign-in? Asked with the person's own token (Owner or Admin: the database checks)."""
        status = self.repo.status(token, tenant_id)
        return bool(status.get("page_id") or status.get("signin"))

    def bind(self, arrivals: Arrivals) -> MetaLeadsService:
        """Connect receiving to the lead sources (how a row is cleaned, what runs when it has arrived)."""
        self.inbox = MetaLeadsInbox(self.repo, self.graph, self.secrets, arrivals, allows=self.allows)
        return self

    def __repr__(self) -> str:
        return "MetaLeadsService(<configured>)"

    # ------------------------------------------------------------------------------------------------------------- start and the callback
    def connect(self, token: str, tenant_id: uuid.UUID, consent_text_version: str | None) -> dict[str, Any]:
        try:
            started = self.repo.connect_start(token, tenant_id, consent_text_version)   # Owner or Admin (and their second factor): the database checks
        except MetaLinkStateError:
            raise ApiError(*TRY_LATER, headers={"Retry-After": "600"}) from None
        state = self.signer.sign(tenant_id, uuid.UUID(str(started["member_id"])), uuid.UUID(str(started["nonce"])))
        return {"authorize_url": self.graph.authorize_url(state=state, redirect_uri=self.redirect_uri)}

    def finish(self, user_id: uuid.UUID, code: str | None, state: str | None, error: str | None) -> tuple[uuid.UUID | None, str]:
        """(the business, a closed word: connected, denied, missing_permission, expired, error). The business is None whenever the caller may not learn it."""
        parsed = self.signer.verify(state or "")
        if parsed is None:
            return None, "expired"   # not ours, changed, or older than ten minutes: one answer, and no business is named
        if parsed.member_id != user_id:   # somebody else's sign-in: the code is not touched and the state stays unused
            logger.warning("meta connect: a sign-in was brought back by another person than who started it: refused")
            return None, "error"
        if not self.allows(parsed.tenant_id):   # a workspace taken off the list since it started: nothing is touched
            return None, "error"
        sched = self.scheduler.token()
        try:
            self.repo.state_use(sched, parsed.nonce, parsed.tenant_id, parsed.member_id)
        except MetaLinkStateError:
            return parsed.tenant_id, "expired"
        except Forbidden:
            return parsed.tenant_id, "error"   # the person is no longer an Owner or Admin of this business
        if error or not code:
            return parsed.tenant_id, "denied"
        return parsed.tenant_id, self._signed_in(sched, parsed.tenant_id, parsed.member_id, parsed.nonce, code)

    def _signed_in(self, sched: str, tenant_id: uuid.UUID, member_id: uuid.UUID, nonce: uuid.UUID, code: str) -> str:
        try:
            user_token = self.graph.long_lived_token(self.graph.exchange_code(code, self.redirect_uri))
            info = self.graph.inspect_token(user_token)
            if not info.valid or info.app_id != self.app_id or not info.user_id:
                logger.warning("meta connect: the token was not one of our app's")
                return "error"
            if not set(REQUIRED_PERMISSIONS) <= info.scopes:
                logger.info("meta connect: %d required permissions were not given", len(set(REQUIRED_PERMISSIONS) - info.scopes))
                return "missing_permission"
            pages = self._shared_pages(user_token, info)
        except MetaError as exc:
            logger.info("meta connect: refused: reason=%s %s", exc.reason, exc.detail)
            return "missing_permission" if exc.reason == "permission" else "error"
        try:
            held = self.repo.connection(sched, tenant_id).get("page_id")
            if held:   # connecting again: the Page this business holds must be among the Pages just shared, or nothing is kept
                page = next((p for p in pages if p.id == held and p.can_advertise), None)
                if page is None:
                    return "missing_permission"
                record = lambda: self.repo.authorized(sched, tenant_id, member_id, user_hash(info.user_id), nonce)  # noqa: E731
                return "connected" if self._attach(sched, tenant_id, member_id, page, record) == "claimed" else "error"
            # the sign-in is recorded FIRST: whatever happens next, the worker knows there is a token to delete within the hour
            self.repo.authorized(sched, tenant_id, member_id, user_hash(info.user_id), nonce)
            try:
                self.secrets.put_signin(tenant_id, user_token, user_hash(info.user_id), member_id)
            except SecretStoreError:
                self._purge_signin(sched, tenant_id)   # no token was kept: the card must not offer a Page list
                raise
        except MetaError as exc:
            logger.info("meta connect: the Page could not be subscribed: reason=%s %s", exc.reason, exc.detail)
            return "missing_permission" if exc.reason == "permission" else "error"
        except (MetaLinkStateError, SecretStoreError) as exc:
            logger.warning("meta connect: not stored (%s)", exc.__class__.__name__)
            return "error"
        logger.info("meta connect: signed in, pages=%d", len(pages))
        return "connected"

    def _shared_pages(self, user_token: str, info: TokenInfo) -> list[MetaPageAccess]:
        """The Pages of this sign-in: what me/accounts lists, and every Page the person granted that it leaves out, read by its id. `info` is debug_token's answer for THIS token, already checked to be
        our app's, valid, a person's and with every required permission. An id comes from there and nowhere else (1 Dec 2026: a sign-in with one Page ticked listed none; reports from other developers
        say Pages held in a business portfolio can be missing from me/accounts). A Page read by id comes without the person's tasks, so it counts as one they may advertise on only when Meta lets its
        token read the Page's lead forms. Anything that goes wrong is raised: never part of a list."""
        listed = self.graph.pages(user_token)
        missing = sorted(info.page_ids - {p.id for p in listed})[:MAX_BY_ID]
        found: list[MetaPageAccess] = []
        for page_id in missing:
            page = self.graph.page_by_id(page_id, user_token)
            if page is not None and page.id == page_id:
                advertises = self.graph.lead_forms_readable(page.id, page.token)
                found.append(dataclasses.replace(page, tasks=frozenset({ADVERTISE_TASK if advertises else NO_LEAD_ACCESS})))
        logger.info("meta connect: pages listed=%d granted=%d read_by_id=%d may_read_leads=%d token_type=%s", len(listed), len(info.page_ids), len(found), sum(p.can_advertise for p in found), info.kind or "-")
        return listed + found

    def _attach(self, sched: str, tenant_id: uuid.UUID, member_id: uuid.UUID, page: MetaPageAccess, once_subscribed: Callable[[], object] | None = None) -> str:
        """Subscribe the Page, tie it to the business, store its token. The database's answer word. Nothing is changed when Meta refuses the subscription; a subscription of a Page that
        turns out to be another business's changes nothing for them (it is the same app's) and is left alone."""
        # Meta replaces the Page's field list: when this business's Instagram messages come through the same Page, they stay in it
        shared = self.instagram is not None and self.instagram.uses_page(sched, tenant_id, page.id)
        self.graph.subscribe(page.id, page.token, (LEADGEN_FIELD, MESSAGES_FIELD) if shared else (LEADGEN_FIELD,))
        if once_subscribed is not None:
            once_subscribed()
        result = self.repo.claim_page(sched, tenant_id, member_id, page.id, page.name)
        if result != "claimed":
            return result
        try:
            self.secrets.put_page(tenant_id, page.id, page.token)
        except SecretStoreError:
            self.repo.flag(sched, tenant_id, page.id, "token")   # held but without a token: the card says to connect again
            raise
        self._purge_signin(sched, tenant_id)
        logger.info("meta connect: a Page is connected")
        return result

    def _purge_signin(self, sched: str, tenant_id: uuid.UUID) -> None:
        """The sign-in token is deleted as soon as it has done its work. Best effort: the worker tries again until the database hears it is gone."""
        try:
            signin_at = self.repo.connection(sched, tenant_id).get("signin_at")
            self.secrets.delete_signin(tenant_id)
            self.repo.purged(sched, tenant_id, False, True, signin_at)
        except (SecretStoreError, RepositoryError) as exc:
            logger.warning("meta connect: the sign-in token waits to be deleted (%s)", exc.__class__.__name__)

    # ------------------------------------------------------------------------------------------------------------- the Page list and the choice
    def _signin_pages(self, tenant_id: uuid.UUID, member_id: uuid.UUID) -> list[MetaPageAccess] | None:
        """The Pages of the sign-in in flight, or None when its token is gone or it is not THIS member's: one Owner or Admin never lists or chooses from another's Facebook sign-in (1 Dec 2026)."""
        try:
            user_token = self.secrets.signin_token(tenant_id)
            who = self.secrets.signin_who(tenant_id)
            signer = self.secrets.signin_by(tenant_id)
        except SecretStoreError:
            raise ApiError(*SECRETS_DOWN) from None
        if user_token is None or signer != str(member_id):
            return None
        try:
            if who is not None:
                info = self.graph.inspect_token(user_token)
                # Pages are read by id only for a token that is still valid, our app's, and the SAME person's as the one kept with it
                if info.valid and info.app_id == self.app_id and info.user_id and hmac.compare_digest(user_hash(info.user_id), who) and set(REQUIRED_PERMISSIONS) <= info.scopes:
                    return self._shared_pages(user_token, info)
                logger.warning("meta connect: the kept sign-in token did not check out: only the listed Pages are offered")
            return self.graph.pages(user_token)
        except MetaError as exc:
            raise ApiError(*(SIGNIN_EXPIRED if exc.reason == "token" else PERMISSION_MISSING if exc.reason == "permission" else META_DOWN)) from None

    def pages(self, token: str, tenant_id: uuid.UUID, member_id: uuid.UUID) -> dict[str, Any]:
        """`{items: [{id, name, selected}]}`. While this member's own sign-in is fresh: the Pages it shared. Otherwise: the connected Page."""
        status = self.repo.status(token, tenant_id)   # Owner or Admin of THIS business, before any secret is read
        held = status.get("page_id")
        if status.get("signin"):
            pages = self._signin_pages(tenant_id, member_id)
            if pages is not None:
                return {"items": [{"id": p.id, "name": p.name, "selected": p.id == held} for p in pages]}
        if held:
            return {"items": [{"id": held, "name": status.get("page_name") or held, "selected": True}]}
        raise ApiError(*(SIGNIN_EXPIRED if status.get("signin") else NOT_CONNECTED))

    def select(self, token: str, tenant_id: uuid.UUID, member_id: uuid.UUID, page_id: str) -> dict[str, Any]:
        if not _PAGE_ID.fullmatch(page_id):
            raise not_found()
        status = self.repo.status(token, tenant_id)
        held = status.get("page_id")
        if held and held != page_id:
            raise ApiError(*DISCONNECT_FIRST)
        if not status.get("signin"):
            if held == page_id and status.get("status") == "connected":
                return {"id": page_id, "name": status.get("page_name") or page_id, "selected": True}   # a second press
            raise ApiError(*SIGNIN_EXPIRED)
        pages = self._signin_pages(tenant_id, member_id)
        if pages is None:
            raise ApiError(*SIGNIN_EXPIRED)
        page = next((p for p in pages if p.id == page_id), None)
        if page is None:
            raise ApiError(*PAGE_UNAVAILABLE)
        if not page.can_advertise:
            raise ApiError(*NO_ADVERTISE)
        sched = self._worker()
        try:
            if not self.repo.page_free(sched, tenant_id, page.id):
                raise ApiError(*PAGE_TAKEN)
            result = self._attach(sched, tenant_id, member_id, page)
        except TokenRejected:   # OUR worker sign-in was refused, not the person's: they must not be signed out for it
            self.scheduler.invalidate()
            raise ApiError(*RECEIVING_DOWN) from None
        except MetaError as exc:
            logger.info("meta connect: the Page could not be subscribed: reason=%s %s", exc.reason, exc.detail)
            raise ApiError(*(SIGNIN_EXPIRED if exc.reason == "token" else PERMISSION_MISSING if exc.reason == "permission" else META_DOWN)) from None
        except MetaLinkStateError:
            raise ApiError(*SIGNIN_EXPIRED) from None
        except SecretStoreError:
            raise ApiError(*SECRETS_DOWN) from None
        if result != "claimed":
            raise ApiError(*{"taken": PAGE_TAKEN, "disconnect_first": DISCONNECT_FIRST, "limit": SOURCE_LIMIT}.get(result, META_DOWN))
        return {"id": page.id, "name": page.name, "selected": True}

    # ------------------------------------------------------------------------------------------------------------- fetch recent leads
    def forms(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """The connected Page's lead forms for the "Pick your form" step (connectors v2): `{forms: [{id, name, waiting}]}`. Only ids and the names the person gave the forms; no lead, answer or number is read. `waiting` is null (no per-form count is kept)."""
        status = self.repo.status(token, tenant_id)   # Owner or Admin of THIS business, before any secret is read
        page_id = str(status.get("page_id") or "")
        if status.get("status") != "connected" or not page_id:
            raise ApiError(*NOT_CONNECTED)
        try:
            page_token = self.secrets.page_token(tenant_id, page_id)
        except SecretStoreError:
            raise ApiError(*SECRETS_DOWN) from None
        if page_token is None:
            raise ApiError(*NOT_CONNECTED)
        try:
            found = self.graph.form_list(page_id, page_token, FETCH_FORMS)
        except MetaError as exc:
            logger.info("meta forms: refused: reason=%s %s", exc.reason, exc.detail)
            raise ApiError(*(NOT_CONNECTED if exc.reason == "token" else PERMISSION_MISSING if exc.reason == "permission" else TRY_LATER if exc.reason == "rate" else META_DOWN)) from None
        return {"forms": [{"id": form_id, "name": name, "waiting": None} for form_id, name in found]}

    def fetch_recent(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """The leads of the connected Page's forms made since the connection, through the SAME inbox as the webhook, for when Meta has not announced them. `{forms, found, added, already}`.
        No id comes from the caller. Only ids and creation times are read here; each lead is then fetched and stored like a webhook lead, except that the database never lets a fetched one start a
        call or a message (migration 20261231995100). Without that migration the database has no such function and nothing is stored."""
        pressed = datetime.now(UTC) - PRESS_SLACK   # what this press brings is counted from here (21 Dec 2026: "Added 2 leads" after one, the lead of an earlier press counted too)
        status = self.repo.status(token, tenant_id)   # Owner or Admin of THIS business, before any secret is read
        page_id, since = str(status.get("page_id") or ""), _instant(status.get("connected_at"))
        if status.get("status") != "connected" or not page_id or since is None:
            raise ApiError(*NOT_CONNECTED)
        if self.inbox is None:
            raise ApiError(*RECEIVING_DOWN)
        sched = self._worker()
        try:
            page_token = self.secrets.page_token(tenant_id, page_id)
        except SecretStoreError:
            raise ApiError(*SECRETS_DOWN) from None
        if page_token is None:
            raise ApiError(*NOT_CONNECTED)
        found: dict[str, tuple[datetime, str]] = {}   # lead id -> (made at, form id)
        try:
            forms = self.graph.form_ids(page_id, page_token, FETCH_FORMS)
            for form_id in forms:
                for lead_id, created in self.graph.form_lead_refs(form_id, page_token, int(since.timestamp()), FETCH_PER_FORM):
                    made = _instant(created)
                    if made is not None and made >= since:   # Meta's filter is not taken on trust
                        found[lead_id] = (made, form_id)
        except MetaError as exc:
            logger.info("meta fetch recent: refused: reason=%s %s", exc.reason, exc.detail)
            raise ApiError(*(NOT_CONNECTED if exc.reason == "token" else PERMISSION_MISSING if exc.reason == "permission" else TRY_LATER if exc.reason == "rate" else META_DOWN)) from None
        newest = sorted(found.items(), key=lambda item: item[1][0], reverse=True)[:FETCH_TOTAL]
        items: list[dict[str, str | None]] = [{"leadgen_id": lead_id, "form_id": form_id, "created_at": made.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S+00:00")} for lead_id, (made, form_id) in newest]
        out: dict[str, Any] = {"stored": 0, "already": 0}
        if items:
            try:
                out = self.repo.receive_fetched(sched, tenant_id, page_id, items)
            except TokenRejected:
                self.scheduler.invalidate()
                raise ApiError(*RECEIVING_DOWN) from None
            except MetaLinkStateError:
                raise ApiError(*NOT_CONNECTED) from None
            except RepositoryError as exc:
                logger.error("meta fetch recent: the leads could not be kept (%s)", exc.__class__.__name__)
                raise ApiError(*RECEIVING_DOWN) from None
        totals: dict[str, Any] = {"forms": len(forms), "found": len(items), "added": int(out.get("stored") or 0), "already": int(out.get("already") or 0)}
        logger.info("meta fetch recent: forms=%d found=%d added=%d already=%d", totals["forms"], totals["found"], totals["added"], totals["already"])
        if totals["added"]:
            self.inbox.kick(self.scheduler.token, self.scheduler.invalidate)
        totals["outcome"] = self._settled_outcome(token, tenant_id, wait=bool(totals["added"]), since=pressed)
        return totals

    def fetch_outcome(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any] | None:
        """What became of the leads of the latest press (within the last 24 hours): None when the database cannot say."""
        self.repo.status(token, tenant_id)   # Owner or Admin of THIS business first
        try:
            return outcome_view(self.repo.fetch_outcome(token, tenant_id))
        except RepositoryError:
            return None

    def _settled_outcome(self, token: str, tenant_id: uuid.UUID, *, wait: bool, since: datetime) -> dict[str, Any] | None:
        """The outcome of THIS press, after giving the worker's first pass a moment (up to SETTLE_S) when something was just queued."""
        end = time.monotonic() + SETTLE_S
        while True:
            try:
                try:
                    raw = self.repo.fetch_outcome_since(token, tenant_id, since)
                except RepositoryError:
                    raw = self.repo.fetch_outcome(token, tenant_id)   # a database before 20261231998610: the latest press, as before
                view = outcome_view(raw)
            except RepositoryError:
                return None   # without the migration the press still works and the answer has no outcome
            if not wait or view["pending"] == 0 or time.monotonic() >= end:
                return view
            time.sleep(0.4)

    # ------------------------------------------------------------------------------------------------------------- disconnect
    def disconnect(self, token: str, tenant_id: uuid.UUID) -> None:
        """The Page stops sending its leads, the connection is given up and both tokens are deleted. Leads already received stay. A second press changes nothing."""
        status = self.repo.status(token, tenant_id)   # Owner or Admin of THIS business, before anything is read
        page_id = status.get("page_id")
        if page_id:
            # unsubscribed WHILE this business still holds the Page, so it can never cut off a business that takes the Page next. Best effort: a Page nobody holds is ignored by the webhook
            try:
                page_token = self.secrets.page_token(tenant_id, str(page_id))
                if page_token is not None:
                    if self.instagram is not None and self.instagram.uses_page(self._worker(), tenant_id, str(page_id)):
                        self.graph.subscribe(str(page_id), page_token, (MESSAGES_FIELD,))   # the Page goes on sending this business's Instagram messages
                    else:
                        self.graph.unsubscribe(str(page_id), page_token)
            except MetaError as exc:
                logger.info("meta disconnect: the Page was not unsubscribed: reason=%s %s", exc.reason, exc.detail)
            except SecretStoreError as exc:
                logger.warning("meta disconnect: the token could not be read (%s)", exc.__class__.__name__)
            except (RepositoryError, ApiError) as exc:   # unsure whether Instagram uses the Page: it is left as it is
                logger.warning("meta disconnect: the Page subscription was left as it is (%s)", exc.__class__.__name__)
        self.repo.disconnect(token, tenant_id)
        try:
            self.clean_secrets(self.scheduler.token(), limit=CLEAN_NOW)
        except TokenRejected:
            self.scheduler.invalidate()
        except (SignInError, RepositoryError) as exc:   # disconnected all the same: the database remembers what to delete and the worker does it
            logger.warning("meta disconnect: the tokens wait to be deleted (%s)", exc.__class__.__name__)
        logger.info("meta disconnected")

    # ------------------------------------------------------------------------------------------------------------- Meta's removal and data-deletion calls
    def _signed(self, signed_request: str | None) -> tuple[str, str | None]:
        """(the person's hash, when the call was made) of Meta's `signed_request`, or 401."""
        payload = signed_request_of(signed_request or "", self.app_secret)
        user_id = str((payload or {}).get("user_id") or "")
        if payload is None or not user_id:
            raise ApiError(401, "unauthorized", "Not allowed.")
        issued = payload.get("issued_at")
        when = datetime.fromtimestamp(issued, UTC).isoformat() if isinstance(issued, int) and not isinstance(issued, bool) and 0 < issued < 4_000_000_000 else None
        return user_hash(user_id), when

    def _as_worker(self, run: Callable[[str], T]) -> T:
        try:
            return run(self._worker())
        except TokenRejected:
            self.scheduler.invalidate()
            raise ApiError(*RECEIVING_DOWN) from None
        except RepositoryError as exc:
            logger.error("meta callback: not recorded (%s)", exc.__class__.__name__)
            raise ApiError(*RECEIVING_DOWN) from None

    def _clean_after_call(self) -> None:
        try:
            self.clean_secrets(self._worker(), limit=CLEAN_NOW)
        except TokenRejected:
            self.scheduler.invalidate()
        except (ApiError, RepositoryError) as exc:
            logger.warning("meta callback: tokens wait to be deleted (%s)", exc.__class__.__name__)

    def deauthorize(self, signed_request: str | None) -> None:
        """The person removed our app on Facebook."""
        who, when = self._signed(signed_request)
        if self.instagram is not None:
            instagram = self.instagram
            self._as_worker(lambda worker: instagram.removed(worker, who, when))
        self._as_worker(lambda worker: self.repo.removed(worker, who, when))
        self._clean_after_call()
        logger.info("meta: the app was removed by a person")

    def delete_data(self, signed_request: str | None) -> dict[str, str]:
        """Meta's data-deletion request: `{url, confirmation_code}`, the shape Meta asks for. The address shows how far the deletion is."""
        who, when = self._signed(signed_request)
        code = secrets.token_hex(16)
        if self.instagram is not None:   # before the request is recorded: an answer with a code means both are done
            instagram = self.instagram
            self._as_worker(lambda worker: instagram.delete_data(worker, who, when))
        self._as_worker(lambda worker: self.repo.delete_data(worker, who, code, when))
        self._clean_after_call()
        logger.info("meta: a data deletion was asked for")
        return {"url": f"{self.base}{DATA_DELETION_PATH}/{code}", "confirmation_code": code}

    def deletion_status(self, code: str) -> dict[str, Any]:
        if not _DELETION_CODE.fullmatch(code):
            raise not_found()
        found = self._as_worker(lambda worker: self.repo.deletion_status(worker, code))
        if not found.get("found"):
            raise not_found()
        return {"confirmation_code": code, "status": "completed" if found.get("completed") else "in_progress", "requested_at": found.get("requested_at")}

    # ------------------------------------------------------------------------------------------------------------- is it still working?
    def check_health(self, worker_token: str) -> None:
        """Once a day for each connected Page: is our app still sent its leads, and does the token still work? What is wrong goes to "needs attention"; a passing trouble changes nothing."""
        for item in self.repo.checks_due(worker_token, CHECKS_PER_TICK):
            tenant_id, page_id = uuid.UUID(str(item["tenant_id"])), str(item["page_id"])
            if not self.allows(tenant_id):
                continue
            try:
                page_token = self.secrets.page_token(tenant_id, page_id)
                problem = "token" if page_token is None else None if self.graph.is_subscribed(page_id, page_token) else "subscription"
            except SecretStoreError:
                continue
            except MetaError as exc:
                logger.info("meta check: reason=%s %s", exc.reason, exc.detail)
                problem = exc.reason if exc.reason in ("token", "permission") else None
            if problem is not None:
                self.repo.flag(worker_token, tenant_id, page_id, problem)

    # ------------------------------------------------------------------------------------------------------------- the worker's pass
    def run(self, worker_token: str) -> None:
        """Every tick: leads that are due are fetched (first tries that failed, retries), tokens that must be forgotten are deleted from the secret store, and a few connected Pages are checked."""
        if self.inbox is not None:
            for _ in range(WORKER_ROUNDS):
                if self.inbox.process_due(worker_token)["claimed"] < BATCH:
                    break
        if self.sweeper is not None:
            self.sweeper(worker_token)
        else:
            self.clean_secrets(worker_token)
        self.check_health(worker_token)
        if self.instagram is not None:
            self.instagram.check_health(worker_token)

    def sweep_for(self, token: str) -> int:
        """The API's side of the worker's request: delete what the DATABASE says must go. The database tells only the registered worker account (any other sign-in is refused there, before
        anything is read or deleted)."""
        return self.clean_secrets(token, limit=CLEAN_NOW)

    def clean_secrets(self, worker_token: str, limit: int = 20) -> int:
        """Deletes what the database says must go (a finished or expired sign-in, a removed Page token), then says so. What cannot be deleted now is asked again next time. How many are done."""
        done = self.instagram.clean_secrets(worker_token, limit) if self.instagram is not None else 0
        for item in self.repo.purges(worker_token, limit):
            tenant_id = uuid.UUID(str(item["tenant_id"]))
            token, signin = item.get("token") is True, item.get("signin") is True
            try:
                if token:
                    self.secrets.delete_page(tenant_id)
                if signin:
                    self.secrets.delete_signin(tenant_id)
            except SecretStoreError as exc:
                logger.warning("meta: a token waits to be deleted (%s)", exc.__class__.__name__)
                continue
            self.repo.purged(worker_token, tenant_id, token, signin, item.get("signin_at"))
            done += 1
        return done

    # ------------------------------------------------------------------------------------------------------------- the app-level webhook
    def verify(self, mode: str | None, verify_token: str | None, challenge: str | None) -> str:
        """Meta's handshake when the webhook is saved in the app dashboard."""
        if mode != "subscribe" or not self.verify_token or not verify_token or not hmac.compare_digest(verify_token.encode(), self.verify_token.encode()):
            raise ApiError(403, "forbidden", "Not allowed.")
        return (challenge or "")[:200]

    def _worker(self) -> str:
        try:
            return self.scheduler.token()
        except SignInError:
            raise ApiError(*RECEIVING_DOWN) from None

    def receive(self, raw: bytes, signature: str | None, payload: object) -> None:
        """A signed delivery: the ids are kept, THEN Meta is answered; the leads are fetched at once in a thread. Anything that stops the ids being kept answers an error, so Meta sends them again."""
        if not signature_ok(self.app_secret, raw, signature):
            raise ApiError(401, "unauthorized", "Not allowed.")
        if isinstance(payload, dict) and payload.get("object") == "instagram":
            if self.instagram is not None:   # off: answered and dropped, so Meta does not send it again
                self._receive_instagram(self.instagram, payload)
            return
        if self.inbox is None:
            raise ApiError(*RECEIVING_DOWN)
        try:
            totals = self.inbox.store(self._worker(), payload)
        except TokenRejected:
            self.scheduler.invalidate()
            raise ApiError(*RECEIVING_DOWN) from None
        except RepositoryError as exc:
            logger.error("meta webhook: the delivery could not be kept (%s)", exc.__class__.__name__)
            raise ApiError(*RECEIVING_DOWN) from None
        if totals["stored"] or totals["already"]:
            self.inbox.kick(self.scheduler.token, self.scheduler.invalidate)

    def _receive_instagram(self, instagram: InstagramService, payload: object) -> None:
        try:
            instagram.receive(self._worker(), payload)
        except TokenRejected:
            self.scheduler.invalidate()
            raise ApiError(*RECEIVING_DOWN) from None
        except RepositoryError as exc:
            logger.error("instagram webhook: the delivery could not be kept (%s)", exc.__class__.__name__)
            raise ApiError(*RECEIVING_DOWN) from None
