"""Connect with Facebook against fakes: an in-memory repository that keeps the database's rules (migrations 20261231994400 onwards; pgTAP 307 onwards proves the real ones), the fake Meta of
app/lead_sources/meta_graph_fake.py and the in-memory secret store. No network, no database."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, cast

from app.connector_vault import ConnectorVault
from app.lead_sources.meta_connect import MetaLeadsService
from app.lead_sources.meta_graph_fake import FakeMetaGraph
from app.lead_sources.meta_repository import MetaLinkStateError
from app.lead_sources.meta_secrets import MetaLeadsSecrets
from app.tenancy.repository import Forbidden, UpstreamError
from app.workspace_secrets import FakeSecretStore, SecretStoreError
from tests.fakes import TENANT_A, TENANT_B, USERS

APP_SECRET = "fake-meta-leads-app-secret-for-tests"
VERIFY = "meta-leads-verify-token-for-tests"
WORKER = "meta-worker-token"
BASE, WEB = "https://api.example.test", "https://web.example.test"
MANAGERS = {(TENANT_A.id, USERS["a_owner"]), (TENANT_A.id, USERS["a_admin"]), (TENANT_B.id, USERS["b_owner"])}


class Scheduler:
    def __init__(self) -> None:
        self.invalidated = 0

    def token(self) -> str:
        return WORKER

    def invalidate(self) -> None:
        self.invalidated += 1


class FlakyStore(FakeSecretStore):
    def __init__(self) -> None:
        super().__init__()
        self.broken: set[str] = set()   # "put" | "access" | "delete"

    def put(self, name: str, value: str, *, ttl_s: int | None = None) -> None:
        if "put" in self.broken:
            raise SecretStoreError("unreachable")
        super().put(name, value)

    def access(self, name: str) -> str | None:
        if "access" in self.broken:
            raise SecretStoreError("unreachable")
        return super().access(name)

    def delete(self, name: str) -> None:
        if "delete" in self.broken:
            raise SecretStoreError("unreachable")
        super().delete(name)


class FakeMetaRepo:
    def __init__(self) -> None:
        self.rows: dict[uuid.UUID, dict[str, Any]] = {}
        self.states: dict[uuid.UUID, dict[str, Any]] = {}
        self.sources: dict[uuid.UUID, dict[str, Any]] = {}
        self.calls: list[str] = []
        self.tokens: list[tuple[str, str]] = []   # (method, which token it was called with)
        self.issued: list[str | None] = []
        self.deletions: dict[str, list[uuid.UUID]] = {}

    # -- helpers
    def _row(self, tenant: uuid.UUID) -> dict[str, Any]:
        return self.rows.get(tenant) or {"status": "not_connected"}

    def _json(self, tenant: uuid.UUID) -> dict[str, Any]:
        r = self._row(tenant)
        return {"status": r["status"], "page_id": r.get("page_id"), "page_name": r.get("page_name"), "problem": r.get("problem"), "signin": bool(r.get("signin_at")) and not r.get("purge_signin"),
                "signin_at": r.get("signin_at"), "connected_at": r.get("connected_at"), "last_lead_at": None, "source_id": r.get("source_id"), "source_status": self.sources.get(tenant, {}).get("status"),
                "waiting": r.get("waiting", 0), "failed": r.get("failed", 0)}

    def _seen(self, method: str, token: str) -> None:
        self.calls.append(method)
        self.tokens.append((method, "worker" if token == WORKER else "person"))

    def _worker(self, method: str, token: str) -> None:
        self._seen(method, token)
        if token != WORKER:
            raise Forbidden("42501")

    # -- a person
    def status(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._seen("status", token)
        return self._json(tenant_id)

    def connect_start(self, token: str, tenant_id: uuid.UUID, consent_text_version: str | None) -> dict[str, Any]:
        self._seen("connect_start", token)
        if len([s for s in self.states.values() if s["tenant"] == tenant_id and not s["used"]]) >= 5:
            raise MetaLinkStateError("SM921")
        nonce = uuid.uuid4()
        member = USERS["a_owner"] if tenant_id == TENANT_A.id else USERS["b_owner"]
        self.states[nonce] = {"tenant": tenant_id, "member": member, "used": False, "version": consent_text_version}
        return {"nonce": str(nonce), "member_id": str(member), "expires_at": None}

    def disconnect(self, token: str, tenant_id: uuid.UUID) -> None:
        self._seen("disconnect", token)
        self._release(tenant_id)

    def _release(self, tenant_id: uuid.UUID) -> None:
        r = self.rows.get(tenant_id)
        if r is None:
            return
        r.update(status="disconnected", purge_token=bool(r.get("purge_token") or r.get("page_id")), purge_signin=bool(r.get("signin_at")), page_id=None, page_name=None, problem=None, fb_user_hash=None, signin_user_hash=None)
        if tenant_id in self.sources:
            self.sources[tenant_id]["status"] = "disconnected"

    def removed(self, worker_token: str, user_hash: str, issued_at: str | None) -> None:
        self._worker("removed", worker_token)
        self.issued.append(issued_at)
        for r in self.rows.values():
            if r.get("fb_user_hash") == user_hash:
                r.update(status="needs_attention", problem="removed", purge_token=True)
            if r.get("signin_user_hash") == user_hash:
                r.update(purge_signin=bool(r.get("signin_at")), signin_user_hash=None)

    def delete_data(self, worker_token: str, user_hash: str, code: str, issued_at: str | None) -> None:
        self._worker("delete_data", worker_token)
        self.issued.append(issued_at)
        touched = [t for t, r in self.rows.items() if user_hash in (r.get("fb_user_hash"), r.get("signin_user_hash"))]
        for t in touched:
            if self.rows[t].get("fb_user_hash") == user_hash:
                self._release(t)
            else:
                self.rows[t].update(purge_signin=True, signin_user_hash=None)
        self.deletions[code] = touched

    def deletion_status(self, worker_token: str, code: str) -> dict[str, Any]:
        self._worker("deletion_status", worker_token)
        if code not in self.deletions:
            return {"found": False}
        waiting = any(self.rows[t].get("purge_token") or self.rows[t].get("purge_signin") for t in self.deletions[code])
        return {"found": True, "requested_at": "2026-12-01T00:00:00+00:00", "completed": not waiting}

    def checks_due(self, worker_token: str, limit: int) -> list[dict[str, Any]]:
        self._worker("checks_due", worker_token)
        due = [{"tenant_id": str(t), "page_id": r["page_id"]} for t, r in self.rows.items() if r["status"] == "connected" and not r.get("checked")][:limit]
        for item in due:
            self.rows[uuid.UUID(item["tenant_id"])]["checked"] = True
        return due

    # -- the worker account
    def state_use(self, worker_token: str, nonce: uuid.UUID, tenant_id: uuid.UUID, member_id: uuid.UUID) -> None:
        self._worker("state_use", worker_token)
        if (tenant_id, member_id) not in MANAGERS:
            raise Forbidden("42501")
        s = self.states.get(nonce)
        if s is None or s["used"] or s["tenant"] != tenant_id or s["member"] != member_id:
            raise MetaLinkStateError("SM921")
        s["used"] = True

    def connection(self, worker_token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._worker("connection", worker_token)
        return self._json(tenant_id)

    def authorized(self, worker_token: str, tenant_id: uuid.UUID, member_id: uuid.UUID, user_hash: str, nonce: uuid.UUID) -> dict[str, Any]:
        self._worker("authorized", worker_token)
        if not self.states.get(nonce, {}).get("used"):
            raise MetaLinkStateError("SM921")
        r = self.rows.setdefault(tenant_id, {"status": "pending"})
        if r["status"] == "disconnected":
            r["status"] = "pending"
        r.update(signin_at=f"signin-{len(self.calls)}", signin_user_hash=user_hash, purge_signin=False, version=self.states[nonce]["version"] or r.get("version"))
        return self._json(tenant_id)

    def page_free(self, worker_token: str, tenant_id: uuid.UUID, page_id: str) -> bool:
        self._worker("page_free", worker_token)
        return not any(t != tenant_id and r.get("page_id") == page_id for t, r in self.rows.items())

    def claim_page(self, worker_token: str, tenant_id: uuid.UUID, member_id: uuid.UUID, page_id: str, page_name: str) -> str:
        self._worker("claim_page", worker_token)
        if (tenant_id, member_id) not in MANAGERS:
            raise Forbidden("42501")
        r = self.rows.get(tenant_id)
        if r is None or not r.get("signin_at") or r.get("purge_signin"):
            raise MetaLinkStateError("SM921")
        if r.get("page_id") and r["page_id"] != page_id:
            return "disconnect_first"
        if any(t != tenant_id and o.get("page_id") == page_id for t, o in self.rows.items()):
            return "taken"
        self.sources[tenant_id] = {"status": "active", "id": str(uuid.uuid5(tenant_id, "meta-source")), "version": r.get("version")}
        r.update(connected_at=r.get("connected_at") or "2026-11-30T10:00:00+00:00")
        r.update(status="connected", page_id=page_id, page_name=page_name, source_id=self.sources[tenant_id]["id"], problem=None, fb_user_hash=r["signin_user_hash"], purge_token=False, purge_signin=True, failed=0)
        return "claimed"

    def flag(self, worker_token: str, tenant_id: uuid.UUID, page_id: str, problem: str) -> None:
        self._worker("flag", worker_token)
        r = self.rows.get(tenant_id)
        if r is not None and r.get("page_id") == page_id and r["status"] == "connected":
            r.update(status="needs_attention", problem=problem)

    def purges(self, worker_token: str, limit: int) -> list[dict[str, Any]]:
        self._worker("purges", worker_token)
        return [{"tenant_id": str(t), "token": bool(r.get("purge_token")), "signin": bool(r.get("purge_signin")), "signin_at": r.get("signin_at")}
                for t, r in self.rows.items() if r.get("purge_token") or r.get("purge_signin")][:limit]

    def purged(self, worker_token: str, tenant_id: uuid.UUID, token: bool, signin: bool, signin_at: str | None) -> None:
        self._worker("purged", worker_token)
        r = self.rows.get(tenant_id)
        if r is None:
            return
        if token:
            r["purge_token"] = False
        if signin and r.get("signin_at") == signin_at:
            r.update(purge_signin=False, signin_at=None, signin_user_hash=None)
            if r["status"] == "pending":
                r["status"] = "disconnected"


class InboxRepo(FakeMetaRepo):
    """The inbox rules of migration 20261231994500, in memory: routed by Page id, one lead once, claimed only for a connected Page, applied only into the business that holds it."""

    def __init__(self) -> None:
        super().__init__()
        self.inbox: list[dict[str, Any]] = []
        self.applied: list[tuple[uuid.UUID, dict[str, Any]]] = []
        self.received: list[int] = []
        self.broken: set[str] = set()
        self.apply_says: dict[str, Any] | None = None

    def holder(self, page_id: str) -> uuid.UUID | None:
        return next((t for t, r in self.rows.items() if r.get("page_id") == page_id), None)

    def receive(self, worker_token: str, leads: list[dict[str, str | None]]) -> dict[str, Any]:
        self._worker("receive", worker_token)
        if "receive" in self.broken:
            raise UpstreamError("data layer unreachable")
        assert 1 <= len(leads) <= 1000
        self.received.append(len(leads))
        stored = already = unrouted = 0
        for lead in leads:
            tenant = self.holder(str(lead["page_id"]))
            if tenant is None:
                unrouted += 1
            elif any(i["tenant_id"] == str(tenant) and i["leadgen_id"] == lead["leadgen_id"] for i in self.inbox):
                already += 1
            else:
                stored += 1
                self.inbox.append({**lead, "id": str(uuid.uuid4()), "tenant_id": str(tenant), "status": "waiting", "attempts": 0, "reason": None, "due": True, "late": False})
        return {"leads": len(leads), "stored": stored, "already": already, "unrouted": unrouted}

    def receive_fetched(self, worker_token: str, tenant_id: uuid.UUID, page_id: str, leads: list[dict[str, str | None]]) -> dict[str, Any]:
        """Migration 20261231995100: only for the Page this business holds; a lead made before the connection is not taken; a fetched lead is always "late"."""
        self._worker("receive_fetched", worker_token)
        if "receive_fetched" in self.broken:
            raise UpstreamError("no such function")
        assert 1 <= len(leads) <= 50
        if self.holder(page_id) != tenant_id or self.rows[tenant_id].get("status") != "connected":
            raise MetaLinkStateError("SM921")
        taken = stored = 0
        for lead in leads:
            if str(lead["created_at"]) < str(self.rows[tenant_id]["connected_at"]):
                continue
            taken += 1
            if not any(i["tenant_id"] == str(tenant_id) and i["leadgen_id"] == lead["leadgen_id"] for i in self.inbox):
                stored += 1
                self.inbox.append({"page_id": page_id, "leadgen_id": lead["leadgen_id"], "form_id": lead["form_id"], "id": str(uuid.uuid4()), "tenant_id": str(tenant_id), "status": "waiting", "attempts": 0, "reason": None,
                                   "due": True, "late": True, "fetched": True, "made_at": lead["created_at"], "queued_at": self.now()})
        return {"taken": taken, "stored": stored, "already": taken - stored}

    def now(self) -> datetime:
        return datetime.now(UTC)

    def fetch_outcome(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """Migration 20261231998610: the numbers of the LATEST press of this business, by what became of its leads."""
        if "fetch_outcome" in self.broken:
            raise UpstreamError("no such function")
        fetched = [i for i in self.inbox if i["tenant_id"] == str(tenant_id) and i.get("fetched")]
        last = max((i["queued_at"] for i in fetched), default=None)
        return self._counts([i for i in fetched if i["queued_at"] == last])

    def fetch_outcome_since(self, token: str, tenant_id: uuid.UUID, since: datetime) -> dict[str, Any]:
        """Migration 20261231998610: the leads queued since `since`."""
        if "fetch_outcome_since" in self.broken:
            raise UpstreamError("no such function")
        return self._counts([i for i in self.inbox if i["tenant_id"] == str(tenant_id) and i.get("fetched") and i["queued_at"] >= since])

    def _counts(self, mine: list[dict[str, Any]]) -> dict[str, Any]:
        lost = [i for i in mine if i["status"] in ("dropped", "failed")]
        return {"queued": len(mine), "pending": sum(i["status"] == "waiting" for i in mine), "stored": sum(i["status"] == "done" for i in mine),
                "skipped": {"no_contact": sum(i["reason"] == "no_contact" for i in lost), "invalid": sum(i["reason"] == "invalid" for i in lost), "other": sum(i["reason"] not in ("no_contact", "invalid") for i in lost)}}

    def claim(self, worker_token: str, limit: int) -> list[dict[str, Any]]:
        self._worker("claim", worker_token)
        out: list[dict[str, Any]] = []
        for item in self.inbox:
            tenant = uuid.UUID(item["tenant_id"])
            row = self.rows.get(tenant, {})
            if len(out) < limit and item["status"] == "waiting" and item["due"] and row.get("status") == "connected" and row.get("page_id") == item["page_id"]:
                item["due"] = False
                out.append({k: item[k] for k in ("id", "tenant_id", "page_id", "leadgen_id", "form_id", "attempts")})
        return out

    def _item(self, item_id: uuid.UUID) -> dict[str, Any]:
        return next(i for i in self.inbox if i["id"] == str(item_id))

    def apply(self, worker_token: str, item_id: uuid.UUID, row: dict[str, Any]) -> dict[str, Any]:
        self._worker("apply", worker_token)
        if "apply" in self.broken:
            raise UpstreamError("data layer unreachable")
        item = self._item(item_id)
        if self.apply_says is not None:
            return self.apply_says
        tenant = uuid.UUID(item["tenant_id"])
        if self.rows.get(tenant, {}).get("page_id") != item["page_id"]:
            return {"status": "deferred"}
        item.update(status="done", reason=None)
        self.applied.append((tenant, {**row, "external_id": item["leadgen_id"]}))
        return {"status": "received", "counts": {"ready": 1}, "again": 0, "late": item["late"]}

    def fail(self, worker_token: str, item_id: uuid.UUID, reason: str, permanent: bool) -> None:
        self._worker("fail", worker_token)
        item = self._item(item_id)
        item["reason"] = reason
        if permanent:
            item["status"] = "dropped"
        else:
            item["attempts"] += 1
            if item["attempts"] >= 12:
                item["status"] = "failed"

    def defer(self, worker_token: str, item_id: uuid.UUID, reason: str, seconds: int) -> None:
        self._worker("defer", worker_token)
        self._item(item_id).update(reason=reason, wait=seconds)

    def due_again(self) -> None:
        for item in self.inbox:
            item["due"] = True


class World:
    def __init__(self, repo: FakeMetaRepo | None = None, graph: FakeMetaGraph | None = None) -> None:
        self.repo = repo or FakeMetaRepo()
        self.graph = graph or FakeMetaGraph()
        self.store = FlakyStore()
        self.scheduler = Scheduler()
        self.secrets = MetaLeadsSecrets(ConnectorVault(self.store))
        self.service = MetaLeadsService(cast(Any, self.repo), self.graph, self.secrets, self.scheduler, app_id=self.graph.app_id, app_secret=APP_SECRET, verify_token=VERIFY, public_base_url=BASE, web_base_url=WEB, allowed=None)   # every workspace: the list has tests of its own

    def state(self, tenant: uuid.UUID = TENANT_A.id, version: str | None = None) -> str:
        url = self.service.connect("person-token", tenant, version)["authorize_url"]
        return str(dict(__import__("urllib.parse").parse.parse_qsl(url.split("?", 1)[1]))["state"])

    def stored(self) -> str:
        """Everything in the secret store, for 'nothing was kept' and 'which tokens are left'."""
        return " ".join(f"{name}={values[-1]}" for name, values in sorted(self.store.secrets.items()))

    def connect_page(self, tenant: uuid.UUID = TENANT_A.id, member: uuid.UUID | None = None, page_id: str = "100000000000001") -> None:
        starter = USERS["a_owner"] if tenant == TENANT_A.id else USERS["b_owner"]
        assert self.service.finish(starter, "code-1", self.state(tenant), None) == (tenant, "connected")
        self.service.select("person-token", tenant, member or (USERS["a_owner"] if tenant == TENANT_A.id else USERS["b_owner"]), page_id)
