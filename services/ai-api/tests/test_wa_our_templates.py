"""The names of our ready-made WhatsApp templates in the database (migration 20261231998885) are the ones of first_templates.json: an automatic message goes only as one of these, never as words a business wrote itself."""

# ruff: noqa: E501

from __future__ import annotations

import re
from pathlib import Path

from app.whatsapp import first_templates

SQL = (Path(__file__).resolve().parents[3] / "supabase" / "migrations" / "20261231998885_our_templates_only.sql").read_text(encoding="utf-8")


def names_in(function: str) -> set[str]:
    body = SQL.split(f"create function app.{function}(")[1].split("$$")[1]
    return set(re.findall(r"'([a-z_]+)'", body))


def test_the_database_knows_every_ready_made_template_by_name() -> None:
    """A new template in first_templates.json needs a new migration with its name, or no automatic message ever uses it."""
    assert names_in("wa_template_ours") == {t["name"] for t in first_templates.load()}


def test_every_template_whose_third_value_is_a_label_nothing_fills_is_kept_out_of_the_chat() -> None:
    """{{3}} is a visit's day and time, an offer's label (its campaign) or what was asked about (continue_chat). Any other label has no source yet: the database holds those back by name."""
    label = {t["name"] for t in first_templates.load() if t.get("sample3") and t["purpose"] != "offer" and t["name"] != "continue_chat" and not re.search(r"\d\d:\d\d [AP]M$", t["sample3"])}
    assert names_in("wa_template_needs_label") == label and len(label) == 7
