"""A closed word the database can hold must be a word the response model accepts (2 Dec 2026: lead_arrivals.kind holds first | repeat | again and the activity list and the lead history answered 500
because the models knew two). The same class as the sheet-link answer that carried keys the strict model did not know.

Each pair below is a response-model field that MIRRORS a database column: the words of the LATEST `check (col in (...))` (or of the enum type) in the migrations must all be words of the model's Literal.
A new migration that widens a CHECK fails here until the model follows. Fields that are mapped on purpose (the activity and history `kind`: again -> repeat) are tested through their routes."""

# ruff: noqa: E501

from __future__ import annotations

import importlib
import re
import typing
from pathlib import Path

import pytest

MIGRATIONS = Path(__file__).resolve().parents[3] / "supabase" / "migrations"
WORDS = r"((?:\s*'[^']*'\s*,?)+)"

# (module, model, field, table, column)
PAIRS = [
    ("app.billing.models", "InvoiceOut", "kind", "billing_invoices", "kind"),
    ("app.billing.models", "SubscriptionOut", "status", "billing_subscriptions", "status"),
    ("app.billing.models", "TopupPurchaseOut", "source", "billing_topup_purchases", "source"),
    ("app.lead_sources.models", "SourceOut", "kind", "lead_sources", "kind"),
    ("app.lead_sources.models", "SourceOut", "status", "lead_sources", "status"),
    ("app.lead_sources.models", "ActivityItem", "outcome", "lead_source_activity", "outcome"),
    ("app.outcomes.models", "OutcomeOut", "kind", "outcomes", "kind"),
    ("app.outcomes.models", "OutcomeOut", "outcome", "outcomes", "outcome"),
    ("app.tasks.models", "TaskOut", "origin", "tasks", "origin"),
    ("app.tasks.models", "TaskOut", "pause_reason", "tasks", "pause_reason"),
    ("app.telephony.models", "CallOut", "direction", "phone_calls", "direction"),
    ("app.telephony.models", "CallDetailOut", "direction", "phone_calls", "direction"),
]


def check_words(table: str, column: str) -> set[str]:
    """The words of the last CHECK on table.column in the migrations (in the create table block or an alter table)."""
    found: set[str] = set()
    for f in sorted(MIGRATIONS.glob("*.sql")):
        text = f.read_text()
        for m in re.finditer(r"create table (?:if not exists )?(?:public\.)?" + table + r"\s*\((.*?)\n\);", text, re.S):
            for c in re.finditer(r"^\s*" + column + r"\s+[\w\[\]() ,]*?check\s*\(\s*" + column + r"\s+in\s*\(" + WORDS + r"\)", m.group(1), re.M):
                found = set(re.findall(r"'([^']*)'", c.group(1)))
        for m in re.finditer(r"alter table (?:public\.)?" + table + r"\s+[^;]*?check\s*\(\s*" + column + r"\s+in\s*\(" + WORDS + r"\)", text, re.S):
            found = set(re.findall(r"'([^']*)'", m.group(1)))
    return found


def literal_words(module: str, model: str, field: str) -> set[str]:
    cls = getattr(importlib.import_module(module), model)
    out: set[str] = set()
    stack = [cls.model_fields[field].annotation]
    while stack:
        a = stack.pop()
        if typing.get_origin(a) is typing.Literal:
            out |= {x for x in typing.get_args(a) if isinstance(x, str)}
        else:
            stack.extend(typing.get_args(a))
    return out


@pytest.mark.parametrize(("module", "model", "field", "table", "column"), PAIRS, ids=[f"{p[1]}.{p[2]}" for p in PAIRS])
def test_every_word_the_database_can_hold_is_a_word_of_the_model(module: str, model: str, field: str, table: str, column: str) -> None:
    held = check_words(table, column)
    assert held, f"no CHECK found for {table}.{column}: the pair is stale, update PAIRS"
    missing = held - literal_words(module, model, field)
    assert not missing, f"{model}.{field} refuses {sorted(missing)}, which {table}.{column} can hold: a row with it makes the whole answer a 500"


def test_the_arrival_kind_is_the_known_third_word_and_is_mapped_not_modelled() -> None:
    assert check_words("lead_arrivals", "kind") == {"first", "repeat", "again"}
    assert literal_words("app.instant_leads.models", "ActivityItem", "kind") == {"first", "repeat"}
    assert literal_words("app.lead_sources.models", "TouchOut", "kind") == {"first", "repeat"}
