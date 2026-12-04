"""The Owner chooses WHICH Google calendar the visits go to (connectors v2, migration 20261231997600): who may, a calendar the account cannot see is refused before anything changes, NEW visits go to the
chosen calendar while events already written stay (and are still moved or cancelled) where they are, busy times come from the chosen calendar only, Test reads it, and the real Google client builds the
right addresses. A fake Google and an in-memory database; the database's own rules are pgTAP 336."""

# ruff: noqa: E501

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import httpx
import pytest

from app.google_calendar.google import GoogleError, HttpGoogle
from app.google_calendar.sync import event_id_for
from tests.test_google_calendar import TENANT, T, World, soon

CAL = "visits@group.calendar.google.com"


@pytest.fixture
def w() -> World:
    return World()


def choose(w: World, calendar_id: str = CAL, name: str | None = "Stack19 visits", user: str = "a_owner") -> Any:
    body: dict[str, Any] = {"calendar_id": calendar_id}
    if name is not None:
        body["calendar_name"] = name
    return w.call("PUT", T + "/calendar", user, body)


# ------------------------------------------------------------------------------------------------ the door
def test_only_the_owner_may_choose_and_the_body_is_checked(w: World) -> None:
    w.connect()
    w.google.known_calendars.add(CAL)
    for user in ("a_admin", "a_sales", "a_viewer"):
        assert choose(w, user=user).status_code == 403, user
    assert choose(w, user="b_owner").status_code in (403, 404)
    assert w.client.put(T + "/calendar", json={"calendar_id": CAL}).status_code == 401
    for bad in ({"calendar_id": "not an id"}, {"calendar_id": ""}, {"calendar_id": CAL, "extra": 1}, {"calendar_id": 5}, {}, {"calendar_id": "x@y"}, {"calendar_id": CAL, "calendar_name": ""}):
        assert w.call("PUT", T + "/calendar", "a_owner", bad).status_code == 422, bad
    assert "choose" not in w.db.calls, "nothing reached the database"
    assert choose(w).status_code == 200


def test_not_connected_is_the_usual_409(w: World) -> None:
    w.google.known_calendars.add(CAL)
    got = choose(w)
    assert got.status_code == 409 and got.json()["error"]["code"] == "google_calendar_not_connected"


def test_a_calendar_the_account_cannot_see_is_refused_before_anything_changes(w: World) -> None:
    w.connect()
    got = choose(w)   # CAL is not in known_calendars
    assert got.status_code == 422 and got.json()["error"]["code"] == "calendar_not_found"
    assert "choose" not in w.db.calls and w.db.rows[TENANT].get("calendar_id", "primary") == "primary"


def test_choosing_makes_the_status_say_which_calendar_and_primary_is_the_way_back(w: World) -> None:
    w.connect()
    w.google.known_calendars.add(CAL)
    got = choose(w)
    assert got.status_code == 200 and got.json()["calendar_id"] == CAL and got.json()["calendar_name"] == "Stack19 visits" and got.json()["configured"] is True
    assert w.call("GET", T + "/status", "a_viewer").json()["calendar_id"] == CAL
    back = choose(w, "primary", None)
    assert back.status_code == 200 and back.json()["calendar_id"] == "primary" and ("freebusy", "primary") not in w.google.calendar_calls, "primary is never probed"


def test_a_revoked_permission_while_choosing_says_connect_again(w: World) -> None:
    w.connect()
    w.google.known_calendars.add(CAL)
    w.google.refresh_tokens.clear()
    got = choose(w)
    assert got.status_code == 409 and got.json()["error"]["code"] == "google_calendar_needs_reconnect"


# ------------------------------------------------------------------------------------------------ the worker follows the choice
def test_a_new_visit_goes_to_the_chosen_calendar_not_the_primary_one(w: World) -> None:
    w.connect()
    w.google.known_calendars.add(CAL)
    choose(w)
    vid = w.db.add_visit(TENANT, start=soon(24))
    w.tick()
    eid = event_id_for(vid)
    assert eid in w.google.other_events[CAL] and eid not in w.google.events
    assert ("insert_event", CAL) in w.google.calendar_calls and w.db.events[(TENANT, vid)]["calendar_id"] == CAL


def test_an_event_written_before_the_choice_is_still_moved_and_cancelled_in_its_own_calendar(w: World) -> None:
    w.connect()
    w.google.known_calendars.add(CAL)
    old = w.db.add_visit(TENANT, start=soon(24))
    w.tick()
    eid = event_id_for(old)
    assert eid in w.google.events and w.db.events[(TENANT, old)]["calendar_id"] == "primary"
    choose(w)
    w.db.touch(old, starts_at=soon(48), ends_at=soon(48) + dt.timedelta(minutes=45))
    w.tick()
    assert w.google.events[eid]["start"]["dateTime"] and eid not in w.google.other_events.get(CAL, {}), "the move reached the old calendar, nothing was created in the new one"
    w.db.touch(old, status="cancelled")
    w.tick()
    assert w.google.events[eid]["status"] == "cancelled" and w.db.events[(TENANT, old)]["state"] == "deleted"
    assert not w.google.other_events.get(CAL), "the chosen calendar never saw the old visit"


def test_busy_times_come_from_the_chosen_calendar_and_events_in_the_old_one_do_not_free_them(w: World) -> None:
    w.connect()
    w.google.known_calendars.add(CAL)
    w.call("PUT", T + "/settings", "a_owner", {"write_events": True, "block_busy": True})
    old = w.db.add_visit(TENANT, start=soon(30))   # written to the primary calendar first
    w.tick()
    assert old is not None
    primary_busy = (soon(60), soon(61))
    chosen_busy = (soon(30), soon(31))   # the same hour as our old visit, but in the chosen calendar
    w.google.foreign_busy = [primary_busy]
    w.google.other_foreign_busy[CAL] = [chosen_busy]
    choose(w)
    assert w.db.busy.get(TENANT, []) == [], "the old calendar's busy blocks are dropped at once"
    w.tick()
    assert w.db.busy[TENANT] == [chosen_busy], "only the chosen calendar's busy time, and our old visit (in another calendar) does not make it free"
    assert w.google.stopped, "the old push channel was stopped at Google"
    assert all(cal == CAL for method, cal in w.google.calendar_calls[-3:] if method in ("freebusy", "watch"))


# ------------------------------------------------------------------------------------------------ Test it
def test_test_it_reads_the_chosen_calendar_and_names_one_that_has_gone(w: World) -> None:
    w.connect()
    w.google.known_calendars.add(CAL)
    choose(w)
    ok = w.call("POST", T + "/test", "a_owner")
    assert ok.json() == {"ok": True, "reason": None} and ("freebusy", CAL) in w.google.calendar_calls
    w.google.known_calendars.discard(CAL)   # unshared with this account later
    gone = w.call("POST", T + "/test", "a_owner")
    assert gone.json() == {"ok": False, "reason": "calendar_not_found"}


# ------------------------------------------------------------------------------------------------ the real client
def test_the_real_client_builds_the_calendar_address_and_reads_a_not_found_calendar() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        path = request.url.raw_path.decode()
        if path.endswith("/freeBusy"):
            asked = json.loads(request.content)["items"][0]["id"]
            if asked == "gone@group.calendar.google.com":
                return httpx.Response(200, json={"calendars": {asked: {"errors": [{"domain": "global", "reason": "notFound"}], "busy": []}}})
            return httpx.Response(200, json={"calendars": {asked: {"busy": [{"start": "2026-11-20T04:30:00Z", "end": "2026-11-20T05:00:00Z"}]}}})
        if "/events" in path and request.method == "POST":
            return httpx.Response(200, json={"id": "abcde", "organizer": {"email": "o@example.test"}})
        if "/events/" in path and request.method == "GET":
            return httpx.Response(404, json={"error": {"errors": [{"reason": "notFound"}]}})
        return httpx.Response(500)

    g = HttpGoogle("fake-client-id", "fake-client-secret", client=httpx.Client(transport=httpx.MockTransport(handler)))
    start, end = dt.datetime(2026, 11, 20, tzinfo=dt.UTC), dt.datetime(2026, 12, 20, tzinfo=dt.UTC)
    assert g.freebusy("tok", start, end, CAL) == [(dt.datetime(2026, 11, 20, 4, 30, tzinfo=dt.UTC), dt.datetime(2026, 11, 20, 5, tzinfo=dt.UTC))]
    with pytest.raises(GoogleError) as gone:
        g.freebusy("tok", start, end, "gone@group.calendar.google.com")
    assert gone.value.code == "not_found"
    g.insert_event("tok", "abcde", {"summary": "x"}, CAL)
    assert g.get_event("tok", "abcde", CAL) is None
    paths = [r.url.raw_path.decode().split("?")[0] for r in seen]   # raw_path carries the query string
    assert any(p.startswith("/calendar/v3/calendars/visits%40group.calendar.google.com/events") and not p.endswith("/events/abcde") for p in paths), paths
    assert any(p.endswith("/calendars/visits%40group.calendar.google.com/events/abcde") for p in paths), "the @ is sent as %40, never raw"
    g.insert_event("tok", "abcde", {"summary": "x"})
    assert any("/calendars/primary/events" in r.url.raw_path.decode() for r in seen[-1:]), "no calendar given: primary, as before"
