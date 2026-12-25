"""The third independent review of the opening hours guard (24 Dec 2026): a question about a holiday gets the fact and never a yes or a no; a yes for a day the shop is closed is never kept, however the caller said it; a sentence about something
else that comes, arrives or is ready is left alone; a break in the day that only the notes know silences the code. The shop: Monday to Saturday 10:30 to 20:30, Sunday and 25 December closed; it is Thursday 24 December, 11:20."""

# ruff: noqa: E501
from __future__ import annotations

from typing import Any

import pytest

from app.telephony.clock_words import nfc
from tests.hours_questions import NEW_ORDINARY
from tests.test_hours_second_review import CLOSED, g, lang, ours
from tests.test_no_wrong_time_at_all import NOW, WEEK, says_hours

YES_OR_NO = tuple(nfc(w) for w in ("Yes", "No,", "అవున", "లేద", "जी हाँ", "जी नहीं", "ಹೌದು", "ಇಲ್ಲ"))
YES = {"en": "Yes.", "te": "అవునండీ.", "hi": "जी हाँ।", "kn": "ಹೌದು ರೀ."}
NO = {"en": "No.", "te": "లేదండీ.", "hi": "जी नहीं।", "kn": "ಇಲ್ಲ ರೀ."}


# ------------------------------------------------------------------------------------------------ 1. a holiday
HOLIDAY_SHUT = ["ఆదివారం సెలవు ఉంటుందా?", "రేపు సెలవు ఉంటుందా?", "రేపు సెలవా?", "రేపు షాప్ బంద్ ఉంటుందా?", "ఆదివారం షాప్ మూసి ఉంటుందా?", "कल छुट्टी रहेगी क्या?", "इतवार को छुट्टी रहती है क्या?", "कल दुकान बंद है क्या?", "रविवार को बंद रहता है?",
                "ಭಾನುವಾರ ರಜೆ ಇರುತ್ತಾ?", "ನಾಳೆ ರಜೆ ಇದೆಯಾ?", "ನಾಳೆ ಅಂಗಡಿ ಮುಚ್ಚಿರುತ್ತಾ?", "Is tomorrow a holiday?", "Are you closed on Sunday?", "Is the shop closed tomorrow?", "Is there a holiday on Sunday?"]
HOLIDAY_OPEN = ["శనివారం సెలవు ఉంటుందా?", "ఈ రోజు సెలవా?", "शनिवार को छुट्टी है क्या?", "आज छुट्टी है क्या?", "ಶನಿವಾರ ರಜೆ ಇರುತ್ತಾ?", "ಇವತ್ತು ರಜೆ ಇದೆಯಾ?", "Is Saturday a holiday?", "Are you closed on Saturday?", "Is today a holiday?"]


@pytest.mark.parametrize("caller", HOLIDAY_SHUT + HOLIDAY_OPEN)
def test_a_question_about_a_holiday_gets_the_fact_and_no_yes_or_no(caller: str) -> None:
    language, said = lang(caller), ours(caller)
    assert said and not said.startswith(YES_OR_NO)
    assert nfc(CLOSED[language]) in said if caller in HOLIDAY_SHUT else says_hours(said, language) and nfc(CLOSED[language]) not in said


@pytest.mark.parametrize(("caller", "wrong"), [("మా అమ్మ అడుగుతోంది, రేపు సెలవు ఉంటుందా?", NO), ("మా అమ్మ అడుగుతోంది, శనివారం సెలవు ఉంటుందా?", YES), ("मेरी माँ पूछ रही हैं, कल छुट्टी है क्या?", NO), ("My son is asking, is Saturday a holiday?", YES), ("My son is asking, is tomorrow a holiday?", NO), ("ನಮ್ಮ ಅಮ್ಮ ಕೇಳ್ತಿದ್ದಾರೆ, ನಾಳೆ ರಜೆ ಇದೆಯಾ?", NO)])
def test_a_wrong_yes_or_no_of_the_model_about_a_holiday_becomes_the_fact(caller: str, wrong: dict[str, str]) -> None:
    language = lang(caller)
    assert ours(caller) == ""
    out = g(caller).check(wrong[language], language)
    assert out != wrong[language] and not out.startswith(YES_OR_NO)


@pytest.mark.parametrize("caller", ["రేపు షాప్ ఓపెన్ ఉంటుందా?", "రేపు షాప్ తెరిచి ఉంటుందా?"])
def test_a_clear_question_about_open_keeps_the_owners_words(caller: str) -> None:
    assert ours(caller) == nfc("లేదండీ, రేపు సెలవు.")


# ------------------------------------------------------------------------------------------------ 2. a yes for a closed day
CLOSED_THEN = ["ఆదివారం షాప్ ఉంటదా", "రేపు షాప్ ఉందా", "రేపు షాప్ తీస్తరా", "రేపు మీ దుకాణం నడుస్తదా", "is the shop working on sunday", "Shop there tomorrow?", "you people open on sundays also", "is the store running tomorrow", "will I find the shop open by any chance on 25th",
               "कल दुकान खोलोगे", "रविवार को दुकान लगती है", "कल दुकान चलेगी क्या", "ನಾಳೆ ಅಂಗಡಿ ಇದೆಯಾ", "ಭಾನುವಾರ ಅಂಗಡಿ ಓಪನ್ ಇರತ್ತೇನ್ರಿ", "ನಾಳೆ ಅಂಗಡಿ ನಡೆಯುತ್ತಾ"]


@pytest.mark.parametrize("caller", CLOSED_THEN)
def test_a_bare_yes_for_a_closed_day_becomes_the_fact(caller: str) -> None:
    language = lang(caller)
    x = g(caller)
    ready = x.ready_answer(language)
    out = " ".join(p for p in (x.check(ready, language) if ready else "", x.check(YES[language], language)) if p)
    assert nfc(CLOSED[language]) in out and not out.startswith(tuple(nfc(w) for w in ("Yes", "అవున", "जी हाँ", "ಹೌದು")))


@pytest.mark.parametrize("caller", ["శనివారం షాప్ ఉంటదా", "is the shop working on saturday", "शनिवार को दुकान खोलोगे", "ಶನಿವಾರ ಅಂಗಡಿ ಓಪನ್ ಇರತ್ತೇನ್ರಿ", "will my parcel come tomorrow?", "Do you have silk sarees for tomorrow?"])
def test_a_right_yes_stays(caller: str) -> None:
    language = lang(caller)
    if not ours(caller):
        assert g(caller).check(YES[language], language) == YES[language]


@pytest.mark.parametrize(("caller", "said"), [("Can I come tomorrow?", "Yes, sure."), ("Can I come tomorrow?", "Sure, tomorrow morning is a good time."), ("क्या मैं कल आ सकता हूँ?", "जी जरूर, कल सुबह आना अच्छा रहेगा।")])
def test_nothing_that_agrees_stays_behind_the_closed_day(caller: str, said: str) -> None:
    assert g(caller).check(said, lang(caller)) == {"en": "We are closed tomorrow.", "hi": nfc("कल बंद है जी।")}[lang(caller)]


# ------------------------------------------------------------------------------------------------ 3. something else comes
ELSEWHERE = ["Your parcel will reach you tomorrow at 5.", "It will be ready by 9 in the evening.", "The new sarees will come on Sunday at 9.", "Your saree is ready, my brother will come at 9.", "The auto reaches here at 9.", "We will come to your place at 9.",
             "పార్సెల్ రేపు సాయంత్రం అయిదింటికి వస్తుంది.", "చీర రేపు ఉదయం తొమ్మిదింటికి రెడీ అవుతుంది.", "కొత్త చీరలు ఆదివారం ఉదయం తొమ్మిదింటికి వస్తాయి.", "మా అబ్బాయి రాత్రి తొమ్మిదింటికి వస్తాడు.", "మీరు చెప్పిన చీర రేపు ఐదింటికి వస్తుంది అండీ.",
             "आपकी साड़ी कल शाम पाँच बजे आ जाएगी।", "नई साड़ियाँ रविवार को सुबह नौ बजे आएंगी।", "आपका पार्सल रात नौ बजे तक पहुँच जाएगा।", "साड़ी सुबह नौ बजे तैयार होगी।", "ಹೊಸ ಸೀರೆ ನಾಳೆ ಹತ್ತು ಗಂಟೆಗೆ ಬರುತ್ತೆ.", "ನಿಮ್ಮ ಪಾರ್ಸೆಲ್ ರಾತ್ರಿ ಒಂಬತ್ತು ಗಂಟೆಗೆ ತಲುಪುತ್ತೆ.", "ಸೀರೆ ನಾಳೆ ಬೆಳಿಗ್ಗೆ ಒಂಬತ್ತು ಗಂಟೆಗೆ ರೆಡಿ ಆಗುತ್ತೆ."]


@pytest.mark.parametrize("said", ELSEWHERE)
def test_what_comes_or_is_ready_is_left_alone(said: str) -> None:
    language = lang(said)
    when = {"en": "When will it come?", "te": "ఎప్పుడు వస్తుంది?", "hi": "कब आएगी?", "kn": "ಯಾವಾಗ ಬರುತ್ತೆ?"}[language]
    for caller in ("hello", when):
        assert g(caller).check(said, language) == said


@pytest.mark.parametrize("said", ["You can come at 9 in the evening.", "Please come on Sunday.", "రాత్రి తొమ్మిదింటికి రండి అండీ.", "ఆదివారం రండి.", "रात नौ बजे आइए जी।", "रविवार को आइए।", "ರಾತ್ರಿ ಒಂಬತ್ತು ಗಂಟೆಗೆ ಬನ್ನಿ ರೀ.", "ಭಾನುವಾರ ಬನ್ನಿ."])
def test_an_invitation_outside_the_hours_is_still_put_right(said: str) -> None:
    assert g("hello").check(said, lang(said)) != said


# ------------------------------------------------------------------------------------------------ 4. a break that only the notes know
BREAKS = ["Closed every afternoon from 1 to 4.", "Shop timings: 10:30 to 1 and 4 to 8:30.", "మధ్యాహ్నం ఒంటి గంట నుంచి నాలుగు గంటల వరకు షాప్ మూసి ఉంటుంది.", "షాప్ టైమింగ్స్: ఉదయం 10:30 నుంచి 1 వరకు, సాయంత్రం 4 నుంచి 8:30 వరకు.", "दोपहर एक बजे से चार बजे तक दुकान बंद रहती है।", "ಮಧ್ಯಾಹ್ನ ಒಂದು ಗಂಟೆಯಿಂದ ನಾಲ್ಕು ಗಂಟೆವರೆಗೆ ಅಂಗಡಿ ಮುಚ್ಚಿರುತ್ತೆ."]
AS_NOTED = ["We are open from 10:30 to 1 and from 4 to 8:30.", "We are closed from 1 to 4 in the afternoon.", "No, we open again at 4.", "We are closed now, please come at 4.", "Yes, from 4 in the evening.",
            "మధ్యాహ్నం ఒంటి గంట నుంచి నాలుగు గంటల వరకు మూసి ఉంటుంది అండీ.", "ఉదయం పదిన్నర నుంచి ఒంటి గంట వరకు, సాయంత్రం నాలుగు నుంచి ఎనిమిదిన్నర వరకు తెరిచి ఉంటాం అండీ.", "नहीं जी, चार बजे खुलेगी।", "दोपहर एक बजे से चार बजे तक बंद रहता है जी।", "ಮಧ್ಯಾಹ್ನ ಒಂದು ಗಂಟೆಯಿಂದ ನಾಲ್ಕು ಗಂಟೆವರೆಗೆ ಮುಚ್ಚಿರುತ್ತೆ ರೀ."]


@pytest.mark.parametrize("notes", BREAKS)
def test_a_break_in_the_notes_silences_the_code_and_the_models_words_from_the_notes_stand(notes: str) -> None:
    at_two = NOW.replace(day=26, hour=14, minute=0)
    for caller in ("Are you open now?", "What are your timings?", "Are you open at 2 PM?", "షాప్ ఇప్పుడు ఓపెన్ ఉందా?", "अभी दुकान खुली है?", "ಈಗ ಅಂಗಡಿ ತೆರೆದಿದೆಯಾ?"):
        assert ours(caller, notes=notes, now=at_two) == ""
        for said in AS_NOTED:
            if lang(said) == lang(caller):
                assert g(caller, notes=notes, now=at_two).check(said, lang(said)) == said
        assert g(caller, notes=notes, now=at_two).check(NO[lang(caller)], lang(caller)) == NO[lang(caller)]


def test_a_closed_day_and_old_hours_stay_wrong_beside_a_break() -> None:
    notes = BREAKS[0]
    assert "closed on Sunday" in g("Shop open on Sunday?", notes=notes).check("Yes.", "en")
    assert g("hello", notes=notes).check("We are open on Sunday from 10:30 to 1.", "en") != "We are open on Sunday from 10:30 to 1."
    assert g("hello", notes=notes).check("We are open from 9 to 9.", "en") != "We are open from 9 to 9."
    old = "Shop open from 9 to 9."
    assert g("hello", notes=old).check("We are open from 9 to 9.", "en") != "We are open from 9 to 9."


@pytest.mark.parametrize("notes", ["Shop timings: 10:30 to 8:30.", "Parking is behind the shop.", "On Diwali we are open till 10.", "Lunch 1 to 2."])
def test_other_notes_do_not_silence_the_code(notes: str) -> None:
    assert ours("Are you open on Saturday?", notes=notes).startswith("Yes, we are open on Saturday")


# ------------------------------------------------------------------------------------------------ 5. wrong sentences of the model
WRONG = ["Tomorrow is a normal working day.", "Sunday is a regular working day.", "We are here seven days a week.", "You can visit us seven days a week.", "We are always open.", "Our shop is always open.", "We are open Monday to Friday.", "We are open from Monday to Friday, 10:30 to 8:30.",
         "రేపు వర్కింగ్ డే అండీ.", "వారంలో ఏడు రోజులు ఉంటాం అండీ.", "వారంలో ఏడు రోజులూ షాప్ ఉంటుంది.", "ఎప్పుడూ ఓపెన్ అండీ.", "మా షాప్ ఎప్పుడూ ఓపెన్‌గానే ఉంటుంది.", "సోమవారం నుంచి శుక్రవారం వరకు ఓపెన్ అండీ.", "हम हमेशा खुले हैं जी।", "हमेशा दुकान खुली रहती है।", "हफ्ते के सातों दिन खुला है।", "सोमवार से शुक्रवार दुकान खुली रहती है।",
         "ವಾರದ ಏಳು ದಿನ ಇರ್ತೀವಿ ರೀ.", "ವಾರದ ಏಳು ದಿನವೂ ಓಪನ್ ರೀ.", "ಯಾವಾಗಲೂ ಓಪನ್ ರೀ.", "ಸೋಮವಾರದಿಂದ ಶುಕ್ರವಾರದವರೆಗೆ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತೆ."]


@pytest.mark.parametrize("said", WRONG)
def test_these_sentences_of_the_model_are_put_right(said: str) -> None:
    out = g("hello").check(said, lang(said))
    assert out != said and (says_hours(out, lang(said)) or nfc(CLOSED[lang(said)]) in out)


def test_monday_to_friday_is_right_when_it_is_so_or_was_asked() -> None:
    short: dict[str, Any] = {**WEEK, "sat": {"open": "10:30", "close": "14:00"}}
    assert g("hello", week=short).check("We are open Monday to Friday from 10:30 to 8:30.", "en") == "We are open Monday to Friday from 10:30 to 8:30."
    assert g("My son asks if you are open Monday to Friday", closed=()).check("Yes, we are open Monday to Friday.", "en") == "Yes, we are open Monday to Friday."
    assert g("hello").check("It takes seven days.", "en") == "It takes seven days."
    assert g("hello").check("ఏడు రోజులు పడుతుంది అండీ.", "te") == "ఏడు రోజులు పడుతుంది అండీ."
    assert g("hello").check("We are always open to your ideas.", "en") == "We are always open to your ideas."


# ------------------------------------------------------------------------------------------------ new ordinary questions
def test_the_code_answers_none_of_the_new_ordinary_questions() -> None:
    assert all(len(set(questions)) >= 40 for questions in NEW_ORDINARY.values())
    assert [(q, ours(q, now=now)) for questions in NEW_ORDINARY.values() for q in questions for now in (NOW, NOW.replace(hour=22)) if ours(q, now=now)] == []
