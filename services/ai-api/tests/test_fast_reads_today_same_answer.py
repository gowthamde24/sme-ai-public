"""fast-reads (30 Dec 2026): GET /today runs its independent reads side by side. The answer must be EXACTLY the answer of the old one-after-another code on the same data. The old code is kept here verbatim
(from cbc747ff) as the reference; both run on the same fakes for every role, with and without each service, with failing reads, unknown kinds and rows the shaping leaves out."""

# ruff: noqa: E501

from __future__ import annotations

import copy
import itertools
import threading
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from app.display_name import person_title, real_name
from app.telephony.models import CallBackOut
from app.tenancy.models import Role
from app.today import routes, service
from app.today.models import SentOnRequestLine, TodayOut
from app.today.service import _PEOPLE_READ, UNKNOWN_CUSTOMER, mark_test_calls

TENANT = uuid.UUID("11111111-1111-4111-8111-111111111111")
AT = datetime(2026, 12, 19, 12, 44, tzinfo=UTC).isoformat()
CALLS = [uuid.UUID(f"2222222{i}-2222-4222-8222-222222222222") for i in range(6)]
OTHER = [uuid.UUID(f"3333333{i}-3333-4333-8333-333333333333") for i in range(3)]


# ---------------------------------------------------------------- the old code, verbatim (cbc747ff app/today/routes.py + app/today/service.py name_people)
def old_name_people(runtime: Any, token: str, tenant_id: uuid.UUID, rows: Any) -> None:
    nameless: dict[str, list[dict[str, Any]]] = {}
    for row in rows or []:
        target = row.get("target") if isinstance(row, dict) else None
        if isinstance(target, dict) and row.get("customer") and (row["customer"] in ("A caller", UNKNOWN_CUSTOMER) or real_name(row["customer"]) is None):
            nameless.setdefault(str(target.get("type")), []).append(row)
    for kind, some in nameless.items():
        try:
            ids = [uuid.UUID(str(r["target"]["id"])) for r in some]
            if kind == "phone_call":
                read = getattr(getattr(runtime, "calls", None), "names", None)
                found = {str(k): v for k, v in read(token, tenant_id, ids).items()} if read is not None else {}
            elif kind in _PEOPLE_READ:
                read = getattr(getattr(runtime, "outbox", None), "people", None)
                found = {k: person_title(v.get("full_name"), phone=v.get("phone")) for k, v in read(token, tenant_id, kind, ids).items()} if read is not None else {}
            else:
                continue
        except Exception:  # noqa: BLE001
            found = {}
        for row in some:
            name = found.get(str(row["target"]["id"])) or person_title(row["customer"] if row["customer"] not in ("A caller", UNKNOWN_CUSTOMER) else None)
            if name:
                row["customer"] = name


def old_get_today(ctx: Any, runtime: Any) -> TodayOut:
    raw = routes._repo(runtime).today_summary(ctx.principal.token, ctx.tenant.id)
    if isinstance(raw, dict):
        old_name_people(runtime, ctx.principal.token, ctx.tenant.id, raw.get("needs_you"))
    out = service.shape_today(raw)
    # _attach_numbers
    if runtime.calls is not None and ctx.role in (Role.OWNER, Role.ADMIN, Role.SALES):
        items = [i for i in out.needs_you if i.kind in service.CALL_BACK_KINDS and i.target.type == "phone_call"]
        if items:
            numbers = runtime.calls.call_back_numbers(ctx.principal.token, ctx.tenant.id, [i.target.id for i in items])
            for item in items:
                item.call_back = numbers.get(item.target.id)
    # _attach_test_calls
    mark_test_calls(runtime.calls, ctx.principal.token, ctx.tenant.id, out.needs_you)
    # _attach_sent_on_request
    repo = getattr(runtime, "send_on_request", None)
    if repo is not None and ctx.role in (Role.OWNER, Role.ADMIN, Role.SALES):
        try:
            n = int(repo.today_count(ctx.principal.token, ctx.tenant.id))
        except Exception:  # noqa: BLE001
            n = 0
        if n > 0:
            out.sent_on_request = SentOnRequestLine(count=n, sentence=f"{n} sent on request today")
    return out


# ---------------------------------------------------------------- fakes
class Today:
    def __init__(self, raw: Any, fails: bool = False) -> None:
        self.raw, self.fails = raw, fails

    def today_summary(self, token: str, tenant_id: uuid.UUID) -> Any:
        if self.fails:
            raise RuntimeError("summary down")
        return copy.deepcopy(self.raw)


class Calls:
    """Answers like CallsService (which never raises: it swallows) unless `raises` is set, to prove a failing read fails both versions the same way."""

    def __init__(self, raises: str | None = None) -> None:
        self.raises = raises
        self.lock = threading.Lock()

    def names(self, token: str, tenant_id: uuid.UUID, ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
        if self.raises == "names":
            raise RuntimeError("names down")
        return {i: f"Caller {str(i)[7]}" for i in ids if str(i)[7] in "024"}

    def test_call_ids(self, token: str, tenant_id: uuid.UUID, ids: list[uuid.UUID]) -> set[uuid.UUID]:
        if self.raises == "tests":
            raise RuntimeError("tests down")
        return {i for i in ids if i in (CALLS[1], CALLS[4])}

    def call_back_numbers(self, token: str, tenant_id: uuid.UUID, ids: list[uuid.UUID]) -> dict[uuid.UUID, CallBackOut]:
        if self.raises == "numbers":
            raise RuntimeError("numbers down")
        return {i: CallBackOut(phone=f"+9100000000{str(i)[7]}", on_do_not_call=str(i)[7] == "3", expires_at=datetime(2027, 1, 1, tzinfo=UTC)) for i in ids if str(i)[7] != "5"}


class Outbox:
    def __init__(self, fails: bool = False) -> None:
        self.fails = fails

    def people(self, token: str, tenant_id: uuid.UUID, kind: str, ids: list[uuid.UUID]) -> dict[str, dict[str, Any]]:
        if self.fails:
            raise RuntimeError("people down")
        return {str(i): {"full_name": f"{kind} person", "phone": None} for i in ids[:1]}


class Sent:
    def __init__(self, n: int | None) -> None:
        self.n = n

    def today_count(self, token: str, tenant_id: uuid.UUID) -> int:
        if self.n is None:
            raise RuntimeError("count down")
        return self.n


def row(kind: str, target_type: str, target_id: uuid.UUID, customer: str = "A caller") -> dict[str, Any]:
    return {"kind": kind, "id": str(uuid.uuid5(target_id, kind)), "customer": customer, "city": None, "agent": "followup_desk", "ref": "ref-1", "amount_paise": None, "at": AT, "target": {"type": target_type, "id": str(target_id)}}


def raws() -> dict[str, Any]:
    full: dict[str, Any] = {
        "cards": {"waiting": 9, "money_held_paise": 0, "orders_open": 1},
        "needs_you": [
            row("person_requested", "phone_call", CALLS[0]),
            row("visit_requested", "phone_call", CALLS[1]),
            row("follow_up_owed", "phone_call", CALLS[2], customer="Lakshmi Textiles"),
            row("hung_up", "phone_call", CALLS[3]),
            row("person_requested", "phone_call", CALLS[5]),
            row("some_kind_this_api_does_not_know", "phone_call", CALLS[4]),   # left out by the shaping
            row("quote_approval", "quote", OTHER[0], customer="Harbour Retail"),
            row("outbox_approval", "outbox_message", OTHER[1]),
            row("hot_lead_waiting", "lead", OTHER[2]),
        ],
        "recent": [],
    }
    return {
        "full": full,
        "no_calls": {**full, "needs_you": [r for r in full["needs_you"] if r["target"]["type"] != "phone_call"]},
        "empty": {"cards": {"waiting": 0, "money_held_paise": 0, "orders_open": 0}, "needs_you": [], "recent": []},
        "bad": {"cards": "oops"},
        "not_a_dict": ["what"],
    }


def runtime(raw: Any, *, calls: Any, outbox: Any, sent: Any, summary_fails: bool = False) -> Any:
    return SimpleNamespace(today=Today(raw, fails=summary_fails), calls=calls, outbox=outbox, send_on_request=sent)


def ctx(role: Role) -> Any:
    return SimpleNamespace(principal=SimpleNamespace(token="tok"), tenant=SimpleNamespace(id=TENANT), role=role)


def outcome(fn: Any, c: Any, rt: Any) -> Any:
    try:
        return ("ok", fn(c, rt).model_dump(mode="json"))
    except Exception as exc:  # noqa: BLE001
        return ("error", type(exc).__name__, getattr(exc, "status", None), str(exc))


CASES = list(itertools.product(
    list(raws()),
    [Role.OWNER, Role.ADMIN, Role.SALES, Role.VIEWER],
    ["calls", "no_calls_service", "names_raise", "numbers_raise", "tests_raise"],
    ["outbox", "no_outbox", "outbox_fails"],
    [None, 0, 3, "missing"],
))


@pytest.mark.parametrize(("raw_name", "role", "calls_kind", "outbox_kind", "sent_n"), CASES)
def test_today_answer_is_the_same_as_the_old_one_after_another_code(raw_name: str, role: Role, calls_kind: str, outbox_kind: str, sent_n: Any) -> None:
    def build() -> Any:
        calls = None if calls_kind == "no_calls_service" else Calls(raises={"names_raise": "names", "numbers_raise": "numbers", "tests_raise": "tests"}.get(calls_kind))
        outbox = None if outbox_kind == "no_outbox" else Outbox(fails=outbox_kind == "outbox_fails")
        sent = None if sent_n == "missing" else Sent(sent_n)
        return runtime(raws()[raw_name], calls=calls, outbox=outbox, sent=sent)

    old = outcome(old_get_today, ctx(role), build())
    new = outcome(routes.get_today, ctx(role), build())
    assert new == old


def test_a_failing_summary_fails_both_the_same_way() -> None:
    rt_old = runtime(raws()["full"], calls=Calls(), outbox=Outbox(), sent=Sent(2), summary_fails=True)
    rt_new = runtime(raws()["full"], calls=Calls(), outbox=Outbox(), sent=Sent(2), summary_fails=True)
    assert outcome(routes.get_today, ctx(Role.OWNER), rt_new) == outcome(old_get_today, ctx(Role.OWNER), rt_old)


def test_the_full_case_really_uses_every_read() -> None:
    """Guard against a vacuous comparison: in the full case the names, numbers, test marks and the count all show in the answer."""
    body = routes.get_today(ctx(Role.OWNER), runtime(raws()["full"], calls=Calls(), outbox=Outbox(), sent=Sent(3))).model_dump(mode="json")
    names = [n["customer"] for n in body["needs_you"]]
    assert "Caller 0" in names and "outbox_message person" in names
    assert any(n["call_back"] for n in body["needs_you"]) and any(n["from_test_call"] for n in body["needs_you"])
    assert body["sent_on_request"] == {"count": 3, "sentence": "3 sent on request today"}
    assert len(body["needs_you"]) == 8, "the row of an unknown kind is left out, as before"
