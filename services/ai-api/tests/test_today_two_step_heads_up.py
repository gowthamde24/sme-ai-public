# ruff: noqa: E501
"""Today's "Needs you" heads-up for an Owner without two-step sign-in (10 Dec 2026, migration 997951): the item `two_step_off`, one plain sentence, opening Settings > Security. Shown only with TODAY_TWO_STEP_HEADS_UP."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from app.today.service import needs_item, needs_items

TENANT = uuid.UUID("22222222-2222-2222-2222-222222222222")
NOW = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)


def row(kind: str = "two_step_off") -> dict[str, Any]:
    return {"kind": kind, "id": str(uuid.uuid4()), "customer": "Your account", "city": None, "agent": "followup_desk", "ref": "two_step", "amount_paise": None, "at": NOW.isoformat(),
            "target": {"type": "security", "id": str(TENANT)}}


def test_the_item_is_one_plain_sentence_that_opens_security() -> None:
    item = needs_item(row())
    assert item.kind == "two_step_off" and item.target.type == "security" and item.customer == "Your account"
    assert item.summary == "Protect your account: turn on two-step sign-in. Right now only your password protects it."


def test_the_api_shows_the_kind_it_is_sent_next_to_the_others() -> None:
    shown = needs_items([row("two_step_off"), {**row("credits_low"), "customer": "Balance", "ref": "balance", "target": {"type": "billing", "id": str(TENANT)}}])
    assert [i.kind for i in shown] == ["two_step_off", "credits_low"]


# ------------------------------------------------------------------------------------------------ "Not now, don't remind me"
def _client() -> tuple[Any, Any]:
    from tests.fakes import make_client
    from tests.today_fakes import FakeTodayRepository

    repo = FakeTodayRepository()
    client, _ = make_client(today=repo)
    return client, repo


def test_the_owner_dismisses_it_for_30_days_and_only_the_owner_may() -> None:
    from tests.fakes import TENANT_A, auth

    client, repo = _client()
    url = f"/v1/tenants/{TENANT_A.id}/today/heads-up/two_step_off/dismiss"
    done = client.post(url, headers=auth("a_owner"))
    assert done.status_code == 200 and done.json()["kind"] == "two_step_off" and "until" in done.json()
    assert repo.dismissals == [("two_step_off", 30)]
    for who in ("a_admin", "a_sales"):
        assert client.post(url, headers=auth(who)).status_code == 403
    assert client.post(f"/v1/tenants/{TENANT_A.id}/today/heads-up/anything_else/dismiss", headers=auth("a_owner")).status_code == 422
