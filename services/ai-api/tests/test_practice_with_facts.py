"""Typed practice talks with the same facts and the same voice guard as a real inbound call (22 Dec 2026: practice built its prompt with facts=[] and answered "I don't know" to the address, the hours and the prices a
real call has). The pack is read as the workspace's own Owner or Admin (migration 20261231998660) and built by app/telephony/fact_pack.build; the reply passes the call's GuardedTts."""

# ruff: noqa: E501
from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

from app.talk_training import routes as tt
from app.talk_training.models import TalkTraining

RAW = {"notes": "We sell Dharmavaram silk sarees. Parking is behind the shop.", "faqs": [], "hours": {"weekly": {d: {"open": "09:00", "close": "19:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}},
       "catalogue": [], "items": [], "holidays": [], "business_type": None,
       "prices": [{"name": "Kanchi silk saree", "unit": "piece", "paise": 1250000, "moq": 1, "tax_bps": None, "tier": False, "label": None, "period": None, "default": False}]}


class _Repo:
    def __init__(self, raw: Any = RAW, fail: bool = False) -> None:
        self.raw, self.fail = raw, fail
        self.asked: list[tuple[str, uuid.UUID]] = []

    def fact_pack(self, token: str, tenant_id: uuid.UUID) -> Any:
        self.asked.append((token, tenant_id))
        if self.fail:
            raise RuntimeError("down")
        return self.raw


def _ctx() -> Any:
    return SimpleNamespace(principal=SimpleNamespace(token="tok"), tenant=SimpleNamespace(id=uuid.UUID(int=5), name="Lakshmi Narasimha Silks"))


def test_practice_reads_the_same_pack_a_call_has_as_the_signed_in_owner(monkeypatch: Any) -> None:
    repo = _Repo()
    monkeypatch.setattr(tt, "_repo", lambda runtime: repo)
    pack = tt._practice_pack(object(), _ctx())
    texts = [f["text"] for f in pack.facts]
    assert repo.asked == [("tok", uuid.UUID(int=5))], "read with the owner's own sign-in, for this workspace only"
    assert any("Parking is behind the shop" in t for t in texts) and any(t.startswith("Business hours (India time): Monday to Saturday, 9:00 to 19:00; closed on Sunday.") for t in texts)
    assert any("Kanchi silk saree" in t and "Rs 12,500" in t for t in texts) and pack.allowed_paise == frozenset({1250000})


def test_no_pack_or_a_failed_read_leaves_practice_as_it_was(monkeypatch: Any) -> None:
    monkeypatch.setattr(tt, "_repo", lambda runtime: _Repo(fail=True))
    assert tt._practice_pack(object(), _ctx()) is None
    monkeypatch.setattr(tt, "_repo", lambda runtime: _Repo(raw=None))
    assert tt._practice_pack(object(), _ctx()) is None
    monkeypatch.setattr(tt, "_repo", lambda runtime: SimpleNamespace())   # an older repository with no fact_pack read
    assert tt._practice_pack(object(), _ctx()) is None


def test_an_amount_outside_the_price_list_is_replaced_by_the_same_line_a_call_says(monkeypatch: Any) -> None:
    monkeypatch.setattr(tt, "_repo", lambda runtime: _Repo())
    pack = tt._practice_pack(object(), _ctx())
    training = TalkTraining()
    ok = tt._as_a_call_would_say("The Kanchi silk saree is Rs 12,500.", "en", training, pack, None, "how much is the kanchi saree?")
    assert ok == "The Kanchi silk saree is Rs 12,500."
    blocked = tt._as_a_call_would_say("The Kanchi silk saree is Rs 9,999.", "en", training, pack, None, "how much is the kanchi saree?")
    assert "9,999" not in blocked and blocked != "The Kanchi silk saree is Rs 9,999."


def test_without_a_pack_the_amount_guard_is_off_as_before_but_never_say_still_holds() -> None:
    training = TalkTraining.model_validate({"never_say": ["guaranteed"]})
    assert tt._as_a_call_would_say("It costs Rs 9,999.", "en", training, None, None, "price?") == "It costs Rs 9,999."
    assert "guaranteed" not in tt._as_a_call_would_say("Delivery is guaranteed tomorrow.", "en", training, None, None, "when?").lower()
