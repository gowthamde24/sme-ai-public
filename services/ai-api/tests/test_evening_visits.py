"""A simulated call of 24 Dec 2026: "can I come tomorrow EVENING?" was answered with "noon or one o'clock?", and after "okay" and a misheard goodbye with the same question again. The model had only the day's earliest free times.
Now, at a shop one simply walks into, the free times are spread over each day, a wish outside the list is noted, and which time to come is asked at most twice before the call lets it go. Every other business type is as before. All words are invented."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime
from typing import Any

import pytest

from app.packs.registry import default_directory
from app.talk_training import follow_up as follow_up_mod
from app.talk_training.guard import GuardedTts
from app.telephony import hours_guard, persona, shop_hours, visit_question
from app.telephony.inbound_store import InboundStore
from app.telephony.shop_hours import IST
from tests.test_okay_is_an_answer import BYE, LANGS, OKAY, PRICE, Talk

COMES = {"te": "రేపు సాయంత్రం రావచ్చా?", "hi": "क्या मैं कल शाम को आ सकती हूँ?", "kn": "ನಾಳೆ ಸಂಜೆ ಬರಬಹುದಾ?", "en": "Can I come tomorrow evening?"}
ASKS = {
    "te": ("Visit కోసం పన్నెండు గంటలు, ఒంటి గంట మధ్య ఏ time బాగుంటుంది?", "మీకు ఏ టైమ్ వీలవుతుంది?", "పన్నెండు గంటలకి వస్తారా, ఒంటి గంటకి వస్తారా?"),
    "hi": ("विज़िट के लिए बारह बजे या एक बजे, कौन सा समय ठीक रहेगा?", "आप किस समय आना चाहेंगे?", "बारह बजे आएंगे या एक बजे?"),
    "kn": ("ವಿಸಿಟ್‌ಗೆ ಹನ್ನೆರಡು ಗಂಟೆ, ಒಂದು ಗಂಟೆ, ಯಾವ ಸಮಯ ಸರಿ ಹೋಗುತ್ತೆ?", "ನೀವು ಯಾವ ಸಮಯಕ್ಕೆ ಬರ್ತೀರಾ?", "ಹನ್ನೆರಡು ಗಂಟೆಗೆ ಬರ್ತೀರಾ, ಒಂದು ಗಂಟೆಗೆ ಬರ್ತೀರಾ?"),
    "en": ("For the visit, does 12 or 1 o'clock suit you?", "What time will you come?", "Would you like to come at 12 or at 1?"),
}
NEWS = {"te": "పట్టు చీరలు ఉన్నాయి అండీ.", "hi": "सिल्क की साड़ियाँ हैं जी।", "kn": "ರೇಷ್ಮೆ ಸೀರೆಗಳು ಇವೆ ರೀ.", "en": "We have silk sarees."}
MISHEARD = {"te": "ఆ", "hi": "हम्म", "kn": "ಹಾಂ", "en": "hmm"}
EVENING = {"te": "సాయంత్రం అయితే మంచిది", "hi": "शाम को", "kn": "ಸಂಜೆ", "en": "In the evening"}
OTHER = {"te": "మా టీమ్ ఏ టైమ్‌కి కాల్ చేస్తే బాగుంటుంది?", "hi": "टीम किस समय कॉल करे तो ठीक रहेगा?", "kn": "ನಮ್ಮ ಟೀಮ್ ಯಾವ ಸಮಯಕ್ಕೆ ಕಾಲ್ ಮಾಡಿದ್ರೆ ಸರಿ?", "en": "What time suits you for the team's call?"}
LET_GO = visit_question.LET_GO
SHOP = follow_up_mod.effective(None, "textiles")
PACKS = default_directory()
assert PACKS is not None
WALK_IN = json.loads((PACKS / "follow_up.json").read_text(encoding="utf-8"))["walk_in"]
OTHER_TYPES = [*sorted(p.parent.name for p in PACKS.glob("*/pack.json") if p.parent.name not in WALK_IN), "no_such_type", None]
CHOICES = {
    "en": ("the second one", "The first one", "whichever is free", "after office", "later in the day", "next week", "twelve", "1"),
    "te": ("రెండోది", "మొదటిది", "ఆఫీస్ అయ్యాక", "ఏదైనా పర్వాలేదు", "వచ్చే వారం", "పన్నెండు", "ఒంటి గంట"),
    "hi": ("दूसरा वाला", "पहला वाला", "ऑफिस के बाद", "अगले हफ्ते", "कोई भी", "बारह बजे", "बारह"),
    "kn": ("ಎರಡನೇದು", "ಮೊದಲನೇದು", "ಆಫೀಸ್ ಆದ್ಮೇಲೆ", "ಮುಂದಿನ ವಾರ", "ಯಾವುದಾದರೂ", "ಹನ್ನೆರಡು ಗಂಟೆ", "ಹನ್ನೆರಡು"),
}
CONFIRMS = {"en": "Shall I note your visit for Sunday at 4?", "te": "రేపు పన్నెండు గంటలకి వస్తారా?", "hi": "क्या आप कल बारह बजे आएंगे?", "kn": "ನಾಳೆ ಹನ್ನೆರಡು ಗಂಟೆಗೆ ಬರ್ತೀರಾ?"}
NO_VISIT = {
    "en": ("When was your last visit?", "When shall we come for the measurement?", "What time shall our technician come?", "When can someone visit your home?"),
    "te": ("మీరు పోయినసారి ఎప్పుడు వచ్చారు?", "కొలతల కోసం మేము ఎప్పుడు రావాలి?", "మా వాళ్ళు ఏ టైమ్‌కి రావాలి?", "మీ ఇంటికి ఏ రోజు రావచ్చు?"),
    "hi": ("पिछली बार आप कब आए थे?", "नाप के लिए हम कब आएँ?", "हमारा टेक्नीशियन किस समय आए?", "आपके घर पर किस दिन आना है?"),
    "kn": ("ಕಳೆದ ಬಾರಿ ಯಾವಾಗ ಬಂದಿದ್ರಿ?", "ಅಳತೆಗೆ ನಾವು ಯಾವಾಗ ಬರಬೇಕು?", "ನಮ್ಮವರು ಯಾವ ಸಮಯಕ್ಕೆ ಬರಬೇಕು?", "ನಿಮ್ಮ ಮನೆಗೆ ಯಾವ ದಿನ ಬರಬೇಕು?"),
}
DELIVERY = {"en": ("When will you deliver my saree?", "What time works for you?"), "te": ("డెలివరీ ఎప్పుడు చేస్తారు?", "మీకు ఏ టైమ్ వీలవుతుంది?"), "hi": ("डिलीवरी कब होगी?", "आपको कौन सा समय ठीक रहेगा?"), "kn": ("ಡೆಲಿವರಿ ಯಾವಾಗ?", "ನಿಮಗೆ ಯಾವ ಸಮಯ ಸರಿ ಹೋಗುತ್ತೆ?")}


def asked_twice(language: str, business: follow_up_mod.FollowUp | None = SHOP) -> Talk:
    talk = Talk(language)
    talk.llm.follow_up = business
    first, second, _ = ASKS[language]
    assert talk.says(COMES[language], first) == first
    assert talk.says(OKAY[language], second) == second, "the second time is still asked"
    return talk


@pytest.mark.parametrize("language", LANGS)
def test_a_third_visit_question_lets_it_go(language: str) -> None:
    for third in ASKS[language]:
        for caller in (OKAY[language], MISHEARD[language]):
            assert asked_twice(language).says(caller, third) == LET_GO[language]
    talk = asked_twice(language)
    assert talk.says(MISHEARD[language], f"{NEWS[language]} {ASKS[language][0]}") == f"{NEWS[language]} {LET_GO[language]}", "the answer before it is kept"
    assert talk.events == [], "nothing hangs up"


@pytest.mark.parametrize("language", LANGS)
def test_our_own_repair_after_okay_does_not_ask_a_third_time(language: str) -> None:
    talk = asked_twice(language)
    said = talk.says(OKAY[language], BYE[language])   # the model closes: before, our last question came once more, the third in the call
    assert said == persona.ANYTHING_ELSE[language] and talk.events == ["invited"]


@pytest.mark.parametrize("language", LANGS)
def test_who_names_a_time_or_a_visit_is_asked_as_before(language: str) -> None:
    for caller in (EVENING[language], COMES[language]):
        assert asked_twice(language).says(caller, ASKS[language][2]) == ASKS[language][2]


@pytest.mark.parametrize("language", LANGS)
def test_who_chooses_never_hears_that_the_choice_does_not_matter(language: str) -> None:
    for caller in CHOICES[language]:
        for reply in ASKS[language]:
            assert asked_twice(language).says(caller, reply) == reply, caller


TALK_OF_A_SHOP = [   # (language, the caller first, what stands before the question, what stands after it): all of these are visits to the shop
    ("en", COMES["en"], "", " Our team will confirm the visit."), ("en", COMES["en"], "The owner will confirm your visit. ", ""), ("en", COMES["en"], "We have a new collection. ", ""),
    ("en", COMES["en"], "", " Our team will call you to confirm."), ("en", "I need a saree for a wedding, can I come tomorrow?", "", ""),
    ("te", COMES["te"], "", " మా టీమ్ కన్ఫర్మ్ చేస్తారు."), ("te", "పెళ్లికి పట్టు చీర కావాలి, రేపు రావచ్చా?", "", ""), ("te", COMES["te"], "బ్లౌజ్ కూడా ఉంటుంది అండీ. ", ""),
    ("hi", COMES["hi"], "", " हमारी टीम कन्फर्म करेगी।"), ("hi", "शादी के लिए साड़ी चाहिए, क्या मैं कल आ सकती हूँ?", "", ""),
    ("kn", COMES["kn"], "", " ನಮ್ಮ ಟೀಮ್ ಕನ್ಫರ್ಮ್ ಮಾಡ್ತಾರೆ."), ("kn", "ಮದುವೆಗೆ ಸೀರೆ ಬೇಕು, ನಾಳೆ ಬರಬಹುದಾ?", "", ""),
]


@pytest.mark.parametrize(("language", "caller", "before", "after"), TALK_OF_A_SHOP)
def test_the_team_a_wedding_or_a_blouse_does_not_switch_the_limit_off(language: str, caller: str, before: str, after: str) -> None:
    talk = Talk(language)
    talk.llm.follow_up = SHOP
    reply = f"{before}{ASKS[language][2]}{after}"
    assert talk.says(caller, reply) == reply
    assert talk.says(OKAY[language], reply) == reply
    for word in (MISHEARD[language], OKAY[language]):
        said = talk.says(word, reply)
        assert ASKS[language][2] not in said and LET_GO[language] in said, "neither a third nor a fourth time"


@pytest.mark.parametrize("line", ["Our team will visit you.", "Our team will come to your home.", "We will deliver it.", "The tailor will take the measurements."])
def test_somebody_who_comes_to_them_still_turns_the_call_away(line: str) -> None:
    talk = asked_twice("en")
    assert talk.says("okay", line) == line
    assert LET_GO["en"] not in talk.says("okay", "What time suits you?")


def test_a_telugu_no_is_no_acknowledgement() -> None:
    assert not visit_question.acknowledges("ఊహూ") and not visit_question.acknowledges("ఊహు")


@pytest.mark.parametrize("language", LANGS)
def test_only_an_acknowledgement_is_let_go(language: str) -> None:
    acks = {"en": ("okay", "Hmm.", "yes", "yeah okay", "sure", "", "..."), "te": ("సరే అండీ", "హా", "అవును", "హా సరే", "ఊ", ""), "hi": ("हाँ जी", "जी", "ठीक है", "हाँ ठीक है", ""), "kn": ("ಸರಿ ರೀ", "ಹೌದು", "ಹಾಂ ಸರಿ", "ಓಕೆ", "")}[language]
    for caller in acks:
        assert asked_twice(language).says(caller, ASKS[language][2]) == LET_GO[language], caller
    anything = {"en": ("bye", "my husband decides", "the maroon one", "yes the second", "what?"), "te": ("బై", "మా ఆయన్ని అడగాలి", "హా రెండోది", "ఏంటి?"), "hi": ("बाय", "पति से पूछकर बताती हूँ", "हाँ दूसरा", "क्या?"), "kn": ("ಬೈ", "ಮನೆಯಲ್ಲಿ ಕೇಳ್ತೀನಿ", "ಹೌದು ಎರಡನೇದು", "ಏನು?")}[language]
    for caller in anything:
        assert not visit_question.acknowledges(caller), caller
        talk = asked_twice(language)
        assert LET_GO[language] not in talk.says(caller, ASKS[language][2]), "a third time at worst, never that it does not matter"
        assert LET_GO[language] not in talk.says(OKAY[language], ASKS[language][1]), "nor at the next okay"


@pytest.mark.parametrize("language", LANGS)
def test_a_question_with_one_time_is_a_confirmation(language: str) -> None:
    line = CONFIRMS[language]
    for caller in (OKAY[language], MISHEARD[language]):
        assert asked_twice(language).says(caller, line) == line
    talk = Talk(language)
    talk.llm.follow_up = SHOP
    for _ in range(4):
        assert talk.says(OKAY[language], line) == line, "and it is not counted"


@pytest.mark.parametrize("language", LANGS)
def test_what_is_no_visit_to_the_shop_is_never_replaced(language: str) -> None:
    for reply in (PRICE[language], OTHER[language], NEWS[language], *NO_VISIT[language]):
        assert asked_twice(language).says(MISHEARD[language], reply) == reply
        talk = Talk(language)
        talk.llm.follow_up = SHOP
        assert [talk.says(MISHEARD[language], reply) for _ in range(4)] == [reply] * 4
    caller, reply = DELIVERY[language]
    talk = asked_twice(language)
    assert [talk.says(said, reply) for said in (caller, OKAY[language], MISHEARD[language], OKAY[language])] == [reply] * 4


@pytest.mark.parametrize("language", LANGS)
def test_somebody_who_goes_to_the_caller_never_makes_it_come_to_us(language: str) -> None:
    home = {"en": "Can someone come to my home to measure?", "te": "కొలతల కోసం మా ఇంటికి వస్తారా?", "hi": "नाप लेने घर पर आएंगे क्या?", "kn": "ಅಳತೆಗೆ ನಮ್ಮ ಮನೆಗೆ ಬರ್ತೀರಾ?"}[language]
    talk = asked_twice(language)
    for caller in (home, OKAY[language], MISHEARD[language], OKAY[language]):
        assert LET_GO[language] not in talk.says(caller, ASKS[language][1])


@pytest.mark.parametrize("language", LANGS)
def test_the_voice_says_the_line_that_lets_go(language: str) -> None:
    said: list[str] = []

    class Voice:
        sample_rate = 24000

        def stream(self, text: str, language: str, *args: Any, **kwargs: Any) -> Any:
            said.append(text)

            async def none() -> Any:
                yield b"\0\0"
            return none()

    week = {day: {"open": "10:30", "close": "20:30"} for day in shop_hours.KEYS} | {"sun": None}
    tts = GuardedTts(Voice(), [], allowed_paise=frozenset())
    hours = shop_hours.of({"hours": {"weekly": week, "closed_dates": []}})
    assert hours is not None
    tts.hours_guard = hours_guard.Guard(hours, lambda: datetime(2026, 12, 26, 11, 0, tzinfo=IST))
    for caller in (OKAY[language], MISHEARD[language]):
        tts.note_caller(caller)
        tts.stream(LET_GO[language], language)
    assert said == [LET_GO[language]] * 2


SLOTS = ("Fri 25 Dec 10:30", "Fri 25 Dec 19:00")


def instructions(business: follow_up_mod.FollowUp | None) -> str:
    return persona.system_prompt(business="X", assistant=None, language="te", purpose="inbound", facts=[], customer_first_name=None, visit_slots=SLOTS, follow_up=business)


@pytest.mark.parametrize("pack", WALK_IN)
def test_a_shop_one_walks_into_answers_first_and_keeps_a_wish_outside_the_list(pack: str) -> None:
    text = instructions(follow_up_mod.effective(None, pack))
    assert "FIRST answer what they asked" in text and "the part of the day they named" in text and "note it as their wish" in text and "at most twice" in text
    assert "offer ONLY these free times" in text and "Never offer or agree to any other time" in text


@pytest.mark.parametrize("pack", OTHER_TYPES)
def test_every_other_business_is_exactly_as_before(pack: str | None) -> None:
    business = follow_up_mod.effective(None, pack)
    who = "the team" if business.value == "team" else "the owner"
    assert f"If the customer wants to visit, offer ONLY these free times, one or two at a time: {'; '.join(SLOTS)}. Never offer or agree to any other time. Say {who} will confirm the visit.\n\n" in instructions(business)
    for language in LANGS:
        for reply in ASKS[language]:
            assert asked_twice(language, business).says(MISHEARD[language], reply) == reply
        talk = asked_twice(language, business)
        assert talk.says(OKAY[language], BYE[language]) == ASKS[language][1], "our question once more, as before"
    assert offers(pack) == "10:30"


def offers(pack: str | None, wide: Any = None) -> str:
    """The first free time a call at this kind of business has: 10:30 is the list as on main (6 times), 19:00 the one over the day (12). Both are read at the same moment."""
    import threading
    from types import SimpleNamespace

    from app.telephony.inbound_routes import gather_call_inputs

    together = threading.Barrier(2, timeout=5)   # each read waits for the other: one after the other would break it, and no times would come

    class Store(InboundStore):
        def __init__(self) -> None:
            pass

        def _call(self, function: str, args: dict[str, Any]) -> Any:
            if function == "call_sound_for_call":
                return {"pack_id": pack}
            if function != "visit_slots_for_call":
                return None
            assert args.get("p_limit", 12) == 12
            together.wait()
            if "p_limit" in args and wide is not None:
                raise wide
            return [{"date": "2026-12-25", "start": "19:00" if "p_limit" in args else "10:30"}]

    service: Any = SimpleNamespace(store=Store(), language="te", employees_on=False, monitor_allowed=False)
    inputs = asyncio.run(gather_call_inputs(service, uuid.uuid4()))
    assert len(inputs.slots) == 1
    return str(inputs.slots[0]["start"])


def test_a_shop_one_walks_into_reads_times_for_every_part_of_three_days() -> None:
    assert all(offers(pack) == "19:00" for pack in WALK_IN)
    assert offers("textiles", RuntimeError("down")) == "10:30", "the earliest times stay"


def test_pieces_come_out_a_sentence_at_a_time() -> None:
    def said(*pieces: str) -> list[str]:
        async def stream() -> Any:
            for piece in pieces:
                yield piece

        async def go() -> list[str]:
            return [p async for p in visit_question.let_go([], stream(), "LINE.")]

        return asyncio.run(go())

    assert said("We have silk ", "sarees. What time ", "will you come? ", "Is it for a wedding?") == ["We have silk sarees. ", "LINE. ", "Is it for a wedding?"]
    assert "".join(said("We have silk sarees.", " What time will you come?", " Is it for a wedding?")) == "We have silk sarees. LINE. Is it for a wedding?"
    assert "".join(said("We have silk sarees, what time will you come? Which day will you come? Fine.")) == "We have silk sarees. LINE. Fine."
