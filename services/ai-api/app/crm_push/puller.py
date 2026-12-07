"""The worker's pass that brings new leads in from a business's CRM ('Also bring new leads from Zoho'; migration 20261231997840). One read per switched-on connection when it is due, then ONE database call that
stores them (the loop rule, the intake and the cursor are in that call). The leads arrive with no consent and no proof of enquiry: nothing here can make anyone callable. A failure of one connection never stops the
others; the reason is a closed word."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from app.crm_push.adapters.base import Adapter, Outcome, PullPage
from app.crm_push.pull_repository import CrmPullRepository
from app.crm_push.service import read_creds, save_rotated
from app.crm_push.transport import GuardedHttp, Http
from app.suppression.keys import KeyRing
from app.tenancy.repository import TokenRejected
from app.workspace_secrets import SecretStore

logger = logging.getLogger("app.crm_push.puller")

PAGES_PER_TICK = 3
DB_WORDS = frozenset({"auth", "rejected", "not_found", "rate_limited", "server", "timeout", "refused", "tls", "redirect", "blocked", "bad_answer", "config", "no_secret"})


class CrmPullRunner:
    def __init__(self, repo: CrmPullRepository, store: SecretStore, adapters: dict[str, Adapter], http: Http | None = None, *, ring: KeyRing | None = None) -> None:
        self._repo, self._store, self._adapters = repo, store, adapters
        self._ring = ring   # the do-not-contact keys of every person brought in (migration 997875): without them nothing is read
        self._http: Http = http or GuardedHttp()

    def __repr__(self) -> str:
        return "CrmPullRunner(<store>)"

    def run(self, token: str) -> int:
        """One pass. Returns how many connections were read. A refused token is raised (the worker signs in again); anything else is logged by class name."""
        due = self._repo.pull_due(token, 10)
        read = 0
        for row in due:
            try:
                self._one(token, row)
                read += 1
            except TokenRejected:
                raise
            except Exception as exc:   # noqa: BLE001 - one connection never stops the others; its time is not moved, so it is tried again after the wait
                logger.error("crm pull crashed: %s", exc.__class__.__name__)
        return read

    def _keyed(self, row: dict[str, Any]) -> dict[str, Any]:
        """The row with the person's keys, so the database stores nothing for a listed number and keys everyone else."""
        assert self._ring is not None  # noqa: S101 - _one refused otherwise
        keys, also = self._ring.keys_of(row.get("email"), row.get("phone"))
        return {**row, "keys": keys, "also": also} if self._ring.has_keys(keys) else row

    def _one(self, token: str, row: dict[str, Any]) -> None:
        connection_id = uuid.UUID(str(row["id"]))
        tenant_id = uuid.UUID(str(row["tenant_id"]))
        adapter = self._adapters.get(str(row["type"]))
        if self._ring is None:   # we could not honour the do-not-contact list: bring nothing in
            logger.error("crm pull: no suppression key ring, nothing is brought in")
            self._repo.pull_failed(token, connection_id, "config")
            return
        if adapter is None or not adapter.can_pull or adapter.spec.needs_setup:
            self._repo.pull_failed(token, connection_id, "config")
            return
        creds = read_creds(self._store, tenant_id, connection_id)
        if not creds:
            self._repo.pull_failed(token, connection_id, "no_secret")
            return
        config = {str(k): str(v) for k, v in (row.get("config") or {}).items()}
        if adapter.check(creds, config):
            self._repo.pull_failed(token, connection_id, "config")
            return
        since = datetime.fromisoformat(str(row["cursor"]))
        for _ in range(PAGES_PER_TICK):
            before = dict(creds)
            page = adapter.pull(self._http, creds, config, since)
            save_rotated(self._store, tenant_id, connection_id, before, creds)   # a rotated refresh token is saved before anything else uses the old one
            if isinstance(page, Outcome):
                self._repo.pull_failed(token, connection_id, page.word if page.word in DB_WORDS else "bad_answer")
                return
            rows = [self._keyed({"ext_id": r.ext_id, "name": r.name, "phone": r.phone, "email": r.email, "created_at": r.created_at}) for r in page.rows]
            cursor = max((datetime.fromisoformat(r.created_at) for r in page.rows), default=since)
            cursor = min(cursor, datetime.now(UTC))
            got = self._repo.pull_apply(token, connection_id, rows, cursor)
            if got.get("status") != "ok" or not _more(page):
                return
            since = cursor


def _more(page: PullPage) -> bool:
    return page.more
