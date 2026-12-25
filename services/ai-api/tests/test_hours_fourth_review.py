"""The fourth and fifth review of the opening hours guard (24 Dec 2026): any time in the owner's notes that is not simply the saved hours is believed (a break, with or without a word for it), whether or not it can be read. The code answers nothing about today, now or an hour, turns no "no" into "we are
open", and never replaces a reply that speaks of the break. A closed day and "9 to 9" stay guarded. The shop: Monday to Saturday 10:30 to 20:30, Sunday and 25 December closed."""

# ruff: noqa: E501
from __future__ import annotations

from typing import Any

import pytest

from app.agents.register.address import gendered_words
from app.telephony import hours_guard
from app.telephony.clock_words import nfc
from tests.test_hours_second_review import CLOSED, g, lang, ours
from tests.test_hours_third_review import NO, YES
from tests.test_no_wrong_time_at_all import NOW

NOTES = ["లంచ్ ఒకటి నుంచి రెండు", "లంచ్ ఒకటి నుంచి రెండు వరకు", "భోజన విరామం 1 నుంచి 2", "భోజన విరామం 1 నుంచి 2 వరకు", "1 నుంచి 2 లంచ్", "1 నుంచి 2 వరకు లంచ్", "दोपहर 1 से 2 लंच", "दोपहर 1 से 2 तक लंच", "लंच ब्रेक एक से दो", "लंच ब्रेक एक से दो बजे", "ಊಟದ ಸಮಯ 1 ರಿಂದ 2", "ಊಟದ ಸಮಯ 1 ರಿಂದ 2 ವರೆಗೆ",
         "ಲಂಚ್ ಬ್ರೇಕ್ ಒಂದರಿಂದ ಎರಡು", "ಲಂಚ್ ಬ್ರೇಕ್ ಒಂದರಿಂದ ಎರಡು ಗಂಟೆ", "Lunch time 1pm", "Lunch 1 to 2", "Lunch 1 to 2 pm", "We take lunch at 1:30 for half an hour", "Namaz 1 to 2", "Namaz 1 to 2 pm", "Prayer break of one hour", "Closed for lunch 1 to 2", "2 to 3 lunch", "नमाज़ 1 से 2", "మధ్యాహ్నం నమాజ్ విరామం", "Lunch break. 1 to 2",
         "ಮಧ್ಯಾಹ್ನ 1 ರಿಂದ 3 ಬಂದ್", "ಒಂದರಿಂದ ಮೂರು ಬಂದ್", "दोपहर 1 से 3 क्लोज", "एक से तीन बंद", "1 నుంచి 3 మూత", "ఒకటి నుంచి మూడు వరకు మూత", "Off from 1 to 3", "Rest time 1 to 3 pm", "1 to 2:30", "1 to 3 bandh", "1-3 closed", "Lunch break.\n1 to 2", "Closed in the afternoon", "Half an hour rest in the afternoon"]
AT = (NOW.replace(day=26, hour=13, minute=30), NOW.replace(day=26, hour=14, minute=30))
ABOUT_NOW = ["Are you open now?", "Are you open?", "Are you open today?", "Are you open at 1:30 PM?", "Will you be open in half an hour?", "Are you open in the afternoon?", "షాప్ ఇప్పుడు ఓపెన్ ఉందా?", "ఈ రోజు షాప్ ఓపెన్ ఉందా?", "अभी दुकान खुली है?", "आज दुकान खुली है?", "ಈಗ ಅಂಗಡಿ ತೆರೆದಿದೆಯಾ?", "ಇವತ್ತು ಅಂಗಡಿ ತೆರೆದಿದೆಯಾ?"]
RIGHT = ["No, we are on lunch break, we open again at 2.", "We are on lunch, we open at 2.", "No, we are closed for lunch now.", "No, we open again at 2.", "We will be back at 3 after lunch.", "లేదండీ, ఇప్పుడు లంచ్ టైమ్, రెండింటికి తెరుస్తాం.", "లేదండీ, భోజన విరామం, మళ్ళీ రెండింటికి తెరుస్తాం.",
         "No, we are closed right now, please come at 2.", "We are closed now, we open at 2.", "No, we open at 2.", "ఇప్పుడు మూసి ఉంది అండీ, రెండింటికి తెరుస్తాం.", "अभी बंद है जी, दो बजे खुलेगी।", "ಈಗ ಮುಚ್ಚಿದೆ ರೀ, ಎರಡು ಗಂಟೆಗೆ ಬನ್ನಿ.",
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


@pytest.mark.parametrize("notes", ["Pooja sarees from Rs 900.", "Parking is behind the shop."])
def test_other_notes_change_nothing(notes: str) -> None:
    assert ours("Are you open now?", notes=notes).startswith("Yes, we are open today")


def test_a_closing_in_the_notes_leaves_the_answer_to_the_model() -> None:
    """The code gives no answer of its own beside a closing in the notes; a "closed" of the model stands on the day the closing is about (25 Dec 2026), any day when it has none."""
    more: dict[str, Any] = {"notes": "We are closed for Diwali on 8 November."}
    assert g("Are you open now?", **more).check("No, we are closed right now.", "en") != "No, we are closed right now."
    more = {"notes": "Closed today for a family function."}
    assert ours("Are you open now?", **more) == ""
    assert g("Are you open now?", **more).check("No, we are closed right now.", "en") == "No, we are closed right now."


@pytest.mark.parametrize("notes", ["Pooja sarees 9 yards", "Pooja sarees from Rs 900", "పూజ చీరలు 900 నుంచి", "Lunch hall on 2nd floor", "Lunch boxes, 3 sizes", "One counter for lunch boxes", "Lunch box 2 pieces 500", "Pooja sets 5 to 10 pieces", "Lunch for 10 to 20 people", "Sizes from 6 to 12", "Ages 1 to 12 kids wear",
                                   "Delivery in 2 to 3 days", "Blouse stitching 1 to 2 weeks", "పూజ సామాను 1 నుంచి 5 కేజీ", "పట్టు చీరలు 2 నుంచి 5 వేలు", "పూజ చీర 9 గజాలు", "पूजा साड़ी 9 गज", "पूजा सामान 5 से 10 किलो", "खाने की थाली 100 से 200 रुपये", "2 से 3 दिन में डिलीवरी", "ಪೂಜೆ ಸೀರೆ 9 ಗಜ", "ಊಟದ ಡಬ್ಬಿ 3 ಪೀಸ್",
                                   "ಲಂಚ್ ಬಾಕ್ಸ್ 2 ರಿಂದ 5 ಲೀಟರ್", "ಪೂಜೆ ಸಾಮಾನು 100 ರಿಂದ", "We are open from 10:30 to 8:30", "Diwali, 8 November, open 10 to 2"])
def test_numbers_that_are_no_times_and_the_saved_hours_change_nothing(notes: str) -> None:
    assert ours("Are you open now?", notes=notes).startswith("Yes, we are open today")
    assert g("Are you open now?", notes=notes).check("No, we are closed right now.", "en").startswith("Yes, we are open today")


def test_closed_now_is_still_put_right_without_a_time_in_the_notes_and_about_another_day() -> None:
    now = AT[0]
    assert g("hello", now=now).check("We are closed right now.", "en") != "We are closed right now."
    more = {"notes": "1 నుంచి 3 మూత", "now": now}
    for caller, said in (("hello", "We are closed on Monday."), ("Are you open on Monday?", "We are closed on Monday."), ("Are you open now?", "No, we are closed now, we open at 9."), ("Are you open now?", "No, we close at 5.")):
        assert g(caller, **more).check(said, "en") != said, said


def test_what_the_guard_says_itself_holds_no_sir_or_madam() -> None:
    said = [text for table in vars(hours_guard).values() if isinstance(table, dict) for value in table.values() for text in (value if isinstance(value, (list, tuple)) else [value]) if isinstance(text, str)]
    said += [ours(caller, now=now) for now in AT for caller in ABOUT_NOW]
    assert len(said) > 30 and not [text for text in said if gendered_words(text)]
