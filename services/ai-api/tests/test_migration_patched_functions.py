"""A function patched IN PLACE must not be replaced whole by a copy of an older text (22 Dec 2026).

Some migrations change one exact line of a function's LIVE definition (`execute replace(pg_get_functiondef(...), old, new)`, or the
`pg_temp.patch_once` / `copy_inside` helpers). The patched text then lives only in the database, not in any file. A later migration that
says `create or replace function` with a body copied from the "latest" file silently undoes that patch. This happened on 22 Dec 2026: a copy of
`public.wa_ingest_inbound` from 20261224130000 would have dropped the marketing stop button patched in by 20261231978000. The planner caught it on
review by reading the live definition.

The rule: a migration that replaces whole a function an EARLIER migration patched in place must say it started from the live definition, with a
comment `-- patched-in-place-ok: schema.name (why)` in that migration. Better still, patch it the same way. The four older cases are listed below
with what was checked.
"""

# ruff: noqa: E501

from __future__ import annotations

import re
from pathlib import Path

MIGRATIONS = sorted((Path(__file__).resolve().parents[3] / "supabase" / "migrations").glob("*.sql"))

_REDEFINE = re.compile(r"create\s+or\s+replace\s+function\s+([a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*)\s*\(", re.I)
_NAMED = re.compile(r"'([a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*)\s*\([^']*\)'\s*::\s*regprocedure", re.I)
_PATCHES = re.compile(r"execute\s+replace\s*\(", re.I)
_OK = re.compile(r"--\s*patched-in-place-ok:\s*([a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*)", re.I)

# (migration that replaces whole, function): checked by hand, 22 Dec 2026
KNOWN = {
    ("20261231992798_money_functions_server_only.sql", "public.pricing_balance"):
        "992310 patched owed_paise in; 992798 first COPIED the live body into pricing.balance_doc (copy_inside) and made pricing_balance call it. Production read 22 Dec: balance_doc has owed_paise.",
    ("20261231997400_webhooks_out_replay_pause_cap.sql", "app.webhook_enqueue"):
        "997400 dropped the crm push patch of 992330; 20261231997810_webhook_enqueue_keeps_crm_push put it back. Production read 22 Dec: webhook_enqueue calls crm_enqueue.",
    ("20261231993800_plan_orders_and_stuck_payments.sql", "public.pricing_subscribe"):
        "992798 made it webhook-only, added cashfree and balance_doc; 993800's text keeps all three. Production read 22 Dec: webhook_only and cashfree, no owner_only.",
    ("20261231998360_many_numbers_one_person.sql", "public.number_claim_finish"):
        "992798 made it scheduler-or-billing-webhook only; 998360's text keeps that check. Production read 22 Dec: the same check, no owner role.",
}


def _patched_in(text: str) -> set[str]:
    """The functions a migration patches in place: named as a regprocedure literal in a file that executes a replace of a definition."""
    return {m.group(1).lower() for m in _NAMED.finditer(text)} if _PATCHES.search(text) else set()


def offenders() -> list[tuple[str, str, str]]:
    patched: dict[str, str] = {}
    found: list[tuple[str, str, str]] = []
    for path in MIGRATIONS:
        text = path.read_text()
        allowed = {m.group(1).lower() for m in _OK.finditer(text)}
        for m in _REDEFINE.finditer(text):
            fn = m.group(1).lower()
            first = patched.get(fn)
            if first is not None and first != path.name and fn not in allowed and (path.name, fn) not in KNOWN:
                found.append((path.name, fn, first))
        for fn in _patched_in(text):
            patched.setdefault(fn, path.name)
    return found


def test_no_migration_replaces_whole_a_function_that_was_patched_in_place() -> None:
    bad = offenders()
    assert bad == [], "\n".join(f"{name} replaces {fn} whole, but {first} patched it in place: start from the live definition (pg_get_functiondef on production) "
                                f"or patch it the same way, then add `-- patched-in-place-ok: {fn} (why)`" for name, fn, first in bad)


def test_the_guard_sees_the_case_of_22_december() -> None:
    """The copy that was caught on review: wa_ingest_inbound redefined after 978000 patched it."""
    first = "-- x\ndo $p$ declare v text := pg_get_functiondef('public.wa_ingest_inbound(text, text)'::regprocedure); begin execute replace(v, 'a', 'b'); end $p$;\n"
    later = "create or replace function public.wa_ingest_inbound(p text) returns void language sql as $$ select 1 $$;\n"
    assert _patched_in(first) == {"public.wa_ingest_inbound"} and _REDEFINE.search(later) is not None
    assert _OK.search(later) is None and _OK.search("-- patched-in-place-ok: public.wa_ingest_inbound (started from the live text)\n" + later) is not None
    assert _patched_in("select pg_get_functiondef('public.f(uuid)'::regprocedure);") == set(), "reading a definition is not patching it"


def test_the_known_cases_are_still_where_they_were() -> None:
    names = {p.name for p in MIGRATIONS}
    assert all(name in names for name, _ in KNOWN), "a known case points at a migration that is not there"
