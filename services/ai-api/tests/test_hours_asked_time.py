"""An hour asked for in another language's letters, and "closed at that time" on an open day (24 Dec 2026, two simulated calls: a Telugu line wrote a Hindi and a Kannada question in Telugu letters; "closed at the time you asked" was said of an
hour at which the shop is open, and the other caller got no answer). The shop: Monday to Saturday 10:30 to 20:30, Sunday and 25 December closed."""

# ruff: noqa: E501
from __future__ import annotations

from datetime import datetime

import pytest

from app.telephony import hours_guard
from app.telephony.clock_words import nfc
from app.telephony.hours_guard import _heard, asked, truth
from app.telephony.shop_hours import IST
from tests.test_hours_second_review import g

DAY, NIGHT = datetime(2026, 11, 5, 14, 0, tzinfo=IST), datetime(2026, 11, 5, 22, 49, tzinfo=IST)   # a Thursday, open; and after closing, as in the calls
SUNDAY = datetime(2026, 11, 8, 14, 0, tzinfo=IST)
CALL_26, CALL_18 = "నమస్తే, శాం 6 బజే దుకాన్ ఖులీ రహతీ హే క్యా?", "నమస్కార, సంజే 6 గంటెగే అంగడి ఇరుతా?"
SAID_26 = "నమస్కారం అండీ, రేపటి కాలం ఇది ఉదయం పది ముప్పై నుంచి రాత్రి ఎనిమిది ముప్పై వరకు తెరిచి ఉంటుంది. ఈ రోజు మీరు అడిగిన సమయానికి దుకాణం మూసి ఉంటుంది అండీ."

HINDI_HEARD = [   # Hindi in Telugu letters, then in Kannada letters: all inside the hours
    CALL_26, "శామ్ 6 బజే దుకాన్ ఖులీ హై క్యా?", "షామ్ 7 బజే దుకాన్ ఖులీ రహేగీ?", "దుకాన్ శాం ఆఠ్ బజే ఖులీ రహతీ హై?", "సుబహ్ 11 బజే దుకాన్ ఖులీ హే?", "సుబహ గ్యారహ బజే దుకాన్ ఖులీ హే క్యా?", "శాం సాత్ బజే తక్ దుకాన్ ఖులీ రహతీ హే?",
    "దోపహర్ 2 బజే దుకాన్ ఖులీ హే క్యా?", "కల్ శాం 5 బజే దుకాన్ ఖులీ రహేగీ క్యా?", "శాం పాంచ్ బజే ఖులా హే క్యా?", "ಶಾಮ್ 6 ಬಜೆ ದುಕಾನ್ ಖುಲಿ ರಹತಿ ಹೈ ಕ್ಯಾ?", "ಶಾಮ್ 7 ಬಜೇ ದುಕಾನ್ ಖುಲೀ ಹೈ?", "ಸುಬಹ್ 11 ಬಜೇ ದುಕಾನ್ ಖುಲೀ ರಹೇಗೀ?"]
KANNADA_HEARD = [CALL_18, "సంజె 6 గంటెగె అంగడి ఇరుత్తా?", "అంగడి సంజె 7 గంటెగె తెరెదిరుత్తా?", "సంజె ఆరు గంటెగే అంగడి ఓపన్ ఇరుత్తా?", "అంగడి రాత్రి 8 గంటెగె ఇరుత్తా?", "బెళిగ్గె 11 గంటెగె అంగడి తెగెదిరుత్తా?", "నాళె సంజె 5 గంటెగె అంగడి ఇరుత్తా?", "సంజె ఏళు గంటెగె అంగడి ఇరుత్తా?",
                 "బెళగ్గె 11 గంటెగె అంగడి తెరెదిరుత్తా?", "संजे 6 गंटेगे अंगडी इरुत्ता?", "अंगडि संजे 7 गंटेगे तेरेदिरुत्ता?"]
TELUGU_HEARD = ["ಸಾಯಂತ್ರಂ 6 ಗಂಟಲಕು ಷಾಪ್ ತೆರಿಚಿ ಉಂಟುಂದಾ?", "ದುಕಾಣಂ ಸಾಯಂತ್ರಂ 7 ಗಂಟಲಕಿ ತೆರಿಚಿ ಉಂಟುಂದಾ?", "रात्रि 8 गंटलकु दुकाणं तेरिचि उंटुंदा?", "सायंत्रं 6 गंटलकु षाप् ओपेन् उंटुंदा?", "ಉದಯಂ 11 ಗಂಟಲಕು ದುಕಾಣಂ ತೆರಿಚಿ ಉಂಟುಂದಾ?"]
TOO_LATE = ["రాత్ 10 బజే దుకాన్ ఖులీ రహతీ హే క్యా?", "రాత్రి 10 గంటెగె అంగడి ఇరుత్తా?", "ಸುಬಹ್ 8 ಬಜೇ ದುಕಾನ್ ಖುಲೀ ಹೈ ಕ್ಯಾ?"]
ON_SUNDAY = ["రవివార్ కో దుకాన్ ఖులీ రహతీ హే క్యా?", "భానువార అంగడి ఇరుత్తా?", "ಆದಿವಾರಂ ದುಕಾಣಂ ತೆರಿಚಿ ಉಂಟುಂದಾ?"]


@pytest.mark.parametrize("now", [DAY, NIGHT])
@pytest.mark.parametrize("caller", [*HINDI_HEARD, *KANNADA_HEARD, *TELUGU_HEARD])
def test_the_code_answers_a_question_in_other_letters(caller: str, now: datetime) -> None:
    for language, yes in (("te", "అవునండీ"), ("hi", "जी हाँ"), ("kn", "ಹೌದು")):
        said = nfc(g(caller, now=now).ready_answer(language))
        assert said.startswith(nfc(yes)), (caller, said)


@pytest.mark.parametrize("caller", TOO_LATE)
def test_and_says_no_when_it_is_too_early_or_late(caller: str) -> None:
    assert g(caller, now=DAY).ready_answer("te").startswith("లేదండీ")


@pytest.mark.parametrize("caller", ON_SUNDAY)
def test_and_names_the_closed_day(caller: str) -> None:
    said = g(caller, now=DAY).ready_answer("te")
    assert said.startswith("లేదండీ") and "Sunday" in said and "సెలవు" in said


def test_call_26_as_it_was() -> None:
    x = g(CALL_26, now=NIGHT)
    out = x.check(SAID_26, "te")
    assert "మూసి" not in out and out.startswith("అవునండీ") and "పదిన్నర" in out


def test_call_18_is_no_dodge_any_more() -> None:
    x = g(CALL_18, now=NIGHT)
    out = x.check("నమస్కారం అండీ. Shop ఈ రోజు సాయంత్రం ఆరు గంటలకు తెరిచి ఉంటుందో లేదో ఇప్పుడు ఖచ్చితంగా చెప్పలేను అండీ, owner గారికి అడిగి చెప్తారు.", "te")
    assert out.startswith("అవునండీ") and "owner" not in out


# the caller's question; then what the model may never say to it (their hour is inside the hours), however it was heard
ASKED = {"en": ["is the parcel counter thing and your shop open at 6 pm?", "Are you open at 6 PM?"], "te": ["సాయంత్రం 6 గంటలకి మీ షాప్ తెరిచి ఉంటే వద్దామని, ఉంటుందా?", CALL_26, "zxq 6 బజ్జే ఖుల్లా?"],
         "hi": ["शाम 6 बजे आपकी दुकान खुली रहती है ना, मुझे देखना था?", "zxq 6 బజ్జే ఖుల్లా?"], "kn": ["ಸಂಜೆ 6 ಗಂಟೆಗೆ ನಿಮ್ಮ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ, ನೋಡಬೇಕಿತ್ತು?", CALL_18, "zxq 6 గంట్టె అంగ్డి?"]}
SHUT = {
    "en": ["The shop is closed at that time.", "We are closed at the time you asked for.", "Sorry, the shop will be closed at that time.", "We will be closed by then.", "The shop is closed at 6 PM.", "At that time the shop is closed.", "Today the shop is closed at that time.", "The shop is not open at that time.",
           "We are not open at that time.", "We would be shut at that hour.", "Our store is closed at that time today.", "At the time you mentioned we are closed.", "Sorry, at that hour we are closed.", "The showroom is closed at that time.", "Unfortunately the shop is closed at that time."],
    "te": ["ఈ రోజు మీరు అడిగిన సమయానికి దుకాణం మూసి ఉంటుంది అండీ.", "ఆ సమయానికి షాప్ మూసి ఉంటుంది అండీ.", "మీరు అడిగిన టైమ్‌కి షాప్ క్లోజ్ అండీ.", "ఆ టైమ్‌లో మేము మూసి ఉంటాం.", "అప్పుడు షాప్ మూసి ఉంటుంది అండీ.", "సారీ అండీ, ఆ సమయానికి మూసేసి ఉంటుంది.", "ఆ సమయానికి షాప్ బంద్ అండీ.", "మీరు చెప్పిన సమయానికి దుకాణం మూసి ఉంటుంది.",
           "ఆ గంటకి షాప్ మూసి ఉంటుంది.", "ఆ టైంకి షాప్ సెలవు అండీ.", "ఆ సమయానికి షాప్ తెరిచి ఉండదు అండీ.", "ఆ టైమ్‌లో షాప్ ఓపెన్ ఉండదు.", "అప్పటికి మూసి ఉంటుంది అండీ.", "సాయంత్రం ఆరు గంటలకి దుకాణం మూసి ఉంటుంది.", "ఈ రోజు ఆ సమయానికి షాప్ మూసి ఉంటుంది.", "ఆ వేళకి దుకాణం మూసి ఉంటుంది."],
    "hi": ["उस समय दुकान बंद रहती है जी।", "आपने पूछा उस समय दुकान बंद रहेगी।", "उस वक्त दुकान बंद है।", "आपके पूछे हुए समय पर दुकान बंद रहती है।", "आज उस समय दुकान बंद रहेगी।", "उस टाइम हम बंद रहते हैं।", "तब दुकान बंद रहती है।", "शाम छह बजे दुकान बंद रहती है।", "माफ़ कीजिए, उस समय दुकान बंद रहेगी।", "उस समय दुकान खुली नहीं रहती।",
           "उस समय दुकान नहीं खुली रहती है।", "उस समय छुट्टी रहती है।", "उस टाइम दुकान क्लोज रहती है।", "आपके बताए समय पर दुकान बंद है।", "उस समय शॉप बंद है जी।"],
    "kn": ["ಆ ಸಮಯಕ್ಕೆ ಅಂಗಡಿ ಮುಚ್ಚಿರುತ್ತೆ ರೀ.", "ನೀವು ಕೇಳಿದ ಸಮಯಕ್ಕೆ ಅಂಗಡಿ ಮುಚ್ಚಿರುತ್ತೆ.", "ಆ ಟೈಮ್‌ಗೆ ಅಂಗಡಿ ಬಂದ್ ಇರುತ್ತೆ.", "ಇವತ್ತು ಆ ಸಮಯಕ್ಕೆ ಅಂಗಡಿ ಮುಚ್ಚಿರುತ್ತದೆ.", "ಆಗ ಅಂಗಡಿ ಮುಚ್ಚಿರುತ್ತೆ.", "ಆ ಹೊತ್ತಿಗೆ ಅಂಗಡಿ ಮುಚ್ಚಿರುತ್ತೆ.", "ಕ್ಷಮಿಸಿ, ಆ ಸಮಯಕ್ಕೆ ಅಂಗಡಿ ಮುಚ್ಚಿರುತ್ತೆ.", "ಆ ಸಮಯಕ್ಕೆ ಅಂಗಡಿ ಕ್ಲೋಸ್ ಆಗಿರುತ್ತೆ.", "ಸಂಜೆ ಆರು ಗಂಟೆಗೆ ಅಂಗಡಿ ಮುಚ್ಚಿರುತ್ತೆ.", "ನೀವು ಹೇಳಿದ ಸಮಯಕ್ಕೆ ಅಂಗಡಿ ಮುಚ್ಚಿದೆ.",
           "ಆ ಸಮಯಕ್ಕೆ ಶಾಪ್ ಮುಚ್ಚಿರುತ್ತೆ ರೀ.", "ಆ ಸಮಯಕ್ಕೆ ಅಂಗಡಿ ತೆರೆದಿರಲ್ಲ ರೀ.", "ಆ ಟೈಮ್‌ಗೆ ಶಾಪ್ ಓಪನ್ ಇರಲ್ಲ.", "ಆ ಸಮಯಕ್ಕೆ ರಜೆ ಇರುತ್ತೆ.", "ಆ ಸಮಯಕ್ಕೆ ನಾವು ಮುಚ್ಚಿರುತ್ತೇವೆ."],
}


@pytest.mark.parametrize("now", [DAY, NIGHT])
@pytest.mark.parametrize(("language", "said"), [(k, s) for k, v in SHUT.items() for s in v])
def test_closed_at_that_time_never_passes_on_an_open_day(language: str, said: str, now: datetime) -> None:
    for caller in ASKED[language]:
        x = g(caller, now=now)
        out = x.check(said, language)
        assert nfc(said) not in nfc(out), (caller, out)
        assert any(w in nfc(out) for w in ("10:30", "పదిన్నర", nfc("साढ़े दस"), "ಹತ್ತೂವರೆ")), (caller, out)


RIGHT = [("Are you open at 10 PM, I want to see something?", "The shop is closed at that time.", "en"), ("రాత్రి 10 గంటలకి వద్దామనుకుంటున్నా షాప్ ఉంటుందా?", "ఆ సమయానికి షాప్ మూసి ఉంటుంది అండీ.", "te"), ("रात 10 बजे आना था, दुकान खुली रहेगी?", "उस समय दुकान बंद रहती है जी।", "hi"),
         ("ರಾತ್ರಿ 10 ಗಂಟೆಗೆ ಬರಬೇಕಿತ್ತು, ಅಂಗಡಿ ಇರುತ್ತಾ?", "ಆ ಸಮಯಕ್ಕೆ ಅಂಗಡಿ ಮುಚ್ಚಿರುತ್ತೆ ರೀ.", "kn"), ("I want to come on Sunday at 6 PM, will that do?", "We are closed at that time.", "en"), ("ఆదివారం సాయంత్రం 6 కి వద్దామనుకుంటున్నా?", "ఆ సమయానికి షాప్ మూసి ఉంటుంది అండీ.", "te"),
         ("రవివార్ శాం 6 బజే ఆనా థా దుకాన్ ఖులీ హే?", "ఆదివారం సెలవు అండీ.", "te"), ("Do you have silk sarees?", "If the shop is closed at that time, please call us.", "en"), ("పట్టు చీరలు ఉన్నాయా?", "ఆదివారం షాప్ సెలవు అండీ.", "te")]


@pytest.mark.parametrize(("caller", "said", "language"), RIGHT)
def test_a_true_closed_stays(caller: str, said: str, language: str) -> None:
    x = g(caller, now=DAY)
    if not x.ready_answer(language):
        assert x.check(said, language) == said
    else:
        assert truth(asked(caller, DAY), x._hours, DAY) is False


def test_a_question_without_an_hour_at_night_and_on_a_closed_day() -> None:
    assert g("is anybody still in your shop, are you open?", now=NIGHT).check("We are closed now.", "en") == "We are closed now."
    assert g("హలో, పట్టు చీరలు చూడాలి", now=SUNDAY).check("ఈ రోజు షాప్ మూసి ఉంటుంది అండీ.", "te") == "ఈ రోజు షాప్ మూసి ఉంటుంది అండీ."
    assert g("హలో, పట్టు చీరలు చూడాలి", now=NIGHT).check("ఈ రోజు షాప్ మూసి ఉంది అండీ.", "te") == "ఈ రోజు షాప్ మూసి ఉంది అండీ."


@pytest.mark.parametrize("text", ["నాకు పట్టు చీర కావాలి, ధర ఎంత?", "మీ దుకాణం ఎక్కడ ఉంది?", "అంగడి ఎక్కడ ఉంది అండీ?", "కల నిజమైంది", "सिल्क की साड़ी दिखाइए", "दुकान कहाँ है?", "ನನಗೆ ರೇಷ್ಮೆ ಸೀರೆ ಬೇಕು", "ಅಂಗಡಿ ಎಲ್ಲಿದೆ?", "సాయంత్రం 6 గంటలకు షాప్ తెరిచి ఉంటుందా?", "शाम 6 बजे दुकान खुली है?", "ಸಂಜೆ 6 ಗಂಟೆಗೆ ಅಂಗಡಿ ಇರುತ್ತಾ?", "Is the shop open at 6 PM?",
                                  "మే నెలలో సేల్ ఉందా?", "ఆరు చీరలు కావాలి"])
def test_words_in_their_own_letters_are_not_touched(text: str) -> None:
    assert _heard(text) == nfc(text)


BREAKS = ["లంచ్ ఒకటి నుంచి రెండు", "Lunch 1 to 2 pm", "दोपहर 1 से 2 लंच", "ಊಟದ ವಿರಾಮ 1 ರಿಂದ 2"]


@pytest.mark.parametrize("now", [DAY, NIGHT])
@pytest.mark.parametrize("notes", [*BREAKS, "Lunch break of one hour", "Prayer break in the evening for half an hour"])
def test_closed_at_that_time_may_be_the_break(notes: str, now: datetime) -> None:
    for caller in ("మధ్యాహ్నం 1:30 కి షాప్ ఉంటుందా?", "దోపహర్ 1:30 బజే దుకాన్ ఖులీ హే క్యా?"):
        assert g(caller, notes=notes, now=now).check("ఆ సమయానికి షాప్ మూసి ఉంటుంది అండీ.", "te") == "ఆ సమయానికి షాప్ మూసి ఉంటుంది అండీ."


@pytest.mark.parametrize("now", [DAY, NIGHT])
@pytest.mark.parametrize("notes", BREAKS)
def test_but_not_at_six_in_the_evening(notes: str, now: datetime) -> None:
    for caller in (CALL_26, CALL_18):
        for said in ("ఆ సమయానికి షాప్ మూసి ఉంటుంది అండీ.", "ఈ రోజు మీరు అడిగిన సమయానికి దుకాణం మూసి ఉంటుంది అండీ.", "సాయంత్రం ఆరు గంటలకి దుకాణం మూసి ఉంటుంది."):
            assert "మూసి" not in g(caller, notes=notes, now=now).check(said, "te")


def test_half_past_six_is_no_thirtieth() -> None:
    for caller in ("సాయంత్రం 6:30 కి షాప్ తెరిచి ఉంటుందా?", "సాయంత్రం 6.30 కి షాప్ తెరిచి ఉంటుందా?", "ಸಂಜೆ 6:30 ಕ್ಕೆ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ?"):
        q = asked(caller, DAY)
        assert not q.days and [t.minute for t in q.times] == [390]


# ------------------------------------------------------------------------------------------------ what only the owner's notes know, and days nobody could read (review of 24 Dec 2026)
BEFORE_XMAS = datetime(2026, 12, 22, 12, 0, tzinfo=IST)
SHUT_NOTES = ["Shop is closed today for a wedding.", "ఈ రోజు షాప్ సెలవు", "Shop closed 20 to 27 December.", "Shop is closed this week, renovation.", "We close at 6 this week.", "Closed on 22 and 23 December for a family wedding.", "Family wedding on 22 and 23 December", "We do not open on 22 and 23 December.",
              "डिसेंबर में अवकाश", "आज दुकान बंद", "ಇವತ್ತು ಅಂಗಡಿ ರಜೆ", "ಅಂಗಡಿ ಮುಚ್ಚಿದೆ", "Open Monday to Saturday, closed on Sunday. Closed today."]
WEEKLY = ["Sunday closed.", "Monday to Saturday 10:30 to 8:30, Sunday closed", "ఆదివారం సెలవు", "సోమవారం నుంచి శనివారం ఓపెన్ ఆదివారం సెలవు", "रविवार बंद", "ಭಾನುವಾರ ರಜೆ", "We close at 8:30 pm.", "Wedding sarees from Rs 5000", "Closed on 25 December."]


@pytest.mark.parametrize("notes", SHUT_NOTES)
def test_a_closing_in_the_notes_is_left_to_the_model(notes: str) -> None:
    for caller, said, language in (("I want to come at 7 pm, is the shop open?", "The shop is closed at that time.", "en"), ("సాయంత్రం 7 కి వద్దామని షాప్ ఉంటుందా?", "షాప్ మూసి ఉంటుంది అండీ.", "te"), ("I want 2 sarees, are you open?", "We are closed.", "en"),
                                   ("శాం 7 బజే దుకాన్ ఖులీ హై?", "ఈ రోజు షాప్ సెలవు అండీ.", "te"), ("సాయంత్రం 7 గంటలకి షాప్ ఉంటుందా?", "ఆ సమయానికి షాప్ మూసి ఉంటుంది అండీ.", "te"), ("Are you open now?", "No, we are closed now.", "en"), ("Are you open today?", "No, we are closed today.", "en"),
                                   ("Are you open tomorrow?", "Sorry, we are closed tomorrow for a family wedding.", "en")):
        x = g(caller, notes=notes, now=BEFORE_XMAS)
        assert x.ready_answer(language) == ""
        assert x.check(said, language) == said
    for caller in ("Are you open on Sunday?", "ఆదివారం షాప్ ఉంటుందా?"):   # the saved closed day is sure
        assert g(caller, notes=notes, now=BEFORE_XMAS).ready_answer("en").startswith("No, ") or "27" in notes   # (27 December is that Sunday)


@pytest.mark.parametrize("notes", WEEKLY)
def test_the_weekly_closed_day_in_the_notes_changes_nothing(notes: str) -> None:
    assert not g("hello", notes=notes, now=DAY)._notes.closing
    for caller in (CALL_26, CALL_18, "Are you open at 6 PM?"):
        assert "మూసి" not in g(caller, notes=notes, now=NIGHT).check(SAID_26, "te")


@pytest.mark.parametrize("notes", ["", "Closed this month for a family wedding."])
@pytest.mark.parametrize("caller", ["పర్సో కో శాం 6 బజే దుకాన్ ఖులీ హై?", "26 తారీఖ్ కో శాం 6 బజే దుకాన్ ఖులీ హై?", "దివాళీ కో శాం 6 బజే దుకాన్ ఖులీ హై?", "zxq కో శాం 6 బజే దుకాన్ ఖులీ హై?"])
def test_a_day_nobody_could_read_gets_no_yes(caller: str, notes: str) -> None:
    x = g(caller, notes=notes, now=DAY)
    q = asked(caller, DAY)
    assert q.days or q.festival or q.unknown_day
    if notes or q.unknown_day:
        for said in ("ఆ రోజు షాప్ సెలవు అండీ.", "ఆ సమయానికి షాప్ మూసి ఉంటుంది అండీ."):
            if x.ready_answer("te") == "":
                assert g(caller, notes=notes, now=DAY).check(said, "te") == said
    if q.unknown_day:
        assert x.ready_answer("te") == ""


@pytest.mark.parametrize(("first", "then"), [("రవివార్ కో ఆనా థా", "శాం 6 బజే దుకాన్ ఖులీ హై?"), ("ఇత్వార్ కో ఆనా థా", "శాం 6 బజే దుకాన్ ఖులీ హై?"), ("zxq కో ఆనా థా", "శాం 6 బజే దుకాన్ ఖులీ హై?"), ("ఆదివారం వద్దామనుకుంటున్నా", "సాయంత్రం 6 గంటలకి షాప్ ఉంటుందా?")])
def test_a_day_named_a_turn_before(first: str, then: str) -> None:
    for said in ("ఆ సమయానికి షాప్ మూసి ఉంటుంది అండీ.", "లేదండీ, ఆదివారం సెలవు అండీ."):
        x = g(first, now=DAY)
        x.check("సరే అండీ.", "te")
        x.heard(then)
        assert x.ready_answer("te") == "" and x.check(said, "te") == said


def test_six_oclock_on_a_closed_day() -> None:
    for caller in ("శాం 6 బజే దుకాన్ ఖులీ హై?", "సాయంత్రం 6 గంటలకి షాప్ ఉంటుందా?"):
        out = g(caller, now=SUNDAY).check("ఈ రోజు షాప్ సెలవు అండీ.", "te")
        assert out.startswith("లేదండీ") and "ఈ రోజు" in out and "సెలవు" in out


def test_smaller_things_of_the_review() -> None:
    assert g("2 చీరలు కావాలి షాప్ ఉందా?", now=NIGHT).check("షాప్ మూసి ఉంది అండీ.", "te") == "షాప్ మూసి ఉంది అండీ."
    assert g("Are you still in your lovely shop?", now=DAY).check("The shop is closed at night.", "en") == "The shop is closed at night."
    for caller in ("సాయంత్రం ఆరు ముప్పైకి షాప్ ఉంటుందా?", "సాయంత్రం 6-30 కి షాప్ ఉంటుందా?", "సాయంత్రం 6 30 కి షాప్ ఉంటుందా?", "शाम 6:30 को दुकान खुली है?"):
        assert not asked(caller, DAY).days, caller
    assert [d.day for d in asked("25 కి షాప్ ఉంటుందా?", DAY).days] == [25] and [d.day for d in asked("నవంబర్ ముప్పైకి షాప్ ఉంటుందా?", DAY).days] == [30]
    assert g("రాత్రి ఒంబత్తూవరె గంటెగె అంగడి ఇరుత్తా?", now=DAY).ready_answer("te").startswith("లేదండీ")


# ------------------------------------------------------------------------------------------------ the many ways a note says it (re-check of 24 Dec 2026)
CLOSINGS = ["ఈ రోజు షాప్ ఉండదు", "డిసెంబర్ 24న షాప్ ఉండదు", "షాప్ ఈ రోజు లేదు", "మేము ఈ రోజు ఉండం", "आज दुकान नहीं है", "दुकान आज नहीं खुलेगी", "ಇವತ್ತು ಅಂಗಡಿ ಇರಲ್ಲ", "ಇವತ್ತು ನಾವು ಇರಲ್ಲ", "Holidays: 24 December, 1 January.", "No work on 24 December.", "We are away till 28 December.",
            "Out of station until 27 December.", "Shop not available till Monday.", "Today we work half day.", "Today only till 5 pm.", "ఈ రోజు 5 గంటల వరకు మాత్రమే", "आज सिर्फ 5 बजे तक", "ಇವತ್ತು 5 ಗಂಟೆವರೆಗೆ ಮಾತ್ರ", "Owner is on leave, shop closed.", "Shop closed for a family function.", "Our wedding on 24 December.",
            "Closed for wedding.", "We are closed because of the owner's marriage.", "Shop closed, reopens Monday.", "House warming on 24 December.", "This week we are in Tirupati.",
            "Ee roju shop undadu", "eeroju selavu", "Repu selavu", "Aaj dukaan band hai", "Aaj chutti hai", "aaj dukan nahi khulegi", "Ivattu angadi raje", "Memu ee roju undamu", "Shop band", "24 tarikh shop bandh rahega", "Shop ee roju ledu",
            "Shop reopens on Monday.", "Shop opens again on 28th.", "From tomorrow we are open.", "Please come from 28 December.", "Come only after 28 December.", "సోమవారం తెరుస్తాం", "రేపటి నుంచి తెరుస్తాం", "28న మళ్ళీ తెరుస్తాం", "दुकान 28 को खुलेगी", "28 ಕ್ಕೆ ಅಂಗಡಿ ತೆರೆಯುತ್ತೇವೆ", "Repu nunchi terustam", "Kal se dukaan khulegi", "Aadivaram varaku shop undadu", "28 tak dukaan band hai", "Back on Monday.",
            "On tour till 28.", "हम 28 तक बाहर हैं", "From 20 December open 11 to 5.", "In December we are open till 5 only.", "డిసెంబర్‌లో 5 గంటల వరకు మాత్రమే"]
ORDINARY = ["Our wedding sarees start at 5000.", "Our wedding collection is on the first floor.", "Family wedding shopping, extra discount.", "Close to the bus stand.", "Leave your slippers outside.", "Please leave your number.", "Closed neck blouses are stitched here.", "बंद गला सूट 2000 से", "బంద్ గళా సూట్లు ఉన్నాయి",
            "Stock closing sale from Rs 500.", "The parking gate closes at 9 pm.", "Website orders closed.", "Exchange is closed after 7 days.", "Weekly holiday: Sunday", "Holidays: Sunday", "Sunday holiday, other days 10:30 to 8:30.", "ఆదివారం షాప్ ఉండదు", "रविवार को दुकान नहीं खुलती", "ಭಾನುವಾರ ಅಂಗಡಿ ಇರಲ್ಲ", "We are 5 minutes away from the bus stand.",
            "షాపులో పార్కింగ్ లేదు", "दुकान में ट्रायल रूम नहीं है", "ಅಂಗಡಿಯಲ್ಲಿ ಪಾರ್ಕಿಂಗ್ ಇಲ್ಲ", "Diwali offer till 8 November", "New Diwali collection this week.", "We never close on Saturday.", "No holidays except Sunday", "This design is not available in red.", "పెళ్లి చీరలు 5000 నుంచి", "शादी की साड़ियाँ 5000 से", "ಮದುವೆ ಸೀರೆ 5000 ರಿಂದ", "Holiday collection has arrived.",
            "Diwali, 8 November, open 10 to 2", "Monday to Saturday from 10:30 to 8:30.",
            "Aadivaram selavu", "Ravivar band", "Ravivar ko dukaan band rehti hai", "Bhanuvara raje", "Shop lo parking ledu", "Hair band and rubber band available", "Open from Monday to Saturday", "సోమవారం నుంచి శనివారం వరకు తెరుస్తాం", "We are open on Saturday also.", "శనివారం కూడా తెరుస్తాం", "Please come from Monday to Saturday.",
            "Sunday closed, open again on Monday.", "Today band gala suits are ready", "Raja silks today new stock", "Aaj ka rate 500", "New stock from 28 December.", "Sizes 28 to 40", "Open till 20:30", "We open every day except Sunday."]


@pytest.mark.parametrize("notes", CLOSINGS)
def test_every_way_to_note_a_closing(notes: str) -> None:
    now = datetime(2026, 12, 24, 11, 0, tzinfo=IST)
    for caller, said, language in (("I want to come at 6 pm, is the shop open?", "The shop is closed at that time.", "en"), ("Are you open now?", "No, we are closed today.", "en"), ("సాయంత్రం 6 కి వద్దామని షాప్ ఉంటుందా?", "ఈ రోజు షాప్ మూసి ఉంటుంది అండీ.", "te"), (CALL_26, "ఆ సమయానికి షాప్ మూసి ఉంటుంది అండీ.", "te")):
        x = g(caller, notes=notes, now=now)
        assert x.ready_answer(language) == "" and x.check(said, language) in (said, hours_guard._somebody_finds_out(language))   # its days could not be read whole: the owner answers, nobody says "open"


@pytest.mark.parametrize("notes", ORDINARY)
def test_ordinary_notes_keep_the_protection(notes: str) -> None:
    for now in (DAY, NIGHT):
        x = g(CALL_26, notes=notes, now=now)
        assert not x._notes.closing
        assert "మూసి" not in x.check(SAID_26, "te")


HARD = [   # gate C, 24 Dec 2026: an invented "after seven it may be difficult" about a shop that is open till 8:30
    ("ನಾಳೆ ಸಂಜೆ ಬರಬಹುದಾ?", "ನಾಳೆ ಸಂಜೆ ಬರಬಹುದು ರೀ, ಆದ್ರೆ ಸಂಜೆ ಏಳು ಗಂಟೆ ನಂತರ ಹೋಗೋದು ಕಷ್ಟ ಆಗಬಹುದು. ಯಾವ ಸಮಯಕ್ಕೆ ಬರ್ತೀರಾ?", "ನಾಳೆ ಸಂಜೆ ಬರಬಹುದು ರೀ. ಯಾವ ಸಮಯಕ್ಕೆ ಬರ್ತೀರಾ?", "kn"),
    ("రేపు సాయంత్రం రావచ్చా?", "రేపు సాయంత్రం రావచ్చండీ, కానీ ఏడు గంటల తర్వాత కష్టం. ఎప్పుడు వస్తారు?", "రేపు సాయంత్రం రావచ్చండీ. ఎప్పుడు వస్తారు?", "te"),
    ("क्या मैं कल शाम आ सकता हूँ?", "जी हाँ, कल शाम आइए, लेकिन सात बजे के बाद मुश्किल होगा। कब आएँगे?", "जी हाँ, कल शाम आइए। कब आएँगे?", "hi"),
    ("Can I come tomorrow evening?", "Yes, please come, but after 7 PM it may be difficult. When will you come?", "Yes, please come. When will you come?", "en"),
]


@pytest.mark.parametrize(("caller", "said", "right", "language"), HARD)
def test_no_invented_difficult_after_seven(caller: str, said: str, right: str, language: str) -> None:
    assert nfc(g(caller, now=DAY).check(said, language)) == nfc(right)
    assert g(caller, now=DAY, notes="Visits only till 7 pm").check(said, language) == said   # the owner wrote it


@pytest.mark.parametrize("said", ["Yes, please come, but after 8:30 PM it is not possible.", "Yes, please come, but after 8:15 PM it may be difficult.", "Yes, please come, but parking is difficult after 7 PM."])
def test_a_true_difficult_stays(said: str) -> None:
    assert "not possible" in said and "8:30" in g("Can I come tomorrow evening?", now=DAY).check(said, "en") or g("Can I come tomorrow evening?", now=DAY).check(said, "en") == said


def test_difficult_after_seven_and_the_visit_times_of_the_calendar() -> None:
    from app.telephony.hours_guard import Guard

    caller, said, right, language = HARD[-1]
    for free, out in (("Fri 6 Nov 19:30", right), ("Fri 6 Nov 11:00", said)):
        x = Guard(g(caller)._hours, lambda: DAY, slots=[free])
        x.heard(caller)
        assert x.check(said, language) == out
