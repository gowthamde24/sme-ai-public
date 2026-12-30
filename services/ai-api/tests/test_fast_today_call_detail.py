"""fast-reads (30 Dec 2026): GET /calls/{id} reads the kept number and the refusal check side by side. The answer must be EXACTLY the old one-after-another answer for every role and failing read;
the old block is kept here verbatim (from 35c1d9c2)."""

# ruff: noqa: E501

from __future__ import annotations

import itertools
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.tenancy.models import Role

TENANT = uuid.UUID("11111111-1111-4111-8111-111111111111")
ROLES = [Role.OWNER, Role.ADMIN, Role.SALES, Role.VIEWER]


def ctx(role: Role) -> Any:
    return SimpleNamespace(principal=SimpleNamespace(token="tok", user_id=uuid.UUID(int=7)), tenant=SimpleNamespace(id=TENANT, name="Shop", slug="shop"), role=role)


# ======================================================================================== GET /calls/{id}: the kept number and the refusal check side by side
def old_get_call_block(call_id: str, ctx: Any, runtime: Any) -> Any:
    from app.telephony import routes as t

    cid = t._id(call_id)
    out = t._service(runtime).get(ctx.principal.token, ctx.tenant.id, cid)
    out.can_take_over = t._can_take_over(runtime, ctx, out, t._takeover_gate(runtime, ctx))
    if ctx.role in (Role.OWNER, Role.ADMIN, Role.SALES):
        out.call_back = t._service(runtime).call_back_numbers(ctx.principal.token, ctx.tenant.id, [cid]).get(cid)
        out.refusal_check = t._service(runtime).refusal_check(ctx.principal.token, ctx.tenant.id, cid, can_answer=ctx.role in (Role.OWNER, Role.ADMIN), keys_of=t._scrambles(runtime))
    if ctx.role not in (Role.OWNER, Role.ADMIN):
        out.transcript = None
    return out


class Calls:
    def __init__(self, back: str, refusal: str) -> None:
        self.back, self.refusal = back, refusal

    def get(self, token: str, tenant_id: uuid.UUID, cid: uuid.UUID) -> Any:
        return SimpleNamespace(id=str(cid), live=False, answered_at=None, transcript=[{"who": "caller"}])

    def call_back_numbers(self, token: str, tenant_id: uuid.UUID, ids: list[uuid.UUID]) -> dict[uuid.UUID, Any]:
        if self.back == "fails":
            raise RuntimeError("numbers down")
        return {i: {"phone": "+910000000000"} for i in ids} if self.back == "kept" else {}

    def refusal_check(self, token: str, tenant_id: uuid.UUID, cid: uuid.UUID, *, can_answer: bool, keys_of: Any) -> Any:
        if self.refusal == "fails":
            raise RuntimeError("refusal down")
        return {"state": "open", "can_answer": can_answer} if self.refusal == "open" else None


@pytest.mark.parametrize(("role", "back", "refusal"), list(itertools.product(ROLES, ["kept", "none", "fails"], ["open", "none", "fails"])))
def test_call_detail_is_the_same_as_the_old_one_after_another_code(role: Role, back: str, refusal: str) -> None:
    from starlette.responses import Response

    from app.telephony import routes as t

    cid = str(uuid.UUID(int=42))

    def run(fn: Any) -> Any:
        rt = SimpleNamespace(calls=Calls(back, refusal), live_calls=None, key_ring=None)
        try:
            got = fn(rt)
            return ("ok", dict(vars(got)))
        except Exception as exc:  # noqa: BLE001
            return ("error", type(exc).__name__, str(exc))

    assert run(lambda rt: t.get_call(cid, ctx(role), rt, Response())) == run(lambda rt: old_get_call_block(cid, ctx(role), rt))
