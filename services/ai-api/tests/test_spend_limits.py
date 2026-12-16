"""The daily limits on paid speech for free workspaces (app/spend_limits.py), and the rule that opening sign-up needs them."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app import spend_limits
from app.browser_voice.limits import Ledger, Limits
from app.conversation import voice_options as vo
from app.conversation.preview import CallVoicePreview
from app.tenancy.models import TenantPlanOut
from tests.fakes import TENANT_A, auth, make_client
from tests.test_dv_browser_voice import bv_of
from tests.test_nv_picker import FakeChoices
from tests.test_speech_transcribe import FakeStt, post, wav
from tests.test_speech_transcribe import fresh as fresh  # noqa: F401  (the recogniser fixture)
from tests.test_voice_options import CFG, PREVIEW, Engine

SETTINGS = Path(__file__).resolve().parents[3] / "deploy" / "settings" / "production"


def talk(free: int, plan: str = "early_access", exempt: str = "", day: int = 7200, limited: str = "early_access,free_trial") -> tuple[Any, Any, Any]:
    bv = bv_of()
    bv.ledger = Ledger(Limits(day_seconds=day))
    bv.free_day_seconds, bv.exempt_tenants, bv.limited_plans = free, spend_limits.exempt(exempt), spend_limits.plans(limited)
    client, repo = make_client(browser_voice=bv)
    repo.plans[TENANT_A.id] = TenantPlanOut(plan=plan, workspace_limit=1, trial_started_at=datetime(2026, 12, 1, tzinfo=UTC))
    return client, bv, repo


def test_a_free_workspace_gets_the_shorter_talking_day(fresh: FakeStt) -> None:
    client, bv, _ = talk(free=3)
    assert post(client, audio=wav(2.0)).status_code == 200
    over = post(client, audio=wav(2.0))
    assert over.status_code == 429 and bv.ledger.day_limit(TENANT_A.id) == 3


def test_with_no_list_of_plans_the_shorter_day_is_for_every_plan(fresh: FakeStt) -> None:
    client, bv, _ = talk(free=3, plan="growth", limited="")
    assert post(client, audio=wav(2.0)).status_code == 200 and post(client, audio=wav(2.0)).status_code == 429


@pytest.mark.parametrize("free,plan,exempt", [(0, "early_access", ""), (3, "growth", ""), (3, "early_access", str(TENANT_A.id))])
def test_nothing_changes_without_the_setting_for_a_paid_plan_or_an_exempt_workspace(fresh: FakeStt, free: int, plan: str, exempt: str) -> None:
    client, bv, _ = talk(free=free, plan=plan, exempt=exempt)
    assert post(client, audio=wav(2.0)).status_code == 200 and post(client, audio=wav(2.0)).status_code == 200
    assert bv.ledger.day_limit(TENANT_A.id) == 7200


def test_the_shorter_day_is_never_longer_than_everyones_and_goes_when_the_plan_is_paid(fresh: FakeStt) -> None:
    client, bv, repo = talk(free=500, day=100)
    assert post(client).status_code == 200 and bv.ledger.day_limit(TENANT_A.id) == 100
    client, bv, repo = talk(free=5)
    assert post(client).status_code == 200 and bv.ledger.day_limit(TENANT_A.id) == 5
    repo.plans[TENANT_A.id] = TenantPlanOut(plan="growth", workspace_limit=1, trial_started_at=datetime(2026, 12, 1, tzinfo=UTC))
    assert post(client).status_code == 200 and bv.ledger.day_limit(TENANT_A.id) == 7200


def test_the_usage_screen_reads_the_workspaces_own_day() -> None:
    _, bv, _ = talk(free=600)
    bv.ledger.set_day_seconds(TENANT_A.id, 600)
    assert bv.ledger.day_limit(TENANT_A.id) == 600 and bv.ledger.seconds_left(TENANT_A.id) == 600 and bv.ledger.day_limit(uuid.uuid4()) == 7200


def previews(day_renders: int, exempt: str = "", today: list[str] | None = None) -> Any:
    log: list[dict[str, Any]] = []

    def factory(choice: Any, language: str) -> Engine:
        return Engine(log, choice.voice)

    from tests.test_tt_talk_training import FakeRepo as TrainingRepo

    day = today or ["2026-12-02"]
    service = CallVoicePreview(CFG, factory, today=lambda: day[0])
    service.options = vo.VoiceOptionsPreview(CFG, factory, today=lambda: day[0], day_renders=day_renders, exempt_tenants=spend_limits.exempt(exempt))
    client, _ = make_client(workspace=FakeChoices(), talk_training=TrainingRepo(), call_voice=service)
    return client


def hear(client: Any, speed: float) -> Any:
    return client.post(PREVIEW, json={"language": "te", "voice_id": "te-bhavani", "speed": speed}, headers=auth("a_owner"))


def test_new_samples_stop_at_the_days_number_a_replay_stays_free_and_tomorrow_starts_again() -> None:
    day = ["2026-12-02"]
    client = previews(2, today=day)
    assert hear(client, 1.1).status_code == 200 and hear(client, 1.2).status_code == 200
    over = hear(client, 0.9)
    assert over.status_code == 429 and over.json()["error"]["code"] == "rate_limited" and over.json()["error"]["retry_after"] == 3600 and "tomorrow" in over.json()["error"]["message"]
    assert hear(client, 1.1).json()["cached"] is True
    day[0] = "2026-12-03"
    assert hear(client, 0.9).status_code == 200


@pytest.mark.parametrize("day_renders,exempt", [(0, ""), (1, str(TENANT_A.id))])
def test_samples_have_no_daily_number_without_the_setting_or_for_an_exempt_workspace(day_renders: int, exempt: str) -> None:
    client = previews(day_renders, exempt)
    assert [hear(client, s).status_code for s in (1.1, 1.2, 0.9)] == [200, 200, 200]


def test_a_wrong_exempt_word_stops_the_start() -> None:
    with pytest.raises(ValueError):
        spend_limits.exempt("my workspace")


def _values(name: str) -> dict[str, str]:
    lines = (SETTINGS / name).read_text().splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))


def test_opening_sign_up_in_production_needs_both_limits() -> None:
    api, web = _values("api.env"), _values("web.env")
    opened = api.get("SIGNUP_OPEN", "").lower() in ("true", "1", "on") or "1" in (web.get("SIGNUP_OPEN"), web.get("NEXT_PUBLIC_SIGNUP_OPEN"))
    if opened:
        assert int(api.get("BROWSER_VOICE_FREE_DAY_SECONDS", "0")) > 0 and int(api.get("VOICE_PREVIEW_DAY_RENDERS", "0")) > 0, "set both limits in api.env before sign-up opens (app/spend_limits.py)"


def test_a_workspace_with_a_top_up_talks_the_payer_day_and_others_the_free_day() -> None:
    from types import SimpleNamespace

    def run(payer: object, payer_day: int = 1800) -> int | None:
        ledger = Ledger(Limits(day_seconds=7200))
        bv = SimpleNamespace(free_day_seconds=300, payer_day_seconds=payer_day, exempt_tenants=frozenset(), limited_plans=frozenset(), ledger=ledger)
        today = SimpleNamespace(is_payer=(lambda token, tenant: (_ for _ in ()).throw(RuntimeError("x"))) if payer == "boom" else (lambda token, tenant: payer))
        ctx = SimpleNamespace(tenant=SimpleNamespace(id=TENANT_A.id), principal=SimpleNamespace(token="t"))
        spend_limits.apply_talk_day(SimpleNamespace(browser_voice=bv, today=today, repository=None), ctx)
        return ledger.day_limit(TENANT_A.id)

    assert run(True) == 1800            # a top-up with money left
    assert run(False) == 300            # no top-up: the free day
    assert run("boom") == 300           # a read that fails: the shorter day, asked again next time
    assert run(True, payer_day=0) == 300  # no payer setting: everyone gets the free day
