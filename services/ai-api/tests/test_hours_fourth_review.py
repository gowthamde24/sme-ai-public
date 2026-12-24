"""The fourth review of the opening hours guard (24 Dec 2026): a break that the owner's notes name (lunch, prayer) is believed whether or not its time can be read. The code answers nothing about today, now or an hour, turns no "no" into "we are
open", and never replaces a reply that speaks of the break. A closed day and "9 to 9" stay guarded. The shop: Monday to Saturday 10:30 to 20:30, Sunday and 25 December closed."""

# ruff: noqa: E501
from __future__ import annotations

import pytest

from app.telephony.clock_words import nfc
from tests.test_hours_second_review import CLOSED, g, lang, ours
from tests.test_hours_third_review import NO, YES
from tests.test_no_wrong_time_at_all import NOW

NOTES = ["లంచ్ ఒకటి నుంచి రెండు", "లంచ్ ఒకటి నుంచి రెండు వరకు", "భోజన విరామం 1 నుంచి 2", "భోజన విరామం 1 నుంచి 2 వరకు", "1 నుంచి 2 లంచ్", "1 నుంచి 2 వరకు లంచ్", "दोपहर 1 से 2 लंच", "दोपहर 1 से 2 तक लंच", "लंच ब्रेक एक से दो", "लंच ब्रेक एक से दो बजे", "ಊಟದ ಸಮಯ 1 ರಿಂದ 2", "ಊಟದ ಸಮಯ 1 ರಿಂದ 2 ವರೆಗೆ",
         "ಲಂಚ್ ಬ್ರೇಕ್ ಒಂದರಿಂದ ಎರಡು", "ಲಂಚ್ ಬ್ರೇಕ್ ಒಂದರಿಂದ ಎರಡು ಗಂಟೆ", "Lunch time 1pm", "Lunch 1 to 2", "Lunch 1 to 2 pm", "We take lunch at 1:30 for half an hour", "Namaz 1 to 2", "Namaz 1 to 2 pm", "Prayer break of one hour", "Closed for lunch 1 to 2", "2 to 3 lunch", "नमाज़ 1 से 2", "మధ్యాహ్నం నమాజ్ విరామం", "Lunch break. 1 to 2"]
AT = (NOW.replace(day=26, hour=13, minute=30), NOW.replace(day=26, hour=14, minute=30))
ABOUT_NOW = ["Are you open now?", "Are you open?", "Are you open today?", "Are you open at 1:30 PM?", "Will you be open in half an hour?", "Are you open in the afternoon?", "షాప్ ఇప్పుడు ఓపెన్ ఉందా?", "ఈ రోజు షాప్ ఓపెన్ ఉందా?", "अभी दुकान खुली है?", "आज दुकान खुली है?", "ಈಗ ಅಂಗಡಿ ತೆರೆದಿದೆಯಾ?", "ಇವತ್ತು ಅಂಗಡಿ ತೆರೆದಿದೆಯಾ?"]
RIGHT = ["No, we are on lunch break, we open again at 2.", "We are on lunch, we open at 2.", "No, we are closed for lunch now.", "No, we open again at 2.", "We will be back at 3 after lunch.", "లేదండీ, ఇప్పుడు లంచ్ టైమ్, రెండింటికి తెరుస్తాం.", "లేదండీ, భోజన విరామం, మళ్ళీ రెండింటికి తెరుస్తాం.",
         "जी नहीं, अभी लंच है, दो बजे खुलेगी।", "जी नहीं, अभी खाने का समय है, दुकान बंद है।", "ಇಲ್ಲ ರೀ, ಈಗ ಊಟದ ಸಮಯ, ಎರಡು ಗಂಟೆಗೆ ತೆಗೀತೀವಿ.", "ಇಲ್ಲ ರೀ, ಊಟದ ವಿರಾಮ, ಮತ್ತೆ ಎರಡು ಗಂಟೆಗೆ ತೆರೆಯುತ್ತೇವೆ."]


@pytest.mark.parametrize("end", ["", "."])
@pytest.mark.parametrize("notes", NOTES)
def test_a_break_in_the_notes_is_believed_however_it_is_written(notes: str, end: str) -> None:
    for now in AT:
        for caller in ABOUT_NOW:
            language = lang(caller)
            more = {"notes": notes + end, "now": now}
            assert ours(caller, **more) == ""
            for said in (YES[language], NO[language], *(r for r in RIGHT if lang(r) == language)):
                assert g(caller, **more).check(said, language) == said


@pytest.mark.parametrize("notes", NOTES)
def test_a_closed_day_and_wrong_hours_stay_guarded_beside_a_break(notes: str) -> None:
    more = {"notes": notes, "now": AT[0]}
    for caller in ("Are you open tomorrow?", "is the shop working on sunday"):   # tomorrow is Sunday
        x = g(caller, **more)
        ready = x.ready_answer("en")
        out = " ".join(p for p in (x.check(ready, "en") if ready else "", x.check("Yes.", "en")) if p)
        assert CLOSED["en"] in out and not out.startswith("Yes")
    for wrong in ("We are open from 9 to 9.", "We are open on Sunday.", "We break for lunch, we are open on Sunday.", "We are open from 9 to 9, with a lunch break."):
        assert g("hello", **more).check(wrong, "en") != wrong
    late = {"notes": notes, "now": NOW.replace(day=26, hour=22)}
    assert nfc(g("Are you open now?", **late).check("Yes.", "en")).startswith("We are closed now.")


@pytest.mark.parametrize("notes", ["Pooja sarees from Rs 900.", "Parking is behind the shop.", "We are closed for Diwali on 8 November."])
def test_other_notes_change_nothing(notes: str) -> None:
    assert ours("Are you open now?", notes=notes).startswith("Yes, we are open today")
