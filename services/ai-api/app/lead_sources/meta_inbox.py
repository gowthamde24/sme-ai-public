"""Safe receiving for "Connect with Facebook" (docs/contracts/meta-lead-ads.md pieces 2 and 6).

  1. `leads_of` reads Meta's app-level Page webhook: every lead id of every Page in the delivery (Meta batches up to 1,000 updates), each with the ONE Page it belongs to.
  2. `store` hands the ids to the database, which routes them by Page id and keeps them. Only then is Meta answered 200; if they cannot be stored the answer is an error and Meta sends them again.
  3. `process_due` fetches each waiting lead with ITS Page's token (so Meta itself refuses a lead of any other Page) and stores it through the same arrival door as every other source. The API
     does this at once, off the event loop (`kick`), so a lead is as fast as before; the worker does it again for what failed.

No name, number, answer, token or wording is logged: closed words, counts and Meta's own numbers."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import re
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.lead_sources.meta import (
    FormCache,
    FormWords,
    LeadgenRef,
    MetaError,
    form_words_of,
    lead_with_consent,
)
from app.lead_sources.meta_graph import MetaLeadsApi
from app.lead_sources.meta_repository import MetaLeadsRepository
from app.lead_sources.meta_secrets import MetaLeadsSecrets
from app.tenancy.repository import TokenRejected
from app.workspace_secrets import SecretStoreError

logger = logging.getLogger("app.lead_sources.meta_inbox")

STORE_PART = 1000   # the database takes this many ids at a time
BATCH = 20   # waiting leads claimed at a time
MAX_ROUNDS = 100   # one pass of the API fetches at most this many batches before it leaves the rest to the next one
FORM_RETRIES = 2   # a ticked lead whose form could not be read for a passing reason is tried again this often before it is stored without the wording (and so without consent)
NO_TOKEN_TRIES = 2   # a claimed Page without a stored token is tried again this often (1 and 5 minutes) before the connection is said to need the owner
_PAGE_ID = re.compile(r"[0-9]{1,32}")
_META_ID = re.compile(r"[0-9]{1,30}")


def _digits(value: object, shape: re.Pattern[str]) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None
    text = str(value)
    return text if shape.fullmatch(text) else None


def leads_of(payload: object) -> list[dict[str, str | None]]:
    """[{page_id, leadgen_id, form_id}] of an app-level Page webhook ({"object": "page", "entry": [{"id": page, "changes": [{"field": "leadgen", "value": {...}}]}]}), each lead once.
    The Page is the entry's own; a change that names a different Page is left out (it could not be routed honestly). Nothing is cut off."""
    found: dict[tuple[str, str], dict[str, str | None]] = {}
    if not isinstance(payload, dict) or payload.get("object") != "page" or not isinstance(payload.get("entry"), list):
        return []
    for entry in payload["entry"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("changes"), list):
            continue
        entry_page = _digits(entry.get("id"), _PAGE_ID)
        for change in entry["changes"]:
            value = change.get("value") if isinstance(change, dict) and change.get("field") == "leadgen" else None
            if not isinstance(value, dict):
                continue
            named = _digits(value.get("page_id"), _PAGE_ID)
            if entry_page is None or (value.get("page_id") is not None and named != entry_page):
                continue
            lead = _digits(value.get("leadgen_id"), _META_ID)
            if lead is not None:
                found[(entry_page, lead)] = {"page_id": entry_page, "leadgen_id": lead, "form_id": _digits(value.get("form_id"), _META_ID)}
    return list(found.values())


@dataclass(frozen=True)
class Arrivals:
    """What the lead sources do with a fetched lead: `prepare` cleans the row (phone, Do-Not-Disturb, stop-list keys: LeadSourcesService.prepare); `arrived` runs the standing rules at once."""

    prepare: Callable[[list[dict[str, Any]]], Any]
    arrived: Callable[[], None]


def _thread(run: Callable[[], None]) -> None:
    threading.Thread(target=run, name="meta-leads", daemon=True).start()


_KEY = re.compile(r"[a-z][a-z0-9_]{0,39}")


def question_names(body: dict[str, Any]) -> str:
    """The names of the questions a lead answered, as the form calls them (`full_name`, `phone_number`, `what_is_your_budget`), at most 12, a name that is not a plain key shown as `other`. Never a value."""
    data = body.get("field_data") if isinstance(body, dict) else None
    keys: list[str] = []
    for item in data[:12] if isinstance(data, list) else []:
        name = str(item.get("name") or "").lower() if isinstance(item, dict) else ""
        keys.append(name if _KEY.fullmatch(name) else "other")
    return ",".join(keys) or "none"


class MetaLeadsInbox:
    def __init__(self, repo: MetaLeadsRepository, graph: MetaLeadsApi, secrets: MetaLeadsSecrets, arrivals: Arrivals, *, allows: Callable[[uuid.UUID], bool] = lambda tenant: True) -> None:
        self.allows = allows   # META_CONNECT_TENANTS: a workspace taken off the list has no lead fetched (its waiting ids expire in the database after 7 days)
        self.repo = repo
        self.graph = graph
        self.secrets = secrets
        self.arrivals = arrivals
        self._forms: dict[str, FormCache] = {}   # one cache per Page: a form is only ever read with its own Page's token
        self._lock = threading.Lock()
        self._running = False
        self._again = False
        self.spawn: Callable[[Callable[[], None]], None] = _thread

    # ------------------------------------------------------------------------------------------------------------- storing
    def store(self, worker_token: str, payload: object) -> dict[str, int]:
        """Keeps every lead id of a delivery. Raises when any part cannot be kept (the webhook then answers an error and Meta sends the whole delivery again; what was kept is not kept twice)."""
        leads = leads_of(payload)
        totals = {"leads": len(leads), "stored": 0, "already": 0, "unrouted": 0}
        for start in range(0, len(leads), STORE_PART):
            out = self.repo.receive(worker_token, leads[start : start + STORE_PART])
            for key in ("stored", "already", "unrouted"):
                totals[key] += int(out.get(key) or 0)
        logger.info("meta webhook: leads=%d stored=%d already=%d unrouted=%d", totals["leads"], totals["stored"], totals["already"], totals["unrouted"])
        return totals

    # ------------------------------------------------------------------------------------------------------------- fetching
    def process_due(self, worker_token: str, limit: int = BATCH) -> dict[str, int]:
        """One batch of waiting leads. A failure of one never stops the others; a refused worker sign-in does (the caller signs in again)."""
        items = self.repo.claim(worker_token, limit)
        counts = {"claimed": len(items), "done": 0, "waiting": 0}
        for item in items:
            try:
                done = self._one(worker_token, item)
            except TokenRejected:
                raise
            except Exception as exc:   # noqa: BLE001 - the item stays held for five minutes and is then due again; only the class is logged
                logger.warning("meta lead: not processed (%s)", exc.__class__.__name__)
                done = False
            counts["done" if done else "waiting"] += 1
        return counts

    def _form_reader(self, page_id: str, page_token: str, transient: list[str]) -> Callable[[str], FormWords | None]:
        with self._lock:
            cache = self._forms.setdefault(page_id, FormCache())

        def read(form_id: str) -> FormWords | None:
            kept = cache.get(form_id)
            if kept is not None:
                return kept
            try:
                words = form_words_of(self.graph.form(form_id, page_token))
            except MetaError as exc:
                if exc.reason in ("unreachable", "rate"):
                    transient.append(exc.reason)
                logger.warning("meta: the wording of a lead form could not be read: reason=%s %s", exc.reason, exc.detail)
                return None
            cache.put(form_id, words)
            return words

        return read

    def _one(self, worker: str, item: dict[str, Any]) -> bool:
        """True when the lead is finished with (stored, or it never can be); False when it waits for another try."""
        item_id, tenant_id = uuid.UUID(str(item["id"])), uuid.UUID(str(item["tenant_id"]))
        page_id, leadgen_id = str(item["page_id"]), str(item["leadgen_id"])
        form_id = str(item.get("form_id") or "") or None
        numbers = {"fields": {"lead_id": re.sub(r"[^0-9]", "", leadgen_id)[:24]}}   # Meta's own object number, never masked like a phone number
        if not self.allows(tenant_id):   # nothing about the person is read from Meta, so no rule can call or message them
            self.repo.defer(worker, item_id, "workspace_off", 3600)
            return False
        try:
            page_token = self.secrets.page_token(tenant_id, page_id)
        except SecretStoreError:
            self.repo.defer(worker, item_id, "secret_store", 300)
            return False
        if page_token is None:
            # a Page is claimed a moment BEFORE its token is saved: a lead that arrives in that moment must not call a good connection broken. Only after two more tries is the owner asked
            if int(item.get("attempts") or 0) < NO_TOKEN_TRIES:
                self.repo.fail(worker, item_id, "no_token", False)
            else:
                self.repo.flag(worker, tenant_id, page_id, "token")
                self.repo.defer(worker, item_id, "no_token", 3600)
            return False
        try:
            body = self.graph.lead(leadgen_id, page_token)
        except MetaError as exc:
            logger.warning("meta: a lead could not be fetched: reason=%s %s", exc.reason, exc.detail, extra=numbers)
            if exc.reason in ("token", "permission"):   # the connection itself needs the owner: the lead waits, and no try is counted
                self.repo.flag(worker, tenant_id, page_id, exc.reason)
                self.repo.defer(worker, item_id, exc.reason, 3600)
            elif exc.reason == "rate":
                self.repo.defer(worker, item_id, "rate", 300)
            else:
                self.repo.fail(worker, item_id, "unreachable" if exc.reason == "unreachable" else "refused", False)
            return False
        transient: list[str] = []
        try:
            row = lead_with_consent(body, LeadgenRef(leadgen_id, page_id, form_id), self._form_reader(page_id, page_token, transient))
        except MetaError:
            logger.info("meta: a lead had no phone and no e-mail: question names=%s", question_names(body), extra=numbers)   # the form's question KEYS (full_name, email ...), never an answer
            self.repo.fail(worker, item_id, "no_contact", True)
            return True
        consent = row.pop("_consent", None)
        if isinstance(consent, dict):
            if transient and consent.get("ticked") is True and int(item.get("attempts") or 0) < FORM_RETRIES:
                self.repo.fail(worker, item_id, "form_unread", False)   # the person ticked a box: worth another minute to know what it said
                return False
            row["consent"] = consent   # the evidence travels with the row: the database stores it with the lead in the same transaction
        row["external_id"] = leadgen_id
        prepared = self.arrivals.prepare([row])
        if not prepared.rows:
            self.repo.fail(worker, item_id, "invalid", True)
            return True
        out = self.repo.apply(worker, item_id, prepared.rows[0])
        status = str(out.get("status"))
        if status != "received":
            return status in ("gone", "failed")
        counts = out.get("counts") if isinstance(out.get("counts"), dict) else {}
        logger.info("meta: lead stored", extra=numbers)
        if not out.get("late") and (int((counts or {}).get("ready") or 0) > 0 or int(out.get("again") or 0) > 0):
            self.arrivals.arrived()   # speed to lead: the standing rules run now, not at the worker's next minute
        return True

    # ------------------------------------------------------------------------------------------------------------- at once, off the request
    def kick(self, sign_in: Callable[[], str], invalidate: Callable[[], None]) -> None:
        """Fetches what is waiting now, in a thread of its own: the webhook is already answered. One such pass at a time in a process; a delivery during it makes it look once more."""
        with self._lock:
            if self._running:
                self._again = True
                return
            self._running = True
        self.spawn(lambda: self._drain(sign_in, invalidate))

    def _drain(self, sign_in: Callable[[], str], invalidate: Callable[[], None]) -> None:
        while True:
            try:
                for _ in range(MAX_ROUNDS):
                    if self.process_due(sign_in())["claimed"] < BATCH:
                        break
            except TokenRejected:
                invalidate()
            except Exception as exc:   # noqa: BLE001 - the worker's tick fetches what is left
                logger.warning("meta leads: the pass at arrival failed (%s)", exc.__class__.__name__)
            with self._lock:
                if not self._again:
                    self._running = False
                    return
                self._again = False
