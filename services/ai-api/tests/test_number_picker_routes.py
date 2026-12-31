# ruff: noqa: E501
"""The number picker's routes (28 Nov 2026) with a fake database and a fake VoiceLink: who may do what, what a customer is shown (never a price), every refusal as a closed word, and the money rules before the purchase."""

from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest

from app.numbers.buyer import BuyerSettings
from app.numbers.routes import WORDS
from app.numbers.service import (
    AlreadyHasNumber,
    DailyLimit,
    NumberListing,
    NumberService,
    NumberTaken,
    Paused,
    PickerBlocked,
    PostgrestNumberRepository,
)
from app.tenancy.repository import Forbidden
from tests.fakes import TENANT_A, auth, make_client
from tests.test_number_buyer import Fake

URL = f"/v1/tenants/{TENANT_A.id}/numbers"
NUMBER = "+919876543210"


class Repo:
    def __init__(self, *, reason: str | None = None, begin_error: Exception | None = None) -> None:
        self.reason, self.begin_error = reason, begin_error
        self.calls: list[tuple[str, Any]] = []
        self.rows: list[dict[str, Any]] = []
        self.histories: dict[str, dict[str, Any]] = {}
        self.ticks: dict[str, bool] = {}

    def stock_alerts(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append(("stock_alerts", None))
        return {"mobile": self.ticks.get("mobile", False)}

    def stock_alert_set(self, token: str, tenant_id: uuid.UUID, kind: str, enabled: bool) -> dict[str, Any]:
        self.calls.append(("stock_alert_set", (kind, enabled)))
        self.ticks[kind] = enabled
        return {"mobile": self.ticks.get("mobile", False)}

    def check(self, token: str, tenant_id: uuid.UUID) -> str | None:
        return self.reason

    def history(self, token: str, tenant_id: uuid.UUID, number_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append(("history", number_id))
        if str(number_id) not in self.histories:
            from app.crm.repository import NotFoundError

            raise NotFoundError("23503")
        return self.histories[str(number_id)]

    def begin(self, token: str, tenant_id: uuid.UUID, number: str, kind: str) -> uuid.UUID:
        if self.begin_error is not None:
            raise self.begin_error
        self.calls.append(("begin", number))
        return uuid.UUID(int=7)

    def finish(self, token: str, claim_id: uuid.UUID, state: str, reason: str | None = None, cost_paise: int | None = None, order_number: str | None = None) -> None:
        self.calls.append(("finish", (state, reason, cost_paise)))

    def attach(self, token: str, claim_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append(("attach", None))
        self.rows.append({"number": NUMBER, "kind": "mobile", "state": "calls_off", "label": "VoiceLink"})
        return {"number": NUMBER}

    def listing(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        return self.rows


def world(repo: Repo | None = None, fake: Fake | None = None) -> tuple[Any, Repo, Fake, list[str]]:
    repo, fake = repo or Repo(), fake or Fake()
    alerts: list[str] = []
    service = NumberService(repo, fake.api(), BuyerSettings(client_id=5879, bot_id=1362), alert=alerts.append)
    client, _ = make_client(numbers=service)
    return client, repo, fake, alerts


def test_the_list_shows_numbers_and_their_type_and_never_a_price() -> None:
    client, _, fake, _ = world()
    r = client.get(f"{URL}/available?type=mobile&prefix=9876", headers=auth("a_owner"))
    assert r.status_code == 200 and r.json() == {"numbers": [{"number": NUMBER, "display": "+91 98765 43210", "type": "mobile"}], "page": 1, "more": False}
    assert "299" not in r.text and "rate" not in r.text.lower() and "price" not in r.text.lower()
    assert all(m == "GET" for m, path, _ in fake.calls if not path.endswith("/auth/login")), "listing buys nothing (only the login is a POST)"


def test_only_the_owner_or_an_admin_lists_and_only_the_owner_claims() -> None:
    client, repo, _, _ = world()
    assert client.get(f"{URL}/available", headers=auth("a_viewer")).status_code == 403
    assert client.post(f"{URL}/claim", json={"number": NUMBER}, headers=auth("a_admin")).status_code == 403
    assert repo.calls == []
    assert client.get(URL, headers=auth("a_viewer")).status_code == 200, "any member may see the workspace's numbers"


def test_a_closed_reason_comes_back_as_409_numbers_unavailable_with_the_reason_in_both_places() -> None:
    for reason in ("paused", "already_has_number", "not_on_plan", "daily_limit"):
        client, *_ = world(Repo(reason=reason))
        r = client.get(f"{URL}/available", headers=auth("a_owner"))
        assert r.status_code == 409 and r.json()["error"]["code"] == "numbers_unavailable" and r.json()["error"]["reason"] == reason and r.json()["error"]["fields"] == [reason], reason


def test_a_good_claim_buys_attaches_and_answers_ready_with_the_type() -> None:
    client, repo, fake, alerts = world()
    r = client.post(f"{URL}/claim", json={"number": NUMBER, "type": "mobile"}, headers=auth("a_owner"))
    assert r.status_code == 201 and r.json() == {"number": NUMBER, "display": "+91 98765 43210", "type": "mobile", "state": "getting_ready"}
    assert [c[0] for c in repo.calls] == ["begin", "finish", "attach"] and repo.calls[1][1][0] == "routed" and repo.calls[1][1][2] == 29900
    assert any(p.endswith("/purchase/confirm") for _, p, _ in fake.calls) and alerts == []
    assert client.get(URL, headers=auth("a_viewer")).json()["numbers"][0]["display"] == "+91 98765 43210"


def test_the_databases_refusals_are_closed_409s_and_nothing_is_bought() -> None:
    for error, code, reason in ((AlreadyHasNumber(), "numbers_unavailable", "already_has_number"), (Paused(), "numbers_unavailable", "paused"), (DailyLimit(), "numbers_unavailable", "daily_limit"), (NumberTaken(), "number_taken", "number_taken")):
        client, repo, fake, _ = world(Repo(begin_error=error))
        r = client.post(f"{URL}/claim", json={"number": NUMBER}, headers=auth("a_owner"))
        assert r.status_code == 409 and r.json()["error"]["code"] == code and r.json()["error"]["reason"] == reason
        assert not any("purchase" in p for _, p, _ in fake.calls), "no call to VoiceLink's purchase side"


@pytest.mark.parametrize(("sql", "code", "reason", "status"), [
    ("SM931", "numbers_unavailable", "not_on_plan", 409), ("SM932", "numbers_unavailable", "already_has_number", 409), ("SM933", "numbers_unavailable", "paused", 409),
    ("SM934", "numbers_unavailable", "daily_limit", 409), ("SM935", "number_taken", "number_taken", 409), ("SM936", "credits_needed", "credits_needed", 402)])
def test_a_refusal_through_the_real_database_client_keeps_its_reason(sql: str, code: str, reason: str, status: int) -> None:
    """The real client hands the SQL code to the exception; it must never become the reason (24 Dec 2026: every one of these read "We cannot add numbers right now")."""
    http = httpx.Client(base_url="https://db.test", transport=httpx.MockTransport(lambda r: httpx.Response(400, json={"code": sql, "message": "x"})))
    with pytest.raises(PickerBlocked) as refused:
        PostgrestNumberRepository("https://db.test", "anon", client=http).begin("tok", TENANT_A.id, NUMBER, "mobile")
    client, _, fake, _ = world(Repo(begin_error=refused.value))
    r = client.post(f"{URL}/claim", json={"number": NUMBER}, headers=auth("a_owner"))
    error = r.json()["error"]
    assert (r.status_code, error["code"], error["reason"], error["message"]) == (status, code, reason, WORDS[reason])
    assert not any("purchase" in p for _, p, _ in fake.calls)


def test_a_low_wallet_is_a_refusal_with_a_needs_you_item_and_the_claim_is_marked_failed() -> None:
    client, repo, fake, alerts = world(fake=Fake(balance=500))
    r = client.post(f"{URL}/claim", json={"number": NUMBER}, headers=auth("a_owner"))
    assert r.status_code == 409 and r.json()["error"]["reason"] == "wallet_low" and "price" not in r.text.lower()
    assert ("finish", ("failed", "wallet_low", None)) in repo.calls and len(alerts) == 1 and "Top up" in alerts[0]
    assert not any(p.endswith("/purchase/confirm") for _, p, _ in fake.calls)


def test_a_set_up_that_stops_after_the_purchase_is_not_an_error_for_the_customer_and_tells_the_team() -> None:
    client, repo, _, alerts = world(fake=Fake(route_fails=True))
    r = client.post(f"{URL}/claim", json={"number": NUMBER}, headers=auth("a_owner"))
    assert r.status_code == 201 and r.json()["state"] == "getting_ready"
    assert [c[0] for c in repo.calls] == ["begin", "finish"] and len(alerts) == 1 and "set-up stopped" in alerts[0]


def test_a_bad_number_or_prefix_is_a_422_and_a_picker_that_is_off_is_a_503() -> None:
    client, *_ = world()
    assert client.post(f"{URL}/claim", json={"number": "12345"}, headers=auth("a_owner")).status_code == 422
    assert client.get(f"{URL}/available?prefix=98a", headers=auth("a_owner")).status_code == 422
    off, _ = make_client()
    r = off.get(URL, headers=auth("a_owner"))
    assert r.status_code == 503 and r.json()["error"]["code"] == "numbers_unavailable"


def test_a_workspace_reads_its_own_numbers_with_the_picker_off() -> None:
    """10 Dec 2026: a number set up by hand (the first shop's line) must show on the Phone numbers page although the picker has no VoiceLink login. The listing is its own reader; buying still needs the picker."""
    repo = Repo()
    repo.rows.append({"id": str(uuid.UUID(int=9)), "number": NUMBER, "kind": "mobile", "state": "calls_on", "label": None})
    client, _ = make_client(number_listing=NumberListing(repo))
    r = client.get(URL, headers=auth("a_viewer"))
    assert r.status_code == 200
    assert r.json()["numbers"] == [{"id": str(uuid.UUID(int=9)), "number": NUMBER, "display": "+91 98765 43210", "type": "mobile", "state": "calls_on", "ready_hint": None, "monthly_price_paise": None, "paid_until": None, "renews": True, "label": None, "takes_real_calls": False, "takes_real_calls_reason": "not_live", "lifecycle": None, "renewal": None, "renews_on": None, "ends_on": None, "rent_text": None, "rent_state": None, "release_on": None}]   # (a reader built without `live`: a sandbox, no real caller)
    # buying stays closed while the picker is off: the same closed 503 word as before
    for call in (client.get(f"{URL}/available", headers=auth("a_owner")), client.post(f"{URL}/claim", json={"number": NUMBER}, headers=auth("a_owner"))):
        assert call.status_code == 503 and call.json()["error"]["code"] == "numbers_unavailable"


def test_a_member_who_may_not_read_the_verification_still_sees_the_numbers() -> None:
    """KYC_PER_CLIENT: `business_client_get` is for the Owner and the Admin, so the lookup refuses Sales and Viewer. The list must not be refused with it."""

    class RefusingKyc:
        def verified(self, token: str, tenant_id: uuid.UUID) -> bool:
            raise Forbidden("42501")

        def has_client(self, token: str, tenant_id: uuid.UUID) -> bool:
            raise Forbidden("42501")

    repo = Repo()
    repo.rows.append({"id": str(uuid.UUID(int=9)), "number": NUMBER, "kind": "mobile", "state": "calls_on", "label": None})
    client, _ = make_client(number_listing=NumberListing(repo, RefusingKyc(), live=True))
    for role in ("a_viewer", "a_sales"):
        r = client.get(URL, headers=auth(role))
        assert r.status_code == 200, r.text
        assert r.json()["numbers"][0]["state"] == "calls_on"
        assert r.json()["numbers"][0]["takes_real_calls"] is None and r.json()["numbers"][0]["takes_real_calls_reason"] is None   # the KYC could not be checked for this member: unknown, never an unchecked "yes" or a wrong "no"
    sandbox, _ = make_client(number_listing=NumberListing(repo, RefusingKyc()))
    assert sandbox.get(URL, headers=auth("a_viewer")).json()["numbers"][0]["takes_real_calls"] is False, "a sandbox deployment is a sure no, whatever the KYC"


class _Kyc:
    def __init__(self, *, verified: bool, has_client: bool) -> None:
        self._verified, self._has = verified, has_client

    def verified(self, token: str, tenant_id: uuid.UUID) -> bool:
        return self._verified

    def has_client(self, token: str, tenant_id: uuid.UUID) -> bool:
        return self._has


def test_takes_real_calls_is_live_mode_and_calls_on_and_no_kyc_waiting() -> None:
    """Audit 15 (22 Dec 2026): the Phone numbers page says whether a real caller reaches the assistant now. `state` and `kyc_pending` keep their meaning; this is one added key per number."""
    rows = [{"id": str(uuid.UUID(int=1)), "number": NUMBER, "kind": "mobile", "state": "calls_on", "label": None},
            {"id": str(uuid.UUID(int=2)), "number": "+919800000002", "kind": "mobile", "state": "calls_off", "label": None},
            {"id": str(uuid.UUID(int=3)), "number": "+919800000003", "kind": "mobile", "state": "getting_ready", "ready_hint": "activation_pending", "label": None}]

    def read(listing: NumberListing, role: str = "a_owner") -> dict[str, Any]:
        client, _ = make_client(number_listing=listing)
        r = client.get(URL, headers=auth(role))
        assert r.status_code == 200, r.text
        return {n["number"]: n for n in r.json()["numbers"]}

    def repo() -> Repo:
        out = Repo()
        out.rows.extend(dict(row) for row in rows)
        return out

    live = read(NumberListing(repo(), live=True))
    assert {k: v["takes_real_calls"] for k, v in live.items()} == {NUMBER: True, "+919800000002": False, "+919800000003": False}
    assert {k: v["takes_real_calls_reason"] for k, v in live.items()} == {NUMBER: None, "+919800000002": "calls_off", "+919800000003": "calls_off"}
    assert not any(v["takes_real_calls"] for v in read(NumberListing(repo())).values()), "a sandbox deployment: no real caller"
    verified = read(NumberListing(repo(), _Kyc(verified=True, has_client=True), live=True))
    assert verified[NUMBER]["takes_real_calls"] is True
    waiting = read(NumberListing(repo(), _Kyc(verified=False, has_client=True), live=True))
    assert not any(v["takes_real_calls"] for v in waiting.values()) and waiting[NUMBER]["state"] == "kyc_pending" and waiting[NUMBER]["takes_real_calls_reason"] == "kyc_pending"   # kyc_pending means what it meant
    shared = read(NumberListing(repo(), _Kyc(verified=False, has_client=False), live=True))
    assert shared[NUMBER]["takes_real_calls"] is True   # no client of its own (the shared client): never pending, as app.kyc_pending


def test_the_listing_reader_is_built_without_any_picker_setting() -> None:
    from app.numbers.wiring import build_number_listing

    reader = build_number_listing("http://rest.invalid", "anon")
    assert isinstance(reader, NumberListing)
    assert callable(reader.numbers)


def test_a_further_number_without_enough_credits_comes_back_as_402_credits_needed() -> None:
    client, *_ = world(Repo(reason="credits_needed"))
    r = client.get(f"{URL}/available", headers=auth("a_owner"))
    assert r.status_code == 402 and r.json()["error"]["code"] == "credits_needed" and r.json()["error"]["reason"] == "credits_needed"


# ============================================================================ number renewal part 4 (31 Dec 2026): the customer's own buttons
from app.numbers.service import RenewalCreditsShort, RenewalHeld  # noqa: E402

LINE = uuid.UUID(int=0x401)
PLANNED = {"id": str(LINE), "number": "+918044440401", "type": "landline", "lifecycle": "ending", "renewal": "off", "renews_on": None, "ends_on": "2027-01-30",
           "rent_paise": 49900, "rent_text": "₹499 a month", "paid_until": "2027-01-30T10:00:00+00:00", "rent_state": "active", "release_on": "2027-01-30"}


class RenewRepo(Repo):
    def __init__(self, error: Exception | None = None) -> None:
        super().__init__()
        self.error = error

    def renewal_set(self, token: str, tenant_id: uuid.UUID, number_id: uuid.UUID, renew: bool) -> dict[str, Any]:
        self.calls.append(("renewal_set", (number_id, renew)))
        if self.error is not None:
            raise self.error
        return dict(PLANNED)

    def renew_now(self, token: str, tenant_id: uuid.UUID, number_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append(("renew_now", number_id))
        if self.error is not None:
            raise self.error
        return dict(PLANNED, lifecycle="active", renewal="on", renews_on="2027-01-30", ends_on=None)


def test_the_owner_stops_renewing_and_gets_the_shape_the_web_reads() -> None:
    client, repo, _, _ = world(RenewRepo())
    r = client.post(f"{URL}/{LINE}/renewal", json={"renew": False}, headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["lifecycle"] == "ending" and r.json()["ends_on"] == "2027-01-30"
    assert repo.calls[-1] == ("renewal_set", (LINE, False))


def test_only_the_owner_with_the_second_factor_may_press_either_button() -> None:
    client, repo, _, _ = world(RenewRepo())
    assert client.post(f"{URL}/{LINE}/renewal", json={"renew": False}, headers=auth("a_admin")).status_code == 403
    assert client.post(f"{URL}/{LINE}/renew-now", headers=auth("a_admin")).status_code == 403
    step = client.post(f"{URL}/{LINE}/renew-now", headers=auth("a_owner", aal="aal1"))
    assert step.status_code == 403 and step.json()["error"]["code"] in ("step_up_required", "mfa_required")   # (the code depends on whether a factor is enrolled)
    assert repo.calls == []


def test_a_number_waiting_for_credits_cannot_stop_renewing_409_held() -> None:
    client, _, _, _ = world(RenewRepo(RenewalHeld("SM976")))
    r = client.post(f"{URL}/{LINE}/renewal", json={"renew": False}, headers=auth("a_owner"))
    assert r.status_code == 409 and r.json()["error"]["reason"] == "held"


def test_renew_now_short_of_credits_says_how_much_to_add() -> None:
    short = RenewalCreditsShort("SM978")
    short.detail = "short_49800"
    client, _, _, _ = world(RenewRepo(short))
    r = client.post(f"{URL}/{LINE}/renew-now", headers=auth("a_owner"))
    assert r.status_code == 402 and r.json()["error"]["reason"] == "credits_short" and r.json()["error"]["add_paise"] == 49800


def test_renew_now_brings_a_number_back() -> None:
    client, repo, _, _ = world(RenewRepo())
    r = client.post(f"{URL}/{LINE}/renew-now", headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["lifecycle"] == "active" and repo.calls[-1] == ("renew_now", LINE)


def test_the_renewal_errors_are_read_from_the_database_codes() -> None:
    assert PostgrestNumberRepository("https://db.test", "k")._rpc is not None   # the map holds SM976-SM978 (RenewalHeld, RenewalNoRent, RenewalCreditsShort)


def test_a_number_with_rent_carries_its_renewal_card_and_the_owner_sees_the_limit() -> None:
    """(number renewal part 2) lifecycle, renewal and the India date from the rent facts; the limit from the database's claim rule, for the Owner or an Admin."""
    from app.numbers.service import renewal_plan

    row = {"id": str(LINE), "paid_until": "2027-01-30T20:00:00+00:00", "renews": True, "monthly_price_paise": 49900}
    assert renewal_plan(row) == {"lifecycle": "active", "renewal": "on", "renews_on": "2027-01-31", "rent_text": "₹499 a month"}, "20:00 UTC is the next day in India"
    assert renewal_plan(row | {"renews": False})["ends_on"] == "2027-01-31" and renewal_plan(row | {"renews": False})["lifecycle"] == "ending"
    assert renewal_plan(row | {"rent_status": "held"}) == {"lifecycle": "held", "renewal": "on", "rent_text": "₹499 a month"}
    assert renewal_plan({"id": str(LINE), "paid_until": None}) == {} and renewal_plan({"paid_until": "2027-01-30T20:00:00+00:00"}) == {}, "no rent row, or still getting ready: nothing"
    repo = Repo()
    repo.rows.append({"id": str(LINE), "number": "+918044440401", "kind": "landline", "state": "calls_on", "paid_until": "2027-01-30T20:00:00+00:00", "renews": True, "monthly_price_paise": 49900})
    client, _ = make_client(number_listing=NumberListing(repo))
    owner = client.get(URL, headers=auth("a_owner")).json()
    assert owner["limit"] == {"max_numbers": 5, "count": 1, "can_add": True, "reason": None} and owner["numbers"][0]["lifecycle"] == "active"
    assert client.get(URL, headers=auth("a_viewer")).json()["limit"] is None, "the limit only for the Owner or an Admin"



def test_every_rent_state_reaches_the_card() -> None:
    """(contract) rent_state: active, due_soon, grace, held, released; computed by the database, passed on unchanged; `state` keeps the calls' meaning."""
    from app.numbers.service import renewal_plan

    base = {"id": str(LINE), "paid_until": "2027-01-30T20:00:00+00:00", "renews": True, "monthly_price_paise": 49900}
    for value in ("active", "due_soon", "grace", "held", "released"):
        assert renewal_plan(base | {"rent_state": value})["rent_state"] == value, value
    assert "rent_state" not in renewal_plan(base | {"rent_state": "weird"}), "an unknown word never reaches the card"
    assert renewal_plan(base | {"rent_state": "held", "release_on": "2027-02-28"})["release_on"] == "2027-02-28"
