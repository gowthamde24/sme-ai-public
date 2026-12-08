"""One person who belongs to TWO workspaces (7 Dec 2026, release blocker): nothing of workspace A is listed, searched, opened or changed through workspace B.

Three parts: the assistant's database door reads only the workspace it is bound to; every `/v1/tenants/{B}` request that names a record of A is a 404 (and refused when that cannot be checked); and a guard
that fails on a new table read or workspace route that forgets the workspace."""

from __future__ import annotations

import ast
import re
import uuid
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.routing import APIRoute, APIWebSocketRoute

from app.assistant.db import AssistantDb, bound
from app.config import Settings
from app.main import create_app
from app.tasks.resolver import DbContactSource
from app.tenancy.models import Role
from app.tenancy.repository import UpstreamError
from tests.fakes import TENANT_A, TENANT_B, USERS, FakeRepository, auth, make_client

ROOT = Path(__file__).resolve().parents[1]
A_RECORD = uuid.UUID("aaaaaaaa-0000-4000-8000-00000000000a")


# ------------------------------------------------------------------ 1. the assistant's database door
def _rows() -> dict[str, list[dict[str, Any]]]:
    a, b = str(TENANT_A.id), str(TENANT_B.id)

    def contact(n: int, t: str, name: str, phone: str) -> dict[str, Any]:
        return {"id": str(uuid.UUID(int=n)), "tenant_id": t, "full_name": name, "phone": phone, "whatsapp_consent": "granted", "phone_consent": "granted", "suppressed_at": None, "erased_at": None, "archived_at": None}

    def lead(n: int, t: str) -> dict[str, Any]:
        return {"id": str(uuid.UUID(int=1000 + n)), "tenant_id": t, "contact_id": str(uuid.UUID(int=n)), "status": "new", "created_at": "2026-12-01T00:00:00+00:00"}

    return {
        "/contacts": [contact(1, a, "Kiran Kumar", "+91 98765 11111"), contact(2, a, "Zubin Mehta", "+91 98765 22222"), contact(3, b, "Swathi Kiran", "+91 98765 33333")],
        "/leads": [lead(1, a), lead(2, a), lead(3, b)],
    }


def _database(seen: list[httpx.Request]) -> AssistantDb:
    """A PostgREST stand-in for a person who may read BOTH workspaces (row security): only the request's own filters narrow what comes back."""
    tables = _rows()

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        rows = tables.get(request.url.path, [])
        for column, value in request.url.params.multi_items():
            if value.startswith("eq."):
                rows = [r for r in rows if str(r.get(column)) == value[3:]]
            elif value.startswith("in."):
                rows = [r for r in rows if str(r.get(column)) in value[4:-1].split(",")]
            elif value.startswith("ilike."):
                rows = [r for r in rows if value[6:].strip("*").lower() in str(r.get(column)).lower()]
            elif column == "and":   # every word of a longer name
                wanted = re.findall(r"full_name\.ilike\.\*([^*]*)\*", value)
                rows = [r for r in rows if all(w.lower() in str(r.get("full_name")).lower() for w in wanted)]
            elif column == "or":
                tails = re.findall(r"phone\.ilike\.\*(\d+)\*", value)
                rows = [r for r in rows if any(re.sub(r"\D", "", r["phone"]).endswith(t) for t in tails)]
        return httpx.Response(200, json=rows)

    return AssistantDb("http://db", "anon", "token", uuid.uuid4(), client=httpx.Client(base_url="http://db", transport=httpx.MockTransport(answer)))


def test_every_lookup_of_the_assistant_stays_in_the_workspace_it_was_opened_for() -> None:
    seen: list[httpx.Request] = []
    source = DbContactSource(bound(_database(seen), TENANT_B.id))
    assert source.by_name("Kiran Kumar", 20) == [], "only workspace A has a Kiran Kumar"
    assert source.by_name("zubin", 20) == [], "the sounds-like fallback never reaches into A"
    assert [p.name for p in source.by_name("kiran", 20)] == ["Swathi Kiran"]
    assert source.by_phone_tails(["9876511111"]) == [], "a number held in A is not found in B"
    assert [p.name for p in source.by_segment("all_leads", None, 500)] == ["Swathi Kiran"]
    assert seen and all(r.url.params.get_list("tenant_id") == [f"eq.{TENANT_B.id}"] for r in seen), "every read carries exactly this workspace"


def test_the_conversation_reads_and_a_filter_of_the_wrong_workspace_are_scoped_too() -> None:
    seen: list[httpx.Request] = []
    db = bound(_database(seen), TENANT_B.id)
    db.conversation(uuid.uuid4())
    db.history(uuid.uuid4(), 10, 6)
    db.user_message_text(uuid.uuid4(), TENANT_A.id)   # even a caller that passes another workspace is held to the bound one
    assert [r.url.params["tenant_id"] for r in seen] == [f"eq.{TENANT_B.id}"] * 3


def test_a_session_with_no_workspace_reads_nothing() -> None:
    seen: list[httpx.Request] = []
    with pytest.raises(Exception) as refused:
        _database(seen).rest_rows("task_find", "/contacts", {"select": "id"})
    assert "Unavailable" in type(refused.value).__name__ and seen == []


# ------------------------------------------------------------------ 2. every request under /v1/tenants/{B}
def _both(repo: FakeRepository | None = None) -> tuple[Any, FakeRepository]:
    client, repository = make_client(repo)
    repository.memberships[(USERS["a_owner"], TENANT_B.id)] = Role.OWNER   # the same person in both
    repository.record_owner[A_RECORD] = TENANT_A.id
    return client, repository


def _walk(routes: list[Any]) -> Any:
    for route in routes:
        inner = getattr(route, "routes", None) or getattr(getattr(route, "original_router", None), "routes", None)
        if inner:
            yield from _walk(inner)
        else:
            yield route


def _calls(dependant: Any) -> Any:
    for dependency in dependant.dependencies:
        yield getattr(dependency.call, "__qualname__", "")
        yield from _calls(dependency)


def _routes() -> list[Any]:
    settings = Settings(_env_file=None, api_env="development")  # type: ignore[call-arg]
    return [r for r in _walk(create_app(settings).routes) if "{tenant_id}" in getattr(r, "path", "")]


def _by_id() -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for route in _routes():
        if isinstance(route, APIRoute) and route.path.startswith("/v1/tenants/") and len(re.findall(r"\{", route.path)) > 1:
            out.extend((method, route.path) for method in sorted(route.methods or ()))
    return out


def test_every_route_that_names_a_record_answers_404_for_a_record_of_the_other_workspace() -> None:
    client, repository = _both()
    headers = auth("a_owner")
    wrong = []
    routes = _by_id()
    for method, path in routes:
        url = re.sub(r"\{(?!tenant_id)[^}]+\}", str(A_RECORD), path.replace("{tenant_id}", str(TENANT_B.id)))
        response = client.request(method, url, headers=headers)
        if response.status_code != 404:
            wrong.append((method, path, response.status_code))
    assert len(routes) > 250, "the families are all here: leads, contacts, calls, conversations, visits, tasks, files, exports, connectors, templates"
    assert wrong == []
    assert len(repository.workspace_checks) == len(routes) and all(t == TENANT_B.id and A_RECORD in ids for t, ids in repository.workspace_checks)


FAMILIES = ("leads", "contacts", "calls", "assistant", "visits", "tasks", "customers", "connectors", "quotes", "orders", "followup-drafts", "campaigns", "knowledge", "catalogue", "outbox", "lead-imports", "whatsapp", "billing")


def test_the_sweep_reaches_each_family() -> None:
    present = {path.split("/")[4] for _, path in _by_id()}
    assert set(FAMILIES) <= present, sorted(set(FAMILIES) - present)


@pytest.mark.parametrize(
    ("how", "request_"),
    [
        ("a JSON body", {"json": {"lead_id": str(A_RECORD)}}),
        ("a nested array", {"json": {"items": [{"people": [[str(A_RECORD)]]}]}}),
        ("an object key", {"json": {"choices": {str(A_RECORD): "yes"}}}),
        ("a form field", {"data": {"lead_id": str(A_RECORD)}}),
        ("a multipart field", {"data": {"ids": f"one,{A_RECORD}"}, "files": {"file": ("a.csv", b"x", "text/csv")}}),
        ("a query", {"params": {"lead_id": str(A_RECORD).replace("-", "")}}),
    ],
)
def test_an_id_of_the_other_workspace_is_caught_wherever_it_travels(how: str, request_: dict[str, Any]) -> None:
    client, repository = _both()
    response = client.post(f"/v1/tenants/{TENANT_B.id}/tasks/plan", headers=auth("a_owner"), **request_)
    assert response.status_code == 404, (how, response.status_code, response.text[:200])
    assert repository.workspace_checks[-1] == (TENANT_B.id, [A_RECORD])


def test_the_same_id_under_its_own_workspace_is_not_refused_by_the_check() -> None:
    client, repository = _both()
    client.get(f"/v1/tenants/{TENANT_A.id}/tasks/{A_RECORD}", headers=auth("a_owner"))
    assert repository.workspace_checks[-1] == (TENANT_A.id, [A_RECORD])
    assert repository.ids_outside_workspace(auth("a_owner")["Authorization"].split()[1], TENANT_A.id, [A_RECORD]) is False


@pytest.mark.parametrize("answer", [UpstreamError("data layer unreachable"), None, "false", 0])
def test_it_fails_closed_when_the_check_cannot_be_answered(answer: Any) -> None:
    client, repository = _both()

    def broken(token: str, tenant_id: uuid.UUID, ids: list[uuid.UUID]) -> Any:
        if isinstance(answer, Exception):
            raise answer
        return answer

    repository.ids_outside_workspace = broken   # type: ignore[method-assign]
    response = client.get(f"/v1/tenants/{TENANT_B.id}/tasks/{A_RECORD}", headers=auth("a_owner"))
    assert response.status_code >= 500, response.status_code


def test_a_request_with_no_record_id_asks_nothing_and_a_non_member_is_still_a_404_first() -> None:
    client, repository = _both()
    client.get(f"/v1/tenants/{TENANT_B.id}/tasks", headers=auth("a_owner"))
    assert repository.workspace_checks == []
    assert client.get(f"/v1/tenants/{TENANT_A.id}/tasks/{A_RECORD}", headers=auth("b_owner")).status_code == 404
    assert repository.workspace_checks == [], "someone who is not a member learns nothing, not even from the check"


# ------------------------------------------------------------------ 3. the guard
def test_every_workspace_route_goes_through_the_shared_check() -> None:
    admin, sockets, missing = [], [], []
    for route in _routes():
        if isinstance(route, APIWebSocketRoute):
            sockets.append(route.path)
        elif route.path.startswith("/v1/admin/businesses/{tenant_id}"):
            admin.append(route.path)   # platform staff only, on one business at a time: not a member's request
        elif not any(name.startswith("require_tenant_role") for name in _calls(route.dependant)):
            missing.append(route.path)
    assert missing == [], "a workspace route must use require_tenant_role (it checks that every record named is this workspace's)"
    # the two sockets authorise themselves: voice-chat checks the chat it is asked to continue, take-over reads the call WITH the workspace
    assert sorted(sockets) == ["/v1/tenants/{tenant_id}/calls/{call_id}/take-over", "/v1/tenants/{tenant_id}/voice-chat"]
    assert "ensure_in_workspace" in (ROOT / "app/browser_voice/routes.py").read_text()


# places that may name a table without a workspace filter, each with why
SAFE = {
    ("app/agents/db.py", "read_run"),       # the run row of THIS request ...
    ("app/agents/db.py", "read_target"),    # ... then only the ids that run holds
    ("app/agents/db.py", "read_enquiry"),
    ("app/assistant/resolver.py", "_labels"),   # through db.rest_rows, which adds the workspace
    ("app/tenancy/repository.py", "get_me"),    # the person's own list of workspaces
}
NOT_TABLES = ("app/bootstrap/today_summary.py",)   # paths of this workspace's own API routes (/v1/tenants/{id}/...)
FILTERED = re.compile(r"""["']tenant_id["']\s*:|tenant_id=eq\.|["']tenant_id["']\]\s*=|["']p_tenant_id["']""")


def _tenant_tables() -> set[str]:
    sql = "\n".join(p.read_text() for p in sorted((ROOT.parents[1] / "supabase/migrations").glob("*.sql")))
    found = {m.group(1) for m in re.finditer(r"create table (?:if not exists )?public\.([a-z_0-9]+)\s*\((.*?)\n\)\s*;", sql, re.S | re.I) if re.search(r"\btenant_id\b", m.group(2))}
    return found | {"claims_effective", "claims_for_scoring", "evidence_for_scoring", "order_ledger", "requirement_v1"}


def _reads() -> list[tuple[str, str, str]]:
    tables, out = _tenant_tables(), []
    for file in sorted((ROOT / "app").rglob("*.py")):
        source = file.read_text()
        tree = ast.parse(source)
        functions = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
        decorators = {id(d) for f in functions for d in f.decorator_list}   # a route's own path is not a table
        for call in (n for n in ast.walk(tree) if isinstance(n, ast.Call) and id(n) not in decorators):
            name = getattr(call.func, "attr", getattr(call.func, "id", ""))
            if name in ("rest_rows", "delete", "patch", "post", "put", "APIRouter", "websocket"):
                continue   # rest_rows is scoped in one place (above); writes go through the database functions
            for argument in [*call.args, *[k.value for k in call.keywords]]:
                if isinstance(argument, ast.Constant) and isinstance(argument.value, str) and (m := re.fullmatch(r"/([a-z_0-9]+)(\?.*)?", argument.value)) and m.group(1) in tables:
                    holder = min((f for f in functions if f.lineno <= call.lineno <= (f.end_lineno or 0)), key=lambda f: (f.end_lineno or 0) - f.lineno, default=None)
                    body = (ast.get_source_segment(source, holder) or "") if holder else ""
                    out.append((str(file.relative_to(ROOT)), holder.name if holder else f"line {call.lineno}", body))
    return out


def test_a_new_table_read_without_a_workspace_filter_fails_here() -> None:
    reads = _reads()
    assert len(reads) > 20, "the guard still sees the table reads"
    unscoped = sorted({(file, function) for file, function, body in reads if file not in NOT_TABLES and not FILTERED.search(body)} - SAFE)
    assert unscoped == [], "filter by tenant_id (a person may belong to several workspaces), or say here why the read is safe"


def test_every_assistant_database_session_is_bound_to_a_workspace() -> None:
    unbound = []
    for file in sorted((ROOT / "app").rglob("*.py")):
        for number, line in enumerate(file.read_text().splitlines(), 1):
            if "agents.assistant_db(" in line and "bound(agents.assistant_db(" not in line:
                unbound.append(f"{file.relative_to(ROOT)}:{number}")
    assert unbound == []
