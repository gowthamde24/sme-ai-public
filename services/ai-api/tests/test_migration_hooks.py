"""A function that other features hook into must keep its hook when a later migration re-creates it (found 5 Dec 2026: migration 20261231997400 re-created `app.webhook_enqueue` from the
original text and dropped the call to `app.crm_enqueue` that 20261231992330 had patched in, so nothing was pushed to a connected CRM or sheet, silently). This reads the migration files in
order and fails when the LAST thing done to a hooked function leaves the hook out. The database side is pgTAP 341 (the real function). Add a row to HOOKS when a migration patches a hook into an existing function."""

# ruff: noqa: E501

from __future__ import annotations

import re
from pathlib import Path

MIGRATIONS = Path(__file__).resolve().parents[3] / "supabase" / "migrations"

# function -> the call that other migrations hooked into it
HOOKS = {
    "app.webhook_enqueue": "app.crm_enqueue(",
}


def _state(function: str, hook: str) -> tuple[bool, str]:
    """Walk the files in order: a CREATE of the function says whether the hook is in its text; a patch block that works on the function and adds the hook puts it back."""
    has_hook, last = False, "(never created)"
    create = re.compile(rf"create\s+(?:or\s+replace\s+)?function\s+{re.escape(function)}\s*\(", re.I)
    for path in sorted(MIGRATIONS.glob("*.sql")):
        text = path.read_text()
        for m in create.finditer(text):
            end = text.find("$$;", text.find("$$", m.end()) + 2)
            has_hook, last = hook in text[m.start():end], path.name
        patches = re.findall(r"\$(\w+)\$(.*?)\$\1\$", text, re.S)
        for _, block in patches:
            if f"pg_get_functiondef('{function}(" in block and hook in block:
                has_hook, last = True, path.name
    return has_hook, last


def test_a_hooked_function_still_has_its_hook_after_the_last_migration_that_touches_it() -> None:
    assert MIGRATIONS.is_dir()
    for function, hook in HOOKS.items():
        has_hook, last = _state(function, hook)
        assert has_hook, f"{function} has lost {hook!r}: the last migration that touches it is {last}; patch the hook back in (see 20261231997810)"


def test_the_guard_notices_a_dropped_hook(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / "20260101000001_a.sql").write_text("create function app.webhook_enqueue(a uuid) returns void language sql as $$ select app.crm_enqueue(a); $$;\n")
    (tmp_path / "20260101000002_b.sql").write_text("create or replace function app.webhook_enqueue(a uuid) returns void language sql as $$ select 1; $$;\n")
    monkeypatch.setattr("tests.test_migration_hooks.MIGRATIONS", tmp_path)
    assert _state("app.webhook_enqueue", "app.crm_enqueue(")[0] is False
    (tmp_path / "20260101000003_c.sql").write_text("do $patch$ begin execute replace(pg_get_functiondef('app.webhook_enqueue(uuid)'::regprocedure), 'select 1', 'select app.crm_enqueue(a)'); end $patch$;\n")
    assert _state("app.webhook_enqueue", "app.crm_enqueue(")[0] is True
