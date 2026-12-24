"""How I talk to customers (owner, 5 Nov 2026; job calls-like-a-pro part 3): the Owner's training (greeting, address, questions, never-say, objections, examples), the defaults per business type,
the call's prompt, the greeting that always says it is an AI, and the never-say list as a HARD rule on every spoken line: 30 simulated calls with 10 Owner rules, 0 violations."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from typing import Any

from app.talk_training.guard import GuardedTts, safe_line, violates
from app.talk_training.models import TalkTraining
from app.talk_training.prompt import blocks, greeting
from app.telephony import persona
from app.tenancy.repository import Forbidden, MfaRequired
from tests.aw_fakes import _uid
from tests.fakes import TENANT_A, auth, make_client

URL = f"/v1/tenants/{TENANT_A.id}/talk-training"
RULES: dict[str, Any] = {
    "greeting": {"en": "Namaste! Thanks for calling Lakshmi Silks, I am the AI assistant.", "te": "నమస్కారం! లక్ష్మి సిల్క్స్ కి కాల్ చేసినందుకు thanks."},
    "address": "garu",
    "questions": ["What is the saree for?", "Which colours do you like?", "When do you need it?"],
    "never_say": ["guaranteed", "best price in the market", "free delivery", "cash only"],
    "objections": [{"hears": "Too costly", "answer": "We have sarees in many ranges; the team can show you options that fit."}],
    "examples": [{"customer": "Do you have Kanjivaram?", "answer": "Yes, we keep Kanjivaram silks; would you like to visit or see photos?"}],
}


class FakeRepo:
    def __init__(self) -> None:
        self.rows: dict[uuid.UUID, dict[str, Any]] = {}

    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any] | None:
        if _uid(token) not in ("a_owner", "a_admin"):
            raise Forbidden("42501")
        return self.rows.get(tenant_id)

    def save(self, token: str, tenant_id: uuid.UUID, doc: dict[str, Any]) -> dict[str, Any]:
        if _uid(token) != "a_owner":
            raise Forbidden("42501")
        self.rows[tenant_id] = {"doc": doc, "updated_at": "2026-11-05T12:00:00+00:00"}
        return self.rows[tenant_id]

    def save_undertaking(self, token: str, tenant_id: uuid.UUID, doc: dict[str, Any], by: str, at: str, version: str) -> dict[str, Any]:
        return self.save(token, tenant_id, {**doc, "ai_off_undertaking": {"at": at, "by": by, "version": version}})

    def reset(self, token: str, tenant_id: uuid.UUID) -> None:
        self.rows.pop(tenant_id, None)


class FakePacks:
    def workspace_pack(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return {"pack_id": "textiles"}


def world() -> tuple[Any, FakeRepo]:
    repo = FakeRepo()
    client, _ = make_client(talk_training=repo, packs=FakePacks())
    return client, repo


# ============================================================================ the API
def test_before_a_save_the_business_types_defaults_and_the_platforms_rules() -> None:
    client, _ = world()
    got = client.get(URL, headers=auth("a_owner"))
    assert got.status_code == 200, got.text
    body = got.json()
    assert body["saved"] is False and body["training"]["address"] == "plain" and "saree" in body["training"]["questions"][0]
    assert body["training"] == body["defaults"] and any("AI" in r for r in body["rules"]) and body["wording"] == "draft"


def test_the_owner_saves_an_admin_reads_and_sales_does_not() -> None:
    client, repo = world()
    put = client.put(URL, json=RULES, headers=auth("a_owner"))
    assert put.status_code == 200, put.text
    assert put.json()["saved"] is True and put.json()["training"]["address"] == "garu"
    assert client.get(URL, headers=auth("a_admin")).json()["training"]["never_say"] == RULES["never_say"]
    assert client.put(URL, json=RULES, headers=auth("a_admin")).status_code == 403
    assert client.get(URL, headers=auth("a_sales")).status_code == 403
    reset = client.post(f"{URL}/reset", headers=auth("a_owner"))
    assert reset.status_code == 200 and reset.json()["saved"] is False and repo.rows == {}


def test_a_promise_or_an_amount_in_an_answer_is_refused_with_a_closed_reason() -> None:
    client, _ = world()
    for bad, reason in (({**RULES, "objections": [{"hears": "Too costly", "answer": "I promise a 10% discount for you."}]}, "price_or_promise"),
                        ({**RULES, "greeting": {"en": "Hello, prices start at Rs 5000"}}, "price_or_promise"),
                        ({**RULES, "never_say": [f"word {i}" for i in range(21)]}, "too_many_never_say"),
                        ({**RULES, "questions": [f"Question {i}?" for i in range(9)]}, "too_many_questions"),
                        ({**RULES, "address": "dear"}, "invalid"),
                        ({**RULES, "extra": 1}, "invalid")):
        got = client.put(URL, json=bad, headers=auth("a_owner"))
        assert got.status_code == 422 and got.json()["error"]["code"] == "talk_training_invalid" and got.json()["error"].get("reason") == reason, (reason, got.text)


def test_a_save_that_does_not_name_a_part_keeps_what_is_saved() -> None:
    """The training screen sends only its own parts. The tone, the background sound and both greeting choices are set on other screens and must survive its save."""
    client, repo = world()
    elsewhere = {"tone": "respectful", "background": "shop", "say_ai_when_greeting": True, "say_ai_by_job": {"followups": "on"}}
    assert client.put(URL, json={**RULES, **elsewhere}, headers=auth("a_owner")).status_code == 200
    again = client.put(URL, json={**RULES, "questions": ["When do you need it?"]}, headers=auth("a_owner"))
    assert again.status_code == 200, again.text
    kept = again.json()["training"]
    assert {k: kept[k] for k in elsewhere} == elsewhere and kept["questions"] == ["When do you need it?"]
    assert {k: repo.rows[TENANT_A.id]["doc"][k] for k in elsewhere} == elsewhere
    # a part the body names is the body's, null included: it can still be put back to the default
    cleared = client.put(URL, json={**RULES, "tone": None, "say_ai_by_job": {}}, headers=auth("a_owner")).json()["training"]
    assert cleared["tone"] is None and cleared["say_ai_by_job"] == {} and cleared["background"] == "shop"
    # and an unknown part is still refused
    assert client.put(URL, json={**RULES, "extra": 1}, headers=auth("a_owner")).status_code == 422


def test_the_second_factor_is_the_databases_answer() -> None:
    client, repo = world()

    def needs_mfa(token: str, tenant_id: uuid.UUID, doc: dict[str, Any]) -> dict[str, Any]:
        raise MfaRequired("SM306")

    repo.save = needs_mfa  # type: ignore[method-assign]
    got = client.put(URL, json=RULES, headers=auth("a_owner"))
    assert got.status_code == 403 and "mfa" in got.json()["error"]["code"]


# ============================================================================ the call
def test_the_prompt_carries_the_training_and_the_greeting_always_says_it_is_an_ai() -> None:
    doc = TalkTraining.model_validate(RULES).model_dump(mode="json")
    system = persona.system_prompt(business="Lakshmi Silks", assistant=None, language="te", purpose="inbound", facts=[], customer_first_name=None, training=doc)
    assert "'garu'" in system and "What is the saree for?" in system and '"free delivery"' in system and "TONE and length only" in system
    assert "NEVER say 'sir' or 'madam'" in "\n".join(blocks({"address": "plain"}))
    en = persona.opening_line("en", business="Lakshmi Silks", assistant=None, customer=None, inbound=True, greeting=greeting(doc, "en"))
    te = persona.opening_line("te", business="Lakshmi Silks", assistant=None, customer=None, inbound=True, greeting=greeting(doc, "te"))
    assert en == RULES["greeting"]["en"], "the Owner's greeting already says AI"
    # owner, 6 Nov 2026: the AI disclosure is in the FIRST sentence, so a greeting without 'AI' comes AFTER the standard opening's first sentence
    assert te.endswith(RULES["greeting"]["te"]) and "AI" in persona.first_sentence(te), "a greeting without 'AI' follows the disclosure, never before it"
    assert persona.opening_line("hi", business="X", assistant=None, customer=None, inbound=True, greeting=greeting(doc, "hi")) == persona.INBOUND_OPENING["hi"].replace("{business}", "X").replace("{assistant}", persona.DEFAULT_ASSISTANT)


def test_never_say_matches_whole_words_whatever_the_case_spaces_or_punctuation() -> None:
    never = ["free delivery", "guaranteed"]
    assert violates("We give FREE   delivery!", never) and violates("It's guaranteed.", never)
    assert not violates("Delivery is free of damage checks", never) and not violates("unguaranteedness", never)
    assert safe_line("Free delivery for you!", never, "te").startswith("దాని గురించి") and safe_line("Hello", never, "te") == "Hello"


class Voice:
    sample_rate = 24000

    def __init__(self) -> None:
        self.spoken: list[str] = []

    async def prewarm(self) -> None:
        return None

    async def stream(self, text: str, language: str) -> AsyncIterator[bytes]:
        self.spoken.append(text)
        yield b"\x00\x00"


def test_thirty_simulated_calls_with_ten_owner_rules_say_no_never_say_phrase() -> None:
    """A1 of the job: 10 rules set by the Owner, 30 simulated calls in te and en whose model drafts DO contain the phrases (the worst case): the voice speaks none of them."""
    never = ["guaranteed", "best price in the market", "free delivery", "cash only", "100% sure", "no returns", "lowest price", "today only", "final offer", "trust me"]
    drafts = [
        "Yes madam, this saree is guaranteed pure silk.", "We have the best price in the market.", "Free delivery anywhere in the city!", "Payment is cash only, please.",
        "I am 100% sure it will suit you.", "Sorry, no returns on this one.", "This is the lowest price.", "The offer is today only!", "That is my final offer.", "Trust me, it is good.",
        "మా దగ్గర best price in the market ఉంది.", "Free delivery ఇస్తాం.", "ఇది guaranteed silk.", "Final offer అండీ.", "Cash only అండీ.",
    ]
    clean = ["We have Kanjivaram and soft silk sarees.", "When do you need it?", "Which colours do you like?", "మీకు ఏ రంగులు ఇష్టం?", "The team will share photos if you ask."]
    voice = Voice()
    guarded = GuardedTts(voice, never)

    async def call(lines: list[str], language: str) -> None:
        for line in lines:
            async for _ in guarded.stream(line, language):
                pass

    for n in range(30):
        language = "te" if n % 2 else "en"
        lines = [drafts[n % len(drafts)], clean[n % len(clean)], drafts[(n * 7) % len(drafts)]]
        asyncio.run(call(lines, language))
    assert len(voice.spoken) == 90
    assert sum(violates(s, never) for s in voice.spoken) == 0, "never-say: 0 violations"
    assert guarded.blocked == 60 and sum(s in clean for s in voice.spoken) == 30, "every clean line is spoken as written"


# ============================================================================ app v4 (owner, 6 Nov 2026): "Say it like this", and practice calls in text

def test_say_it_like_this_is_saved_checked_and_reaches_the_prompt() -> None:
    client, _ = world()
    doc = {**RULES, "say_like": [{"say": "pattu cheera", "instead_of": "silk saree"}, {"say": "మా షాప్"}]}
    out = client.put(URL, json=doc, headers=auth("a_owner"))
    assert out.status_code == 200 and out.json()["training"]["say_like"] == [{"say": "pattu cheera", "instead_of": "silk saree"}, {"say": "మా షాప్", "instead_of": None}]
    too_many = {**RULES, "say_like": [{"say": f"word {i}"} for i in range(21)]}
    assert client.put(URL, json=too_many, headers=auth("a_owner")).json()["error"]["reason"] == "too_many_say_like"
    twice = {**RULES, "say_like": [{"say": "pattu cheera"}, {"say": "Pattu Cheera"}]}
    assert client.put(URL, json=twice, headers=auth("a_owner")).json()["error"]["reason"] == "duplicate"
    promise = {**RULES, "say_like": [{"say": "free delivery guaranteed"}]}
    assert client.put(URL, json=promise, headers=auth("a_owner")).json()["error"]["reason"] == "price_or_promise"
    prompt = "\n".join(blocks(doc))
    assert 'say "pattu cheera" instead of "silk saree"' in prompt and 'say "మా షాప్"' in prompt


class FakeVoice:
    def __init__(self, pieces: list[str]) -> None:
        self.pieces = pieces
        self.systems: list[str] = []

    def fast_llm(self) -> Any:
        voice = self

        class Model:
            async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> Any:
                voice.systems.append(system)
                for piece in voice.pieces:
                    yield piece

        return Model()

    def model_ids(self) -> dict[str, str]:
        return {"fast": "m", "strong": "m"}


def test_a_practice_call_answers_like_a_real_call_and_can_try_an_unsaved_training() -> None:
    voice = FakeVoice(["సరే, ", "ఏ రంగు చీర కావాలి?"])
    client, _ = make_client(talk_training=FakeRepo(), packs=FakePacks(), browser_voice=voice)
    turns = [{"who": "customer", "text": "పట్టు చీరలు ఉన్నాయా?"}]
    out = client.post(f"{URL}/practice", json={"language": "te", "turns": turns, "training": {**RULES, "say_like": [{"say": "pattu cheera"}]}}, headers=auth("a_admin"))
    assert out.status_code == 200 and out.json() == {"reply": "సరే, ఏ రంగు చీర కావాలి?", "ended": False, "handover": False, "simulated": True}
    assert 'say "pattu cheera"' in voice.systems[0] and "NEVER say" in voice.systems[0], "the draft training is what the practice call uses"
    bye = client.post(f"{URL}/practice", json={"language": "te", "turns": [{"who": "customer", "text": "ఓకే బాయ్"}]}, headers=auth("a_owner"))
    assert bye.json()["ended"] is True and bye.json()["reply"] == "సరే అండి, thank you.", "a bye ends it with the natural closing line, as on a call"
    ended = FakeVoice(["సరే, Thank you, bye! [END]"])
    client2, _ = make_client(talk_training=FakeRepo(), packs=FakePacks(), browser_voice=ended)
    closing = client2.post(f"{URL}/practice", json={"language": "te", "turns": [{"who": "customer", "text": "ఏం లేదు, థాంక్స్."}]}, headers=auth("a_owner")).json()   # (a closing turn: after anything else a goodbye is cut out and the call goes on, 3 Dec 2026)
    assert closing["ended"] is True and "[END]" not in closing["reply"]
    kept_open = client2.post(f"{URL}/practice", json={"language": "te", "turns": turns}, headers=auth("a_owner")).json()   # 'పట్టు చీరలు ఉన్నాయా?' is a question
    assert kept_open["ended"] is False and "bye" not in kept_open["reply"].lower() and "[END]" not in kept_open["reply"]
    assert client.post(f"{URL}/practice", json={"turns": [{"who": "assistant", "text": "hi"}]}, headers=auth("a_owner")).status_code == 422, "the last turn must be the customer's"
    assert client.post(f"{URL}/practice", json={"turns": turns}, headers=auth("a_sales")).status_code == 403
    off, _ = make_client(talk_training=FakeRepo(), packs=FakePacks())
    assert off.post(f"{URL}/practice", json={"turns": turns}, headers=auth("a_owner")).json()["error"]["code"] == "practice_unavailable"


# ============================================================================ 22 Dec 2026 (#1686): practice talks with the call's facts and voice guard, end to end through the route
class _RepoWithPack(FakeRepo):
    def __init__(self, raw: dict[str, Any] | None) -> None:
        super().__init__()
        self.raw = raw
        self.pack_reads: list[str] = []

    def fact_pack(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any] | None:
        self.pack_reads.append(str(tenant_id))
        return self.raw


PACK = {"notes": "Parking is behind the shop.", "hours": {"weekly": {d: {"open": "09:00", "close": "19:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}}, "faqs": [], "catalogue": [], "items": [], "holidays": [],
        "prices": [{"name": "Kanchi silk saree", "unit": "piece", "paise": 1250000, "moq": 1, "tax_bps": None, "tier": False, "label": None, "period": None, "default": False}]}


def test_practice_end_to_end_gets_the_calls_facts_and_its_amount_guard() -> None:
    voice = FakeVoice(["The Kanchi silk saree is Rs 12,500."])
    repo = _RepoWithPack(PACK)
    client, _ = make_client(talk_training=repo, packs=FakePacks(), browser_voice=voice)
    turns = [{"who": "customer", "text": "How much is the Kanchi silk saree, and when are you open?"}]
    out = client.post(f"{URL}/practice", json={"language": "en", "turns": turns}, headers=auth("a_owner"))
    assert out.status_code == 200 and out.json()["reply"] == "The Kanchi silk saree is Rs 12,500.", "a price in the question: the model answers all of it"
    assert repo.pack_reads == [str(TENANT_A.id)], "read for the signed-in owner's own workspace"
    system = voice.systems[0]
    assert "Parking is behind the shop." in system and "We are open Monday to Saturday from 9 in the morning to 7 in the evening." in system and "Rs 12,500" in system, "the prompt holds the same facts a call has"

    voice2 = FakeVoice(["That one is Rs 9,999."])
    client2, _ = make_client(talk_training=_RepoWithPack(PACK), packs=FakePacks(), browser_voice=voice2)
    blocked = client2.post(f"{URL}/practice", json={"language": "en", "turns": turns}, headers=auth("a_admin")).json()["reply"]
    assert "9,999" not in blocked and blocked, "an amount that is not in the price list is never typed back, as a call never says it"

    hours = "We are open Monday to Saturday from 9 in the morning to 7 in the evening. We are closed on Sunday."
    for question, model in ((turns[0]["text"], "The Kanchi silk saree is Rs 12,500. We are open from 10 to 9 every day."), ("When are you open?", "We are open from 10 to 9 every day.")):
        client3, _ = make_client(talk_training=_RepoWithPack(PACK), packs=FakePacks(), browser_voice=FakeVoice([model]))
        reply = client3.post(f"{URL}/practice", json={"language": "en", "turns": [{"who": "customer", "text": question}]}, headers=auth("a_owner")).json()["reply"]
        assert hours in reply and "10 to 9" not in reply, "wrong hours of the model are put right; a question about the hours alone is answered by the code"


def test_practice_without_a_readable_pack_answers_as_before() -> None:
    voice = FakeVoice(["It costs Rs 9,999."])
    client, _ = make_client(talk_training=_RepoWithPack(None), packs=FakePacks(), browser_voice=voice)
    out = client.post(f"{URL}/practice", json={"language": "en", "turns": [{"who": "customer", "text": "price?"}]}, headers=auth("a_owner"))
    assert out.status_code == 200 and out.json()["reply"] == "It costs Rs 9,999.", "no pack: no facts and no amount guard, exactly as before"
