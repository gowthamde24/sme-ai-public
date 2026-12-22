"""WhatsApp coexistence on the real local stack (migration 20261231998700): many workers ask at once for the next request to Meta, and each of the two is handed out exactly once. Real Postgres and PostgREST
(every call is its own transaction). All data is synthetic."""

# ruff: noqa: E501, S608

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
import operator_sql
import pytest
from conftest import Stack, User


@pytest.fixture
def worker(signup: Any) -> Any:
    user = signup("wa-sync-worker", mfa=False)
    operator_sql.sql(f"select app.operator_register_scheduler('{user.email}')")
    try:
        yield user
    finally:
        operator_sql.sql(f"select app.operator_remove_scheduler('{user.email}')")


def rpc(stack: Stack, user: User, name: str, body: dict[str, Any]) -> httpx.Response:
    return httpx.post(f"{stack.rest}/rpc/{name}", headers=stack.headers(user.token), json=body, timeout=30)


def test_each_request_is_handed_out_once_to_many_workers(eval_world: Any, stack: Stack, worker: User) -> None:
    tenant = eval_world.b.id
    number, waba = str(uuid.uuid4().int)[:15], str(uuid.uuid4().int)[:15]
    operator_sql.sql(f"delete from integrations.whatsapp_accounts where tenant_id = '{tenant}'")
    operator_sql.sql(f"insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, coexistence, token_ref, status) values ('{tenant}', '{waba}', '{number}', true, 'default', 'active')")
    try:
        assert rpc(stack, eval_world.b.users["owner"], "scheduler_wa_sync_claim", {"p_tenant_id": tenant}).status_code == 403, "not a person's to ask"
        for step in ("contacts", "history"):
            with ThreadPoolExecutor(max_workers=12) as pool:
                answers = list(pool.map(lambda _: rpc(stack, worker, "scheduler_wa_sync_claim", {"p_tenant_id": tenant}), range(24)))
            assert [r.status_code for r in answers] == [200] * 24
            got = [r.json() for r in answers if r.json() is not None]
            assert [g["step"] for g in got] == [step], "one worker has it, the others have nothing"
            done = rpc(stack, worker, "scheduler_wa_sync_done", {"p_tenant_id": tenant, "p_step": step, "p_asked_at": got[0]["asked_at"], "p_outcome": "accepted", "p_request_id": "REQ-1"})
            assert done.status_code == 200 and done.json() == {"outcome": "settled"}, "the time of the claim survives the JSON round trip"
        assert rpc(stack, worker, "scheduler_wa_sync_claim", {"p_tenant_id": tenant}).json() is None
    finally:
        operator_sql.sql(f"delete from integrations.whatsapp_accounts where tenant_id = '{tenant}'")
