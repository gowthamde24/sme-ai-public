"""The shop's Google Maps link (22 Dec 2026): the link rule (the API and the database CHECK hold the same pattern), PATCH /workspace/profile refusing anything else with 422 maps_url_invalid, the location-request
detector (five language forms, and what must NOT trigger it), the fixed reply's words, the automatic WhatsApp reply using it through the same outbox call, and the notes "Try it" box showing the same words.
Fake repositories only; no database, no network, no model. All data is invented."""

# ruff: noqa: E501

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.autoreply import location
from app.autoreply.drafter import Draft, parse
from app.autoreply.runner import AutoReplyRunner
from app.tenancy.repository import RepositoryError, TokenRejected
from app.workspace.maps_link import FORBIDDEN, PATTERN, is_maps_url
from tests.fakes import TENANT_A, auth, make_client
from tests.test_dt_first_run import FakeBusiness
from tests.test_dy_auto_reply import CONTEXT, FakeDrafter, FakeRepo

ROOT = Path(__file__).resolve().parents[3]
BASE = f"/v1/tenants/{TENANT_A.id}"
CLEARED: dict[str, str | None] = {"maps_url": None}
LINK = "https://maps.app.goo.gl/AbCdEf123XyZ"
PLACE: dict[str, Any] = {"name": "Example Silks", "town": "Exampletown", "address_line": "4-5 Example Road", "area": "Market Street", "pincode": "500001", "maps_url": LINK,
                         "hours": {"weekly": {d: {"open": "10:00", "close": "20:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}}}
CALLING = {"days": [1, 2, 3, 4, 5, 6], "from_minute": 600, "to_minute": 1200}   # the outgoing calling hours: never the shop's

EXAMPLES = json.loads((ROOT / "packages/contracts/maps_url_examples.json").read_text(encoding="utf-8"))   # shared with the web and pgTAP 443
GOOD_LINKS = [e["url"] for e in EXAMPLES["accepted"]]
BAD_LINKS = [e["url"] for e in EXAMPLES["refused"]]


# ---- 5a: the link rule ------------------------------------------------------------------------------------------------------------------------------


def test_pgtap_runs_every_shared_example_against_the_check() -> None:
    sql = (ROOT / "supabase/tests/database/443_maps_link.test.sql").read_text(encoding="utf-8")
    for kind, expected in (("accepted", "true"), ("refused", "false")):
        for e in EXAMPLES[kind]:
            assert f"pg_temp.ok_url('{e['url'].encode().hex()}'), {expected}," in sql, (kind, e["why"])
    assert len(EXAMPLES["accepted"]) >= 12 and len(EXAMPLES["refused"]) >= 12


@pytest.mark.parametrize("url", GOOD_LINKS)
def test_a_google_maps_link_is_accepted(url: str) -> None:
    assert is_maps_url(url)


@pytest.mark.parametrize("url", BAD_LINKS)
def test_anything_else_is_refused(url: str) -> None:
    assert not is_maps_url(url)


def test_the_database_check_holds_the_same_pattern() -> None:
    sql = (ROOT / "supabase/migrations/20261231998680_maps_link.sql").read_text(encoding="utf-8")
    found = re.search(r"maps_url ~ '((?:[^']|'')*)'", sql)
    assert found is not None and found.group(1).replace("''", "'") == PATTERN
    assert "char_length(maps_url) <= 500" in sql and "text_is_clean(maps_url)" in sql
    assert f"maps_url !~* '{FORBIDDEN}'" in sql, "the redirect / dot-step / encoded-form refusal is the same in the CHECK"


def world() -> tuple[Any, FakeBusiness]:
    repo = FakeBusiness()
    client, _ = make_client(workspace=repo)
    return client, repo


def test_the_owner_saves_reads_and_clears_the_link() -> None:
    client, repo = world()
    h = auth("a_owner")
    assert "maps_url" not in repo.row and client.get(f"{BASE}/workspace/profile", headers=h).json()["maps_url"] is None, "an unset link reads as null (the database leaves the key out)"
    r = client.patch(f"{BASE}/workspace/profile", json={"maps_url": f"  {LINK}  "}, headers=h)
    assert r.status_code == 200 and repo.calls[-1] == ("save_business", {"maps_url": LINK}) and r.json()["maps_url"] == LINK
    assert client.get(f"{BASE}/workspace/profile", headers=auth("a_viewer")).json()["maps_url"] == LINK, "any member reads it, next to address_line"
    assert client.patch(f"{BASE}/workspace/profile", json={"maps_url": None}, headers=h).status_code == 200 and repo.calls[-1] == ("save_business", CLEARED)
    assert client.patch(f"{BASE}/workspace/profile", json={"maps_url": ""}, headers=h).status_code == 200 and repo.calls[-1] == ("save_business", CLEARED), "an emptied field clears it"


@pytest.mark.parametrize("url", [u for u in BAD_LINKS if u])
def test_a_bad_link_is_a_422_maps_url_invalid_and_nothing_is_saved(url: str) -> None:
    client, repo = world()
    r = client.patch(f"{BASE}/workspace/profile", json={"maps_url": url}, headers=auth("a_owner"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "maps_url_invalid" and r.json()["error"]["fields"] == ["maps_url"]
    assert not repo.calls


def test_only_the_owner_sets_the_link() -> None:
    client, repo = world()
    for user in ("a_admin", "a_sales", "a_viewer"):
        assert client.patch(f"{BASE}/workspace/profile", json={"maps_url": LINK}, headers=auth(user)).status_code == 403, user
    assert client.patch(f"{BASE}/workspace/profile", json={"maps_url": LINK}, headers=auth("b_owner")).status_code == 404
    assert not repo.calls


# ---- 5b: the detector -------------------------------------------------------------------------------------------------------------------------------

POSITIVE = [
    # English
    "send location", "Send me your shop location please", "What is your address?", "where is the shop", "Where are you located?", "location pls", "address?", "Can you share the google maps link",
    "how to reach your shop", "shop address", "Please share your location",
    # Telugu in Latin letters
    "location pampandi", "shop ekkada undi", "address cheppandi", "meeru ekkada unnaru", "mee shop address", "namaskaram andi, shop ekkada undi",
    # Hindi in Latin letters, and a greeting with polite words
    "location bhejo", "address batao", "where is shop", "Hi, location please", "नमस्ते जी, दुकान का पता भेजिए",
    # review round 2
    "dukaan kahan hai", "आप कहाँ हैं", "लोकेशन", "లొకేషన్", "అడ్రస్", "మీ షాప్ ఎక్కడ", "ವಿಳಾಸ", "location please 🙏", "what’s your address", "nimma shop ellide",
    # Telugu
    "లొకేషన్ పంపండి", "షాప్ ఎక్కడ ఉంది?", "మీ అడ్రస్ చెప్పండి",
    # Hindi
    "लोकेशन भेजो", "दुकान कहाँ है?", "आपकी दुकान का पता बताइए",
    # Kannada
    "ಲೊಕೇಶನ್ ಕಳುಹಿಸಿ", "ಅಂಗಡಿ ಎಲ್ಲಿದೆ?", "ನಿಮ್ಮ ವಿಳಾಸ ಹೇಳಿ",
]
NEGATIVE = [
    "where is my order", "where is my saree", "send photos", "send price list", "my address is 12 Main Road", "Here is my location", "I am at the bus stand",
    "https://maps.app.goo.gl/CustomerOwnPin", "maps.google.com/?q=customer", "please deliver to my location", "naa address pampistanu", "nenu bus stand lo unnanu",
    "saree ekkada undi", "ekkada", "parcel ekkada undi", "మా ఇంటి అడ్రస్ పంపుతాను", "मेरा पता नोट करो", "पता नहीं", "ನನ್ನ ವಿಳಾಸ ಕಳುಹಿಸುತ್ತೇನೆ",
    "hi", "Hello", "good morning", "namaskaram", "నమస్కారం", "नमस्ते", "ನಮಸ್ಕಾರ", "Do you open on Sunday?", "what is the price of the location saree", "Send location and price",
    "location " + "please tell me more about the collection " * 5,
    # review C (22 Dec): the WHOLE message must be the location question
    "आप कहाँ डिलीवर करते हैं", "ನೀವು ಎಲ್ಲಿ ತಲುಪಿಸುತ್ತೀರಿ", "shop ekkada undi, silk blouse undha", "shop lo stock ekkada undi", "మీ షాప్ లో పట్టు ఎక్కడ దొరుకుతుంది", "I need to update address",
    "don't send location", "share your bank address", "address of your Hyderabad branch", "send location of the other branch", "where is the shop, I am coming tomorrow", "location? and do you have silk",
    # review round 2: the counter-examples
    "आप कहाँ हैं? मेरा ऑर्डर कहाँ है", "लोकेशन मत भेजो", "నా అడ్రస్ మార్చండి", "ವಿಳಾಸ ಬದಲಾಯಿಸಿ", "dukaan kahan hai, saree hai?", "don’t send location", "🙏", "లొకేషన్ మార్చండి", "aap kahan ho, order kab aayega",
]


@pytest.mark.parametrize("text", POSITIVE)
def test_a_clear_location_request_is_seen_in_every_language_form(text: str) -> None:
    assert location.asks_for_location(text), text


@pytest.mark.parametrize("text", NEGATIVE)
def test_what_is_not_a_location_request_is_left_alone(text: str) -> None:
    assert not location.asks_for_location(text), text


# ---- 5b: the fixed words ----------------------------------------------------------------------------------------------------------------------------


def test_the_reply_is_the_address_the_hours_and_the_saved_link() -> None:
    got = location.reply_for("send location", PLACE)
    assert got is not None and got.language == "en" and got.gloss_en is None
    assert got.text == f"Our shop address: 4-5 Example Road, Market Street, Exampletown - 500001\nTimings: Monday - Saturday, 10 AM - 8 PM\nClosed: Sunday\nGoogle Maps: {LINK}"


@pytest.mark.parametrize(("text", "lang", "word"), [("లొకేషన్ పంపండి", "te", "మా shop address"), ("लोकेशन भेजो", "hi", "हमारी shop का address"), ("ಲೊಕೇಶನ್ ಕಳುಹಿಸಿ", "kn", "ನಮ್ಮ shop address"), ("shop ekkada undi", "en", "Our shop address")])
def test_the_reply_is_in_the_customers_script_with_an_english_gloss(text: str, lang: str, word: str) -> None:
    got = location.reply_for(text, PLACE)
    assert got is not None and got.language == lang and word in got.text and got.text.endswith(LINK)
    assert (got.gloss_en is None) == (lang == "en") and (got.gloss_en is None or got.gloss_en.startswith("Our shop address"))


def test_no_link_a_bad_link_or_an_unsure_message_gives_no_fixed_reply() -> None:
    assert location.reply_for("send location", {**PLACE, "maps_url": None}) is None
    assert location.reply_for("send location", {**PLACE, "maps_url": "https://example.com/maps"}) is None, "a stored value is checked again before it is sent"
    assert location.reply_for("where is my order", PLACE) is None
    assert location.reply_for("send location", None) is None


def test_without_an_address_or_hours_the_link_still_goes() -> None:
    got = location.reply_for("location?", {"maps_url": LINK, "hours": None})
    assert got is not None and got.text == f"Here is our shop on Google Maps: {LINK}"
    week = {d: {"open": "09:30", "close": "21:30"} for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}
    assert location.hours_text({"weekly": week}, "te") == "ప్రతి రోజు, 9:30 AM - 9:30 PM"
    for language in ("en", "te", "hi", "kn"):   # the outgoing calling hours are never said as opening hours
        assert location.hours_text(CALLING, language) is None  # type: ignore[arg-type]


def test_the_model_still_may_not_write_a_link() -> None:
    import json

    assert parse(json.dumps({"text": f"Here is our location: {LINK}", "gloss_en": "x" * 5, "confidence": 0.9, "wants_person": False}), "en") is None


# ---- 5b: the automatic reply ------------------------------------------------------------------------------------------------------------------------


class PlaceRepo(FakeRepo):
    def __init__(self, items: list[dict[str, Any]], place: dict[str, Any] | Exception | None = None, refuse: bool = False) -> None:
        super().__init__(items, refuse=refuse)
        self.place, self.reads = place, 0

    def shop_place(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self.reads += 1
        if isinstance(self.place, Exception):
            raise self.place
        return dict(self.place or {})


def ask(text: str) -> dict[str, Any]:
    return {**CONTEXT, "enquiry_id": str(uuid.uuid4()), "tenant_id": str(TENANT_A.id), "lead_id": None, "text": text}


MODEL = Draft("Thank you, the owner will reply.", "en", "Thank you.", 0.9, False)


def test_a_location_request_gets_the_fixed_reply_through_the_same_outbox_call_and_the_model_is_not_asked() -> None:
    repo, drafter = PlaceRepo([ask("location pampandi")], PLACE), FakeDrafter(MODEL)
    result = AutoReplyRunner(repo, drafter).run("tok")
    assert (result.answered, result.held, result.skipped) == (1, 0, 0) and drafter.asked == []
    (_, text, language, gloss, hold) = repo.submitted[0]
    assert text.endswith(LINK) and "4-5 Example Road" in text and "Monday - Saturday" in text and language == "en" and gloss is None and hold is False


def test_the_database_still_decides_a_held_or_refused_message() -> None:
    class Holding(PlaceRepo):
        def submit(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None, hold: bool) -> dict[str, Any]:
            self.submitted.append((enquiry_id, text, language, gloss_en, hold))
            return {"outcome": "submitted", "message": {"status": "needs_approval"}}

    assert AutoReplyRunner(Holding([ask("send location")], PLACE), FakeDrafter(MODEL)).run("tok").held == 1, "a message the outbox holds (switches, flags) waits for a person"
    refused = PlaceRepo([ask("send location")], PLACE, refuse=True)
    assert AutoReplyRunner(refused, FakeDrafter(MODEL)).run("tok").skipped == 1, "not pending any more (replies off, STOP, window): nothing else is sent"
    assert len(refused.submitted) == 1


@pytest.mark.parametrize("place", [{**PLACE, "maps_url": None}, RepositoryError("down")])
def test_no_saved_link_or_a_failed_read_takes_the_usual_path_unchanged(place: Any) -> None:
    repo, drafter = PlaceRepo([ask("send location")], place), FakeDrafter(MODEL)
    AutoReplyRunner(repo, drafter).run("tok")
    assert drafter.asked == ["send location"] and repo.submitted[0][1] == MODEL.text


def test_an_ordinary_message_never_reads_the_place_and_a_rejected_token_stops_the_run() -> None:
    repo, drafter = PlaceRepo([ask("where is my saree")], PLACE), FakeDrafter(MODEL)
    AutoReplyRunner(repo, drafter).run("tok")
    assert repo.reads == 0 and drafter.asked == ["where is my saree"]
    with pytest.raises(TokenRejected):
        AutoReplyRunner(PlaceRepo([ask("send location")], TokenRejected("expired")), FakeDrafter(MODEL)).run("tok")


# ---- 5d: the notes "Try it" box ---------------------------------------------------------------------------------------------------------------------


def try_world(row: dict[str, Any], hours: dict[str, Any] | None, visits: Any = None) -> Any:
    from app.assistant_context.service import ContextService
    from tests.eb_fakes import FakeContextRepository

    business = FakeBusiness()
    business.row.update(row)
    settings = None
    if hours is not None:
        got = SimpleNamespace(saved=True, settings=SimpleNamespace(call_days=hours["days"], call_from_minute=hours["from_minute"], call_to_minute=hours["to_minute"]))
        settings = SimpleNamespace(get=lambda token, tenant: got)
    client, _ = make_client(workspace=business, assistant_settings=settings, visits=visits, assistant_context=ContextService(FakeContextRepository(), b"k" * 32))
    return client


def test_try_it_shows_the_same_fixed_reply_even_before_any_notes() -> None:
    client = try_world({"city": "Exampletown", "address_line": "4-5 Example Road", "area": "Market Street", "pincode": "500001", "maps_url": LINK}, CALLING, SimpleNamespace(settings_get=lambda token, tenant: {"weekly_hours": PLACE["hours"]["weekly"], "closed_dates": [], "is_default": False}))
    r = client.post(f"{BASE}/ai-assistant/context/test", json={"question": "where is the shop"}, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    expected = location.reply_for("where is the shop", PLACE)
    assert expected is not None and r.json() == {"answer": expected.text, "language": "en", "used": [], "would_hand_over": False, "reason": None}
    te = client.post(f"{BASE}/ai-assistant/context/test", json={"question": "షాప్ ఎక్కడ ఉంది?"}, headers=auth("a_owner")).json()
    assert te["language"] == "te" and te["answer"].startswith("మా shop address") and te["answer"].endswith(LINK)


def test_try_it_without_a_saved_link_answers_from_the_notes_as_before() -> None:
    client = try_world({"maps_url": None}, None)
    r = client.post(f"{BASE}/ai-assistant/context/test", json={"question": "where is the shop"}, headers=auth("a_owner"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "no_notes"


def test_review_the_fixed_reply_says_the_shops_own_saved_hours() -> None:
    """C1 review (22 Dec): the shop's own saved week (store_settings.weekly_hours) wins over the assistant's calling hours, as on calls (998650)."""
    from app.autoreply import location

    week = {d: {"open": "09:00", "close": "19:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}
    assert location.hours_text({"weekly": week, "days": [1, 2, 3, 4, 5, 6], "from_minute": 600, "to_minute": 1140}, "en") == "Monday - Saturday, 9 AM - 7 PM"
    every = location.hours_text({"weekly": {d: {"open": "09:00", "close": "19:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}}, "en")
    assert every is not None and every.startswith(location._EVERY_DAY["en"])
    split = week | {"sat": {"open": "10:00", "close": "14:00"}}
    assert location.hours_text({"weekly": split}, "en") == "Monday - Friday, 9 AM - 7 PM; Saturday, 10 AM - 2 PM"
    assert location.hours_text({"weekly": {d: None for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}}, "en") is None


# ---- review findings (22 Dec): hand-over first, closed days and dates, the shop's own week in "Try it" -----------------------------------------------


def test_review_the_hand_over_rules_come_before_the_fixed_reply(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(location, "asks_for_location", lambda text: True)   # (a message the detector took, that also asks for a person)
    repo, drafter = PlaceRepo([ask("I want to talk to the owner")], PLACE), FakeDrafter(MODEL)
    result = AutoReplyRunner(repo, drafter).run("tok")
    assert repo.reads == 0 and drafter.asked == ["I want to talk to the owner"] and result.held == 1 and repo.submitted[0][1] == MODEL.text and repo.submitted[0][4] is True


def test_review_the_reply_says_a_weekly_closed_day_and_a_closed_date_within_seven_days() -> None:
    from datetime import date

    week = {d: {"open": "09:00", "close": "19:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}
    place = {**PLACE, "hours": {"weekly": week, "closed_dates": ["2026-12-25", "2027-01-15", "2026-12-20"]}}
    got = location.reply_for("send location", place, today=date(2026, 12, 22))
    assert got is not None
    assert "Timings: Monday - Saturday, 9 AM - 7 PM\nClosed: Sunday, 25 Dec\n" in got.text, got.text
    te = location.reply_for("లొకేషన్ పంపండి", place, today=date(2026, 12, 22))
    assert te is not None and "సెలవు: ఆదివారం, 25 Dec" in te.text
    assert location.closed_text({"days": [1, 2, 3, 4, 5, 6], "from_minute": 600, "to_minute": 1200}, "en", date(2026, 12, 22)) is None, "the assistant's hours are not the shop's closed days"
    open_all = {d: {"open": "09:00", "close": "19:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}
    assert location.closed_text({"weekly": open_all, "closed_dates": ["2026-12-30"]}, "en", date(2026, 12, 22)) is None, "eight days ahead is not mentioned"


def test_review_try_it_uses_the_shops_own_week_first() -> None:
    from datetime import date

    week = {d: {"open": "09:00", "close": "19:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}
    row = {"city": "Exampletown", "address_line": "4-5 Example Road", "maps_url": LINK}
    client = try_world(row, CALLING, SimpleNamespace(settings_get=lambda token, tenant: {"weekly_hours": week, "closed_dates": [], "is_default": False}))
    body = client.post(f"{BASE}/ai-assistant/context/test", json={"question": "where is the shop"}, headers=auth("a_owner")).json()
    expected = location.reply_for("where is the shop", {"town": "Exampletown", "address_line": "4-5 Example Road", "maps_url": LINK, "hours": {"weekly": week, "closed_dates": []}}, today=date.today())
    assert expected is not None and body["answer"] == expected.text and "Monday - Saturday, 9 AM - 7 PM" in body["answer"] and "Closed: Sunday" in body["answer"]
    client = try_world(row, CALLING, SimpleNamespace(settings_get=lambda token, tenant: {"weekly_hours": week, "closed_dates": [], "is_default": True}))
    answer = client.post(f"{BASE}/ai-assistant/context/test", json={"question": "where is the shop"}, headers=auth("a_owner")).json()["answer"]
    assert "Timings" not in answer and " PM" not in answer, "neither the default week nor the calling hours are the shop's opening hours"


# ---- review B (22 Dec): the CALL's pack says the address and the name to search, never a link ------------------------------------------------------


def test_review_the_calls_pack_says_the_address_and_what_to_search_and_never_a_link() -> None:
    from app.telephony import fact_pack

    raw = {"place": {"name": "Example Silks", "address_line": "4-5 Example Road", "area": "Market Street", "town": "Exampletown"}, "notes": "We sell silk.\n" * 2000}
    pack = fact_pack.build(raw)
    address = [f["text"] for f in pack.facts if f["kind"] == "address"]
    assert address == ["Shop address: 4-5 Example Road, Market Street, Exampletown. If asked how to find the shop, give this address and say to search 'Example Silks, Exampletown' on Google Maps; never read out a link."]
    assert pack.facts[0]["kind"] == "address" and pack.tokens <= fact_pack.MAX_TOKENS + 1, "it comes before the notes, which only get what is left"
    no_name = fact_pack.address_fact({"address_line": "4-5 Example Road"})
    assert no_name is not None and "search the shop's name and town on Google Maps" in no_name
    assert fact_pack.address_fact({"address_line": "https://maps.app.goo.gl/x", "town": "Exampletown"}) == "Shop address: Exampletown. If asked how to find the shop, give this address and say to search the shop's name and town on Google Maps; never read out a link."
    assert fact_pack.address_fact(None) is None and fact_pack.address_fact({"name": "Example Silks"}) is None
    assert not any("maps.app" in f["text"] or "http" in f["text"] for f in fact_pack.build({"place": {"town": "Exampletown"}, "maps_url": LINK}).facts)
    assert len(fact_pack.address_fact({"address_line": "x" * 160, "area": "y" * 80, "town": "z" * 80}) or "") < 400, "a fixed size"
    assert not any(f["kind"] == "address" for f in fact_pack.build({}).facts)


# ---- review round 2 (22 Dec): the fixed reply goes through the location submit, so the shop's own address raises no flag --------------------------------


def test_review_the_fixed_reply_uses_the_location_submit_when_the_repository_has_it() -> None:
    class LocationRepo(PlaceRepo):
        def __init__(self, items: list[dict[str, Any]], place: dict[str, Any]) -> None:
            super().__init__(items, place)
            self.located: list[tuple[uuid.UUID, str, str, str | None]] = []

        def submit_location(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None) -> dict[str, Any]:
            self.located.append((enquiry_id, text, language, gloss_en))
            return {"outcome": "submitted", "message": {"status": "queued"}}

    repo = LocationRepo([ask("send location")], {**PLACE, "address_line": "Near Example Bank, Court Road"})
    result = AutoReplyRunner(repo, FakeDrafter(MODEL)).run("tok")
    assert result.answered == 1 and repo.submitted == [] and len(repo.located) == 1
    assert "Near Example Bank, Court Road" in repo.located[0][1] and repo.located[0][1].endswith(LINK)


def test_review_the_postgrest_repository_calls_the_location_submit() -> None:
    from app.autoreply.repository import PostgrestAutoReplyRepository

    calls: list[tuple[str, dict[str, Any]]] = []
    def call(token: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
        calls.append((name, args))
        return {"outcome": "submitted"}

    rpc = SimpleNamespace(object=call)
    enquiry = uuid.uuid4()
    PostgrestAutoReplyRepository("http://x", "k", rpc=rpc).submit_location("tok", enquiry, "text", "te", "gloss")  # type: ignore[arg-type]
    assert calls == [("scheduler_location_reply_submit", {"p_enquiry_id": str(enquiry), "p_text": "text", "p_language": "te", "p_gloss_en": "gloss"})]


def test_review_the_flag_exemption_strips_only_saved_parts_that_the_reply_holds_verbatim() -> None:
    """The database takes the SAVED values out of the text before flagging; the reply must hold them verbatim (the PIN after ' - ')."""
    got = location.reply_for("send location", {**PLACE, "address_line": "Near Example Bank, Court Road"})
    assert got is not None
    for part in ("Near Example Bank, Court Road", "Market Street", "Exampletown", "500001", LINK):
        assert part in got.text
