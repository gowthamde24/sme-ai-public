"""The staff console's settings buttons through the REAL API layer (21 Dec 2026). PostgREST signs in as `authenticator`, where Supabase loads the `safeupdate` library: an UPDATE without a WHERE is refused with
SQLSTATE 21000, also inside a SECURITY DEFINER function. The LAUNCH button and six others answered 502 on production for that reason while pgTAP, which runs as the database owner, was green (migration
20261231998560). Each button is pressed here once with its real function, and everything is put back."""

# ruff: noqa: E501, S608

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from typing import Any

import httpx
import operator_sql
import pytest
from conftest import Stack, User, bearer

WHY = {"p_reason_code": "other", "p_reason_text": "integration test"}
# one-row settings tables, read as one JSON value before and after
STATE = """select json_build_object(
  'signup', (select to_jsonb(s) - 'updated_at' from signup.settings s),
  'pricing', (select to_jsonb(p) from pricing.settings p),
  'launch', (select to_jsonb(l) from signup.launch_state l),
  'outbound', (select to_jsonb(o) - 'updated_at' from ops.outbound_controls o),
  'picker', (select to_jsonb(k) - 'updated_at' from ops.picker_settings k),
  'lines', (select to_jsonb(i) - 'updated_at' from ops.line_settings i),
  'assistant', (select to_jsonb(d.allowed_tenants) from public.agent_definitions d where d.agent_name = 'assistant'))"""


def state() -> dict[str, Any]:
    out: dict[str, Any] = json.loads(operator_sql.sql(STATE))
    return out


def put_back(was: dict[str, Any]) -> None:
    def row(table: str, value: dict[str, Any]) -> str:
        names = ", ".join(value)
        text = json.dumps(value).replace("'", "''")
        return f"update {table} set ({names}) = (select {names} from jsonb_populate_record(null::{table}, '{text}'::jsonb)) where true;"

    allowed = was["assistant"]
    listed = "null" if allowed is None else "array[" + ",".join(f"'{a}'" for a in allowed) + "]::uuid[]"
    operator_sql.sql(row("signup.settings", was["signup"]) + row("pricing.settings", was["pricing"]) + row("signup.launch_state", was["launch"]) + row("ops.outbound_controls", was["outbound"])
                     + row("ops.picker_settings", was["picker"]) + row("ops.line_settings", was["lines"])
                     + f"update public.agent_definitions set allowed_tenants = {listed} where agent_name = 'assistant';")


@pytest.fixture
def owner(signup: Any) -> Iterator[User]:
    person: User = signup("console-owner")
    operator_sql.sql(f"select app.operator_register_staff('{person.email}', 'Olly Owner', 'owner')")
    was = state()
    try:
        yield person
    finally:
        put_back(was)
        assert state() == was
        operator_sql.sql(f"select app.operator_remove_staff('{person.email}')")


def press(stack: Stack, who: User, function: str, args: dict[str, Any]) -> httpx.Response:
    return httpx.post(f"{stack.url}/rest/v1/rpc/{function}", json=args, headers={"apikey": stack.anon_key, **bearer(who)}, timeout=30)


def test_every_settings_button_works_through_the_api(stack: Stack, owner: User) -> None:
    was = state()
    other = "early_access" if was["signup"]["new_tenant_plan"] == "free_trial" else "free_trial"
    opened = bool(was["signup"]["open"])
    presses: list[tuple[str, dict[str, Any]]] = [
        ("admin_signup_default_plan_set", {"p_plan": other, **WHY, "p_confirm": "PLAN"}),
        ("admin_launch_settings_set", {"p_changes": {"email_only_daily_cap": 7, "free_start_paise": 4200}, "p_confirm": "LAUNCH-SETTINGS", "p_reason_text": "integration test"}),
        ("admin_launch_set", {"p_open": not opened, "p_confirm": "CLOSE" if opened else "LAUNCH", "p_reason_text": "integration test"}),
        ("admin_launch_set", {"p_open": opened, "p_confirm": "LAUNCH" if opened else "CLOSE", "p_reason_text": "integration test"}),
        ("admin_outbound_pause", {"p_paused": True, "p_reason": "integration test", "p_confirm": "PAUSE"}),
        ("admin_outbound_pause", {"p_paused": False, "p_reason": "integration test", "p_confirm": "RESUME"}),
        ("admin_outbound_limits_set", {"p_daily_cap_default": 9, "p_reason": "integration test"}),
        ("admin_picker_set", {"p_enabled": True, "p_daily_cap": 3, **WHY, "p_confirm": "PICKER"}),
        ("admin_number_rent_set", {"p_on": not was["lines"]["number_rent_enabled"], **WHY, "p_confirm": "RENT"}),
    ]
    failed = {f"{i} {name}": r.text[:200] for i, (name, args) in enumerate(presses) if (r := press(stack, owner, name, args)).status_code != 200}
    assert failed == {}
    now = state()
    assert now["signup"]["new_tenant_plan"] == other and now["signup"]["email_only_daily_cap"] == 7 and now["pricing"]["free_start_paise"] == 4200
    assert now["outbound"]["daily_cap_default"] == 9 and now["picker"]["daily_cap"] == 3 and now["lines"]["number_rent_enabled"] is not was["lines"]["number_rent_enabled"]


def test_the_safety_rule_is_really_on_here(stack: Stack, owner: User) -> None:
    """The control: without it the test above would prove nothing. A function with the old mistake is refused by this stack as production refused it."""
    operator_sql.sql("create function public.zz_unguarded_update() returns void language sql security definer set search_path = '' as $$ update signup.settings set updated_at = now() $$; "
                     "grant execute on function public.zz_unguarded_update() to authenticated; notify pgrst, 'reload schema'")
    try:
        for _ in range(20):   # PostgREST needs a moment to see a new function
            r = press(stack, owner, "zz_unguarded_update", {})
            if r.status_code != 404:
                break
            time.sleep(0.5)
        assert r.status_code == 400 and r.json()["code"] == "21000", r.text
    finally:
        operator_sql.sql("drop function public.zz_unguarded_update(); notify pgrst, 'reload schema'")
