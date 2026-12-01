"""Connect with Facebook against fakes: an in-memory repository that keeps the database's rules (migrations 20261231994400 onwards; pgTAP 307 onwards proves the real ones), the fake Meta of
app/lead_sources/meta_graph_fake.py and the in-memory secret store. No network, no database."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

from app.connector_vault import ConnectorVault
from app.lead_sources.meta_connect import MetaLeadsService
from app.lead_sources.meta_graph_fake import FakeMetaGraph
from app.lead_sources.meta_repository import MetaLinkStateError
from app.lead_sources.meta_secrets import MetaLeadsSecrets
from app.tenancy.repository import Forbidden
from app.workspace_secrets import FakeSecretStore, SecretStoreError
from tests.fakes import TENANT_A, TENANT_B, USERS

APP_SECRET = "meta-leads-app-secret-for-tests"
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

    def put(self, name: str, value: str) -> None:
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
        self.user_of: dict[str, uuid.UUID] = {}

    # -- helpers
    def _row(self, tenant: uuid.UUID) -> dict[str, Any]:
        return self.rows.get(tenant) or {"status": "not_connected"}

    def _json(self, tenant: uuid.UUID) -> dict[str, Any]:
        r = self._row(tenant)
        return {"status": r["status"], "page_id": r.get("page_id"), "page_name": r.get("page_name"), "problem": r.get("problem"), "signin": bool(r.get("signin_at")) and not r.get("purge_signin"),
                "signin_at": r.get("signin_at"), "connected_at": None, "last_lead_at": None, "source_id": r.get("source_id"), "source_status": self.sources.get(tenant, {}).get("status"),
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


class World:
    def __init__(self, repo: FakeMetaRepo | None = None, graph: FakeMetaGraph | None = None) -> None:
        self.repo = repo or FakeMetaRepo()
        self.graph = graph or FakeMetaGraph()
        self.store = FlakyStore()
        self.scheduler = Scheduler()
        self.secrets = MetaLeadsSecrets(ConnectorVault(self.store))
        self.service = MetaLeadsService(self.repo, self.graph, self.secrets, self.scheduler, app_id=self.graph.app_id, app_secret=APP_SECRET, verify_token=VERIFY, public_base_url=BASE, web_base_url=WEB)

    def state(self, tenant: uuid.UUID = TENANT_A.id, version: str | None = None) -> str:
        url = self.service.connect("person-token", tenant, version)["authorize_url"]
        return dict(__import__("urllib.parse").parse.parse_qsl(url.split("?", 1)[1]))["state"]

    def stored(self) -> str:
        """Everything in the secret store, for 'nothing was kept' and 'which tokens are left'."""
        return " ".join(f"{name}={values[-1]}" for name, values in sorted(self.store.secrets.items()))

    def connect_page(self, tenant: uuid.UUID = TENANT_A.id, member: uuid.UUID | None = None, page_id: str = "100000000000001") -> None:
        assert self.service.callback("code-1", self.state(tenant), None).endswith("meta=connected")
        self.service.select("person-token", tenant, member or (USERS["a_owner"] if tenant == TENANT_A.id else USERS["b_owner"]), page_id)
