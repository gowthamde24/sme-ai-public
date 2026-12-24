"""A renewal takes the whole price or nothing, with two real connections (24 Dec 2026, migration 20261231998813).

A call's charge is taken in an open transaction; the worker's renewal reads the balance (still the old one), then waits for the wallet rows and finds less than the price. Before the
repair the shop lost what was left, without a statement row. The control is in the pull request: with the old line the same test loses the credits."""

# ruff: noqa: E501, S608 - our own fixed SQL on the local test database

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Iterator
from typing import Any

import operator_sql
import pytest

CALL = 3000  # the call's charge, in paise
OVER = 600  # the balance before the call: the price and this much more, so the call's charge makes it too little


def in_wallet(tenant: str) -> int:
    return int(operator_sql.sql(f"select pricing.balance_of('{tenant}')"))


@pytest.fixture(scope="module")
def shop(eval_world: Any, signup: Any) -> Iterator[dict[str, str]]:
    sched = signup("partial-worker", mfa=False)
    tenant, owner = str(eval_world.a.id), str(eval_world.a.users["owner"].id)
    rent_on = operator_sql.sql("select number_rent_enabled::text from ops.line_settings")
    lots = operator_sql.sql(
        f"select coalesce(string_agg(id || '=' || remaining_paise, ','), '') from pricing.wallet_lots where tenant_id = '{tenant}'"
    )
    number = str(uuid.uuid4())
    try:
        operator_sql.sql(f"select app.operator_register_scheduler('{sched.email}')")
        operator_sql.sql(
            f"insert into public.phone_numbers (id, tenant_id, number, label) values ('{number}', '{tenant}', '+9180{uuid.uuid4().int % 10**8:08d}', 'partial')"
        )
        yield {
            "tenant": tenant,
            "owner": owner,
            "worker": str(sched.id),
            "number": number,
        }
    finally:
        operator_sql.sql(
            f"update ops.line_settings set number_rent_enabled = {rent_on} where only_row"
        )
        operator_sql.sql(
            f"delete from pricing.extra_lines where tenant_id = '{tenant}' and buy_key like 'partial-%'"
        )
        operator_sql.sql(
            f"delete from pricing.number_rent where phone_number_id = '{number}'"
        )
        operator_sql.sql(f"delete from public.phone_numbers where id = '{number}'")
        operator_sql.sql(
            f"update pricing.wallet_lots set remaining_paise = 0 where tenant_id = '{tenant}'"
        )
        for lot in filter(None, lots.split(",")):
            lot_id, left = lot.split("=")
            operator_sql.sql(
                f"update pricing.wallet_lots set remaining_paise = {left} where id = '{lot_id}'"
            )
        operator_sql.sql(f"select app.operator_remove_scheduler('{sched.email}')")


def due_line(shop: dict[str, str]) -> tuple[int, str, str]:
    line = str(uuid.uuid4())
    operator_sql.sql(
        "insert into pricing.extra_lines (id, tenant_id, buy_key, created_by, price_paise, status, channel_state, paid_until) "
        f"values ('{line}', '{shop['tenant']}', 'partial-{line[:8]}', '{shop['owner']}', 19900, 'active', 'bought', now() - interval '1 hour')"
    )
    return (
        19900,
        "extra_lines_renew",
        f"select status from pricing.extra_lines where id = '{line}'",
    )


def due_rent(shop: dict[str, str]) -> tuple[int, str, str]:
    price = int(operator_sql.sql("select extra_number_paise from pricing.settings"))
    operator_sql.sql(
        "update ops.line_settings set number_rent_enabled = true where only_row"
    )
    operator_sql.sql(
        "insert into pricing.number_rent (phone_number_id, tenant_id, price_paise, paid_until) "
        f"values ('{shop['number']}', '{shop['tenant']}', {price}, now() - interval '1 hour')"
    )
    return (
        price,
        "number_rent_renew",
        f"select status from pricing.number_rent where phone_number_id = '{shop['number']}'",
    )


@pytest.mark.parametrize(
    ("due", "kind"),
    [(due_line, "line"), (due_rent, "number_rent")],
    ids=["extra line", "number rent"],
)
def test_a_calls_charge_in_between_never_costs_the_shop_what_is_left(
    shop: dict[str, str], due: Any, kind: str
) -> None:
    tenant = shop["tenant"]
    price, renew, status = due(shop)
    operator_sql.sql(
        f"update pricing.wallet_lots set remaining_paise = 0 where tenant_id = '{tenant}'"
    )
    operator_sql.sql(
        f"select pricing.credit('{tenant}', 'topup', 'partial-{uuid.uuid4().hex[:12]}', {price + OVER})"
    )
    rows = f"select count(*) from pricing.usage where tenant_id = '{tenant}' and kind = '{kind}'"
    before = operator_sql.sql(rows)
    call: list[tuple[int, str, str]] = []
    charge = (
        f"begin; select pricing.spend('{tenant}', {CALL}); select pg_sleep(4); commit;"
    )
    held = threading.Thread(target=lambda: call.append(operator_sql.sql_result(charge)))
    held.start()
    try:
        deadline = time.monotonic() + 20
        while (
            operator_sql.sql(
                "select count(*) from pg_stat_activity where wait_event = 'PgSleep' and query like '%pricing.spend%'"
            )
            != "1"
        ):
            assert time.monotonic() < deadline and held.is_alive(), (
                f"the call's charge never held the wallet: {call}"
            )
            time.sleep(0.1)
        started = time.monotonic()
        code, _, error = operator_sql.sql_result(
            operator_sql.as_user(shop["worker"], f"select public.{renew}(50);")
        )
        waited = time.monotonic() - started
    finally:
        held.join()
    assert code == 0 and call[0][0] == 0, (error, call)
    assert waited > 1, (
        "the renewal must have waited for the call's charge, else nothing was tried"
    )
    assert operator_sql.sql(status) == "grace"
    assert in_wallet(tenant) == price + OVER - CALL, "only the call was charged"
    assert operator_sql.sql(rows) == before, "and no statement row"
