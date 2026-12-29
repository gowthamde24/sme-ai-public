"""Who wants to come is asked for their name once (owner, 26 Dec 2026: "if our assistant doesn't know the customer name, it asks for it, and then it can use it"): one sentence for every business and language, with or without a list of
free times. What code can hold is held here: a closed day is said first, and the question itself passes every check of the voice. "Once" is for the model."""

# ruff: noqa: E501
from __future__ import annotations

import pytest

from app.talk_training import follow_up as follow_up_mod
from app.telephony import persona, promises, visit_week
from tests.test_openers_after_the_guards import CLOSED, spoken
from tests.test_openers_after_the_guards import _a_wednesday_morning as _a_wednesday_morning  # noqa: F401 - the same pinned clock (Wed 30 Dec 2026 11:00 IST, an open weekday): the guards read the clock, and after 20:00 IST every open day would hear "we are closed now" first
from tests.test_visit_week import CLINIC, LABELS, SHOP

LANGS = ("te", "hi", "kn", "en", "ta", "ml", "mr")
LISTS = {"the whole week": LABELS, "an older database": ("Sat 26 Dec 10:00", "Sat 26 Dec 11:00"), "no list": ()}


def told(language: str = "en", purpose: str = "inbound", labels: tuple[str, ...] = LABELS, name: str | None = None, business: follow_up_mod.FollowUp = CLINIC) -> str:
    return persona.system_prompt(business="X", assistant=None, language=language, purpose=purpose, facts=[], customer_first_name=name, visit_slots=labels, follow_up=business)


@pytest.mark.parametrize("business", [SHOP, CLINIC])
@pytest.mark.parametrize("labels", LISTS.values(), ids=LISTS)
@pytest.mark.parametrize("language", LANGS)
def test_every_business_and_language_has_the_sentence_once(language: str, labels: tuple[str, ...], business: follow_up_mod.FollowUp) -> None:
    text = told(language, labels=labels, business=business)
    assert text.count(visit_week.ASK_NAME) == 1
    assert text.index("VISITS" if "VISITS" in text else "wants to visit") < text.index(visit_week.ASK_NAME) < text.index("FOR EVERY CALL."), "with the visits, before the rules of every call"


def test_the_sentence_says_all_of_it_and_stays_short() -> None:
    text = visit_week.ASK_NAME
    assert len(text) <= 330
    for part in ("said anywhere in the call", "never ask for it", "even if ignored", "do not know their name", "ask for it once", "the day and time", "closed or full, say that first", "Never ask a second time", "note the visit just the same"):
        assert part in text
    assert not any(w in text.lower() for w in ("shop", "clinic", "school", "saree", "team")), "for every business"


def test_a_known_name_is_not_asked_for() -> None:
    assert visit_week.ASK_NAME not in told(name="Ravi") and "The customer's first name is Ravi." in told(name="Ravi")


def test_only_who_rang_us() -> None:
    assert visit_week.ASK_NAME in told(purpose="return_call")
    assert visit_week.ASK_NAME not in told(purpose="followup"), "a customer we call is known, and that call has its own rules"


ASKS = {   # the question alone, and behind the noted visit
    "en": ("i will come on tuesday at 4 pm", "i will come on sunday", ["May I have your name?", "Tuesday at 4 in the evening is noted. May I have your name?"]),
    "te": ("మంగళవారం సాయంత్రం నాలుగు గంటలకి వస్తాను", "ఆదివారం వస్తాను", ["మీ పేరు చెప్తారా అండీ?", "మంగళవారం సాయంత్రం నాలుగు గంటలకి note చేసుకున్నాను అండీ. మీ పేరు చెప్తారా?"]),
    "hi": ("मैं मंगलवार को शाम चार बजे आऊंगा", "मैं रविवार को आऊंगा", ["आपका नाम बताएँगे जी?", "मंगलवार शाम चार बजे नोट कर लिया जी। आपका नाम बताएँगे?"]),
    "kn": ("ನಾನು ಮಂಗಳವಾರ ಸಂಜೆ ನಾಲ್ಕು ಗಂಟೆಗೆ ಬರ್ತೀನಿ", "ನಾನು ಭಾನುವಾರ ಬರ್ತೀನಿ", ["ನಿಮ್ಮ ಹೆಸರು ಹೇಳ್ತೀರಾ ರೀ?", "ಮಂಗಳವಾರ ಸಂಜೆ ನಾಲ್ಕು ಗಂಟೆಗೆ ನೋಟ್ ಮಾಡ್ಕೊಂಡೆ ರೀ. ನಿಮ್ಮ ಹೆಸರು ಹೇಳ್ತೀರಾ?"]),
}


@pytest.mark.parametrize("language", ASKS)
def test_the_question_is_heard_on_an_open_day_and_a_closed_day_is_said_first(language: str) -> None:
    open_day, closed_day, replies = ASKS[language]
    for reply in replies:
        assert spoken(language, (open_day, reply)) == reply
    said = spoken(language, (closed_day, replies[0]))
    assert said.count(CLOSED[language]) == 1 and not said.startswith(replies[0]), said


@pytest.mark.parametrize("language", ASKS)
def test_asking_for_a_name_promises_nothing(language: str) -> None:
    assert not promises.follow_up_promised([ASKS[language][2][0]])
