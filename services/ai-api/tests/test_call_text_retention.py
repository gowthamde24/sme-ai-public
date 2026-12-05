"""The optional "delete the words said on my calls after N days" (2 Dec 2026): who reads it, who sets it (the Owner, with the second factor), the four values, off by default."""

# ruff: noqa: E501
from __future__ import annotations

from typing import Any

from tests.fakes import TENANT_A, auth
from tests.test_ph_calls_api import FakeCallsRepo, client

URL = f"/v1/tenants/{TENANT_A.id}/calls/text-retention"


class Repo(FakeCallsRepo):
    def __init__(self) -> None:
        super().__init__()
        self.days: int | None = None
        self.set_calls: list[int | None] = []

    def text_retention_get(self, token: str, tenant_id: Any) -> dict[str, Any]:
        return {"days": self.days, "updated_at": None}

    def text_retention_set(self, token: str, tenant_id: Any, days: int | None) -> dict[str, Any]:
        self.days = days
        self.set_calls.append(days)
        return {"days": days, "updated_at": "2026-12-02T10:00:00+00:00"}


def test_it_is_off_by_default_and_owner_and_admin_read_it() -> None:
    c = client(Repo())
    for who in ("a_owner", "a_admin"):
        got = c.get(URL, headers=auth(who))
        assert got.status_code == 200 and got.json() == {"days": None, "options": [30, 90, 180, 365], "updated_at": None}, who
    for who in ("a_sales", "a_viewer"):
        assert c.get(URL, headers=auth(who)).status_code == 403, who


def test_only_the_owner_with_a_second_factor_sets_it_to_one_of_four_values() -> None:
    repo = Repo()
    c = client(repo)
    assert c.put(URL, json={"days": 90}, headers=auth("a_owner", aal="aal1")).status_code == 403
    for who in ("a_admin", "a_sales", "a_viewer"):
        assert c.put(URL, json={"days": 90}, headers=auth(who)).status_code == 403, who
    assert repo.set_calls == []
    for days in (30, 90, 180, 365):
        got = c.put(URL, json={"days": days}, headers=auth("a_owner"))
        assert got.status_code == 200 and got.json()["days"] == days
    assert c.get(URL, headers=auth("a_admin")).json()["days"] == 365
    assert c.put(URL, json={"days": None}, headers=auth("a_owner")).json()["days"] is None   # off again
    assert repo.set_calls == [30, 90, 180, 365, None]


def test_any_other_value_or_a_missing_one_is_refused() -> None:
    repo = Repo()
    c = client(repo)
    for bad in ({"days": 7}, {"days": 0}, {"days": "90"}, {"days": 400}, {}, {"days": 90, "extra": 1}):
        assert c.put(URL, json=bad, headers=auth("a_owner")).status_code == 422, bad
    assert repo.set_calls == []


def test_the_worker_purge_is_called_with_the_other_housekeeping_and_a_missing_function_never_fails_the_tick() -> None:
    from app.telephony.housekeeping import NumberPurge

    seen: list[str] = []

    class Rpc:
        def call(self, token: str, name: str, args: dict[str, Any]) -> dict[str, int]:
            seen.append(name)
            if name == "scheduler_purge_call_text":
                raise RuntimeError("an older database has no such function")
            return {name: 1}

    import app.telephony.housekeeping as hk

    original = hk.RpcClient  # type: ignore[attr-defined]
    hk.RpcClient = lambda *a, **k: Rpc()   # type: ignore[assignment,attr-defined]
    try:
        purge = NumberPurge.over_rpc("http://x", "k")
        done = purge.run("t")
    finally:
        hk.RpcClient = original  # type: ignore[attr-defined]
    assert "scheduler_purge_call_text" in seen and done is not None and "scheduler_purge_caller_numbers" in done


def test_the_developer_sandbox_is_purged_with_the_other_housekeeping_and_its_counts_are_kept_apart() -> None:
    """The 30-day retention the developer contract promises: scheduler_developer_purge is called once an hour with the other purges; its counts come back under developer_*; a database without it never fails the tick."""
    import app.telephony.housekeeping as hk
    from app.telephony.housekeeping import NumberPurge

    seen: list[str] = []
    broken = {"on": False}

    class Rpc:
        def call(self, token: str, name: str, args: dict[str, Any]) -> dict[str, int]:
            seen.append(name)
            if name == "scheduler_developer_purge":
                if broken["on"]:
                    raise RuntimeError("an older database has no such function")
                return {"leads": 3, "activity_rows": 7}
            return {name: 1}

    original = hk.RpcClient  # type: ignore[attr-defined]
    hk.RpcClient = lambda *a, **k: Rpc()   # type: ignore[assignment,attr-defined]
    try:
        done = NumberPurge.over_rpc("http://x", "k").run("t")
        broken["on"] = True
        still = NumberPurge.over_rpc("http://x", "k").run("t")
    finally:
        hk.RpcClient = original  # type: ignore[attr-defined]
    assert done is not None and done["developer_leads"] == 3 and done["developer_activity_rows"] == 7 and seen.count("scheduler_developer_purge") == 2
    assert still is not None and "developer_leads" not in still and "scheduler_purge_caller_numbers" in still, "a missing function never fails the tick"
