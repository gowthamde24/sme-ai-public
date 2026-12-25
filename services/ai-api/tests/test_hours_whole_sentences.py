"""A sentence about the hours is said whole, left out whole or replaced by the code's own (gate C, 24 Dec 2026: "दुकान का आम समय सोमवार से शनिवार।" had lost its right times, and "त्योहार के दिन की खास जानकारी" stopped in the middle)."""

# ruff: noqa: E501
from __future__ import annotations

from datetime import datetime

import pytest

from app.conversation.chunker import ClauseBuffer
from app.telephony.clock_words import nfc
from app.telephony.hours_guard import Guard, _says_something
from app.telephony.shop_hours import IST
from tests.test_hours_second_review import g

TUESDAY = datetime(2026, 12, 22, 11, 0, tzinfo=IST)
DAY, NIGHT = datetime(2026, 12, 24, 11, 0, tzinfo=IST), datetime(2026, 12, 24, 22, 49, tzinfo=IST)


def said(caller: str, reply: str, language: str, now: datetime = DAY, *, first: bool = False, notes: str = "", slots: tuple[str, ...] = ()) -> str:
    """The reply as the voice gets it: in the pieces a call cuts, with the code's own answer said first when `first`."""
    x = g(caller, now=now, notes=notes)
    if slots:
        x = Guard(x._hours, lambda: now, slots=slots)
        x.heard(caller)
    buf, out = ClauseBuffer(x.holds), []
    if first and (ours := x.ready_answer(language)):
        buf.already_started()
        out.append(x.check(ours, language))
    for i in range(0, len(reply), 4):
        out += [x.check(p, language) for p in buf.feed(reply[i:i + 4])]
    out += [x.check(p, language) for p in buf.flush()]
    return nfc(" ".join(p for p in out if p))


FESTIVAL = {
    "hi": ("त्योहार के दिन दुकान खुली रहती है?", "जी, त्योहार के दिन की खास जानकारी मेरे पास नहीं है। owner जी आपको कन्फर्म करके बताएँगी। ", "दुकान का आम समय सोमवार से शनिवार, सुबह साढ़े दस बजे से रात साढ़े आठ बजे तक है, रविवार बंद रहता है।",
           "दुकान का आम समय सोमवार से शनिवार, सुबह नौ बजे से रात साढ़े आठ बजे तक है, रविवार बंद रहता है।"),
    "te": ("పండగ రోజు షాప్ ఉంటుందా?", "పండగ రోజు గురించి నాకు ఖచ్చితంగా తెలియదండీ, owner గారిని అడిగి చెప్తాం. ", "మామూలుగా సోమవారం నుంచి శనివారం వరకు, ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటాం, ఆదివారం సెలవు అండీ.",
           "మామూలుగా సోమవారం నుంచి శనివారం వరకు, ఉదయం తొమ్మిది నుంచి రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటాం, ఆదివారం సెలవు అండీ."),
    "kn": ("ಹಬ್ಬದ ದಿನ ಅಂಗಡಿ ಇರುತ್ತಾ?", "ಹಬ್ಬದ ದಿನದ ಬಗ್ಗೆ ನನಗೆ ಖಚಿತ ಮಾಹಿತಿ ಇಲ್ಲ ರೀ, owner ಹತ್ರ ಕೇಳಿ ಹೇಳ್ತೀವಿ. ", "ಸಾಮಾನ್ಯವಾಗಿ ಸೋಮವಾರದಿಂದ ಶನಿವಾರದವರೆಗೆ, ಬೆಳಿಗ್ಗೆ ಹತ್ತೂವರೆ ಗಂಟೆಯಿಂದ ರಾತ್ರಿ ಎಂಟೂವರೆ ಗಂಟೆವರೆಗೆ ತೆರೆದಿರುತ್ತೆ, ಭಾನುವಾರ ರಜೆ ರೀ.",
           "ಸಾಮಾನ್ಯವಾಗಿ ಸೋಮವಾರದಿಂದ ಶನಿವಾರದವರೆಗೆ, ಬೆಳಿಗ್ಗೆ ಒಂಬತ್ತು ಗಂಟೆಯಿಂದ ರಾತ್ರಿ ಎಂಟೂವರೆ ಗಂಟೆವರೆಗೆ ತೆರೆದಿರುತ್ತೆ, ಭಾನುವಾರ ರಜೆ ರೀ."),
    "en": ("Are you open on festival days?", "Festival day hours aren't something I have here, so the owner will get back to you on that. ", "Our usual hours are Monday to Saturday, from 10:30 in the morning to 8:30 in the evening, and Sunday is closed.",
           "Our usual hours are Monday to Saturday, from 9 in the morning to 8:30 in the evening, and Sunday is closed."),
}


@pytest.mark.parametrize("first", [False, True])
@pytest.mark.parametrize("now", [DAY, NIGHT])
@pytest.mark.parametrize("language", list(FESTIVAL))
def test_a_festival_and_the_usual_week(language: str, now: datetime, first: bool) -> None:
    caller, unknown, right, wrong = FESTIVAL[language]
    out = said(caller, unknown + right, language, now, first=first)
    assert out.endswith(nfc(right)), out          # right times stay, with their days and their verb
    out = said(caller, unknown + wrong, language, now, first=first)
    assert nfc(wrong[:12]) not in out, out        # wrong ones take the whole sentence with them


TORSO = [
    ("hi", "त्योहार के दिन दुकान खुली रहती है?", "जी, त्योहार के दिन की खास जानकारी मेरे पास नहीं है। Owner से पूछकर आपको बता दिया जाएगा, वो आपको call करेंगे।", "खास जानकारी"),
    ("te", "నమస్తే, శాం 6 బజే దుకాన్ ఖులీ రహతీ హే క్యా?", "నమస్కారం అండీ, రేపటి కాలం ఇది ఉదయం పది ముప్పై నుంచి రాత్రి ఎనిమిది ముప్పై వరకు తెరిచి ఉంటుంది. ఈ రోజు మీరు అడిగిన సమయానికి దుకాణం మూసి ఉంటుంది అండీ.", "కాలం ఇది"),
    ("te", "ఇప్పుడు షాప్ తెరిచి ఉందా?", "ఇప్పుడు అండీ, షాప్ మూసి ఉంది. ఈ రోజు ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటాం అండీ.", "ఇప్పుడు అండీ"),
]


@pytest.mark.parametrize(("language", "caller", "reply", "torso"), TORSO)
def test_no_torso_is_left(language: str, caller: str, reply: str, torso: str) -> None:
    for now in (DAY, NIGHT):
        for first in (False, True):
            assert nfc(torso) not in said(caller, reply, language, now, first=first)


@pytest.mark.parametrize("text", ["దుకాణం సమయం", "రేపటి కాలం ఇది", "दुकान का आम समय सोमवार से शनिवार,", "ಅಂಗಡಿಯ ಸಮಯ ಸೋಮವಾರದಿಂದ ಶನಿವಾರ,", "Our usual hours Monday to Saturday,", "ఈరోజు కాదండీ,", "for weddings,"])
def test_what_is_a_torso(text: str) -> None:
    assert not _says_something(text)


@pytest.mark.parametrize("text", ["We have silk sarees,", "ఆ విషయం నాకు తెలియదండీ,", "పట్టు చీరలు ఉన్నాయి అండీ,", "రేపు సాయంత్రం రావచ్చండీ,", "जी हाँ, कल शाम आइए,", "हमारे पास साड़ियाँ हैं,", "ನಾಳೆ ಸಂಜೆ ಬರಬಹುದು ರೀ,", "ಸೀರೆ ಇದೆ ರೀ,", "Yes,", "నమస్కారం అండీ,"])
def test_what_is_none(text: str) -> None:
    assert _says_something(text)


def test_the_other_half_of_a_sentence_stays_when_it_can_stand() -> None:
    assert said("Do you have silk sarees?", "Yes, we have silk sarees, and we are open till 10 PM.", "en").startswith("Yes, we have silk sarees")


HARD = [("en", "Can I come after 7 pm tomorrow?", "After 7 pm it may be difficult."), ("te", "రేపు ఏడు గంటల తర్వాత రావచ్చా?", "ఏడు గంటల తర్వాత కష్టం అండీ."), ("hi", "क्या मैं कल सात बजे के बाद आ सकता हूँ?", "जी, सात बजे के बाद मुश्किल है जी।"), ("kn", "ನಾಳೆ ಏಳು ಗಂಟೆ ನಂತರ ಬರಬಹುದಾ?", "ಏಳು ಗಂಟೆ ನಂತರ ಕಷ್ಟ ರೀ.")]


@pytest.mark.parametrize(("language", "caller", "reply"), HARD)
def test_difficult_after_seven_was_the_whole_reply(language: str, caller: str, reply: str) -> None:
    out = said(caller, reply, language, TUESDAY)
    assert out and nfc(reply) not in out
    assert any(w in out for w in ("8:30", "ఎనిమిదిన్నర", nfc("साढ़े आठ"), "ಎಂಟೂವರೆ")), out
    assert nfc(g(caller, now=TUESDAY).hours_line(language)) == out
    assert "8:30" not in said(HARD[0][1], HARD[0][2], "en") and "closed" in said(HARD[0][1], HARD[0][2], "en")   # the 25th is a closed day


def test_a_real_reason_stays_whole() -> None:
    for reply in ("Not at 6 pm, our tailor leaves at five.", "Sorry, not at 6 pm because we have a function."):
        assert said("Can I come at 6 pm tomorrow?", reply, "en", TUESDAY) == reply
    for reply in ("Sorry, after 7 pm it is not possible, our tailor leaves at six.", "Sorry, after 7 pm it is not possible because we have a function."):
        assert said("Can I come after 7 pm tomorrow?", reply, "en") == reply


def test_the_hours_line() -> None:
    assert "tomorrow" in g("Can I come after 7 pm tomorrow?", now=TUESDAY).hours_line("en")
    assert g("How much is a silk saree?", now=DAY).hours_line("en") == ""
    assert g("When will my parcel come?", now=DAY).hours_line("en") == ""
    assert g("Can I come after 7 pm tomorrow?", now=DAY, notes="Closed for renovation this week.").hours_line("en") == ""
    x = g("Are you open on festival days?", now=DAY)
    x.owner_line = lambda _: "The owner will tell you."
    assert x.hours_line("en") == "The owner will tell you."
    assert (x.wrong_times, x.dodges, x.answers) == (0, 0, 0)


NOT_AT = {   # the caller; "not at six" as the model may say it; "not at nine at night", which is true
    "en": ("Can I come at 6 pm tomorrow?", ["Not at 6 pm, we are open from 10:30 in the morning to 8:30 in the evening.", "Sorry, not at six.", "Not at 6 pm but from 10:30 in the morning."], "Can I come at 9 pm tomorrow?", "Not at 9 pm, we are open till 8:30 in the evening."),
    "te": ("రేపు సాయంత్రం ఆరు గంటలకి రావచ్చా?", ["సాయంత్రం ఆరు గంటలకి కాదు, ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటాం అండీ.", "ఆరు గంటలకి కాదండీ.", "సాయంత్రం ఆరు గంటలకి లేదండీ.", "ఆరు గంటలకి కుదరదు అండీ."],
           "రేపు రాత్రి తొమ్మిది గంటలకి రావచ్చా?", "రాత్రి తొమ్మిది గంటలకి కాదు, రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటాం అండీ."),
    "hi": ("क्या मैं कल शाम छह बजे आ सकता हूँ?", ["शाम छह बजे नहीं, सुबह साढ़े दस बजे से रात साढ़े आठ बजे तक खुला है जी।", "छह बजे नहीं जी।", "माफ़ कीजिए, शाम छह बजे नहीं।"], "क्या मैं कल रात नौ बजे आ सकता हूँ?", "रात नौ बजे नहीं, रात साढ़े आठ बजे तक खुला है जी।"),
    "kn": ("ನಾಳೆ ಸಂಜೆ ಆರು ಗಂಟೆಗೆ ಬರಬಹುದಾ?", ["ಸಂಜೆ ಆರು ಗಂಟೆಗೆ ಇಲ್ಲ, ಬೆಳಿಗ್ಗೆ ಹತ್ತೂವರೆ ಗಂಟೆಯಿಂದ ರಾತ್ರಿ ಎಂಟೂವರೆ ಗಂಟೆವರೆಗೆ ತೆರೆದಿರುತ್ತೆ ರೀ.", "ಆರು ಗಂಟೆಗೆ ಇಲ್ಲ ರೀ.", "ಆರು ಗಂಟೆಗೆ ಆಗಲ್ಲ ರೀ."], "ನಾಳೆ ರಾತ್ರಿ ಒಂಬತ್ತು ಗಂಟೆಗೆ ಬರಬಹುದಾ?", "ರಾತ್ರಿ ಒಂಬತ್ತು ಗಂಟೆಗೆ ಇಲ್ಲ, ರಾತ್ರಿ ಎಂಟೂವರೆ ಗಂಟೆವರೆಗೆ ತೆರೆದಿರುತ್ತೆ ರೀ."),
}
CLOSES = {"en": "8:30", "te": "ఎనిమిదిన్నర", "hi": nfc("साढ़े आठ"), "kn": "ಎಂಟೂವರೆ"}


@pytest.mark.parametrize("now", [TUESDAY, TUESDAY.replace(hour=22, minute=49)])
@pytest.mark.parametrize("language", list(NOT_AT))
def test_not_at_the_hour_they_asked_about_when_the_shop_is_open_then(language: str, now: datetime) -> None:
    caller, wrong, late, true = NOT_AT[language]
    for reply in wrong:
        out = said(caller, reply, language, now)
        assert nfc(reply.split(",")[0]) not in out and nfc(reply) not in out and CLOSES[language] in out, out
        assert said(caller, reply, language, now, notes="Closed tomorrow for a function.") == nfc(reply)   # the owner wrote it
    assert said(late, true, language, now) == nfc(true)


def test_not_at_six_after_a_question_the_code_could_not_read() -> None:
    out = said("హాయ్ ఆర్ యు ఓపెన్ ఎట్ సిక్స్ ఇన్ ది ఈవెనింగ్?", "ఈరోజు కాదండీ, ఇప్పుడు shop మూసేసి ఉంది. సాయంత్రం ఆరు గంటలకి కాదు, ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటాం అండీ.", "te")
    assert "కాదు" not in out and "ఎనిమిదిన్నర" in out


@pytest.mark.parametrize(("caller", "reply", "notes"), [
    ("I want to come tomorrow, somebody said you close at 6 pm.", "Not at 6 pm, at 8:30 in the evening.", ""), ("What time shall I call the tailor?", "Not at 6 pm.", ""), ("Can the parcel come at 6 pm?", "Not at 6 pm.", ""),
    ("Can I come at 2 pm tomorrow?", "Not at 2 pm, we have a lunch break then.", "Lunch 1:30 to 2:30"), ("Can I come on Sunday at 6 pm?", "Not at 6 pm.", ""), ("Can I come at 6 pm tomorrow?", "It is not six thousand rupees.", ""),
])
def test_a_true_not_at_that_hour_stays(caller: str, reply: str, notes: str) -> None:
    assert said(caller, reply, "en", TUESDAY, notes=notes) == reply


SLOTS = ("Wed 23 Dec 10:30", "Wed 23 Dec 11:30")
NOT_FREE = {
    "en": ["Not at 6 pm, but 10:30 is free.", "Not at 6 pm, that time is already taken.", "Sorry, not at six.", "Not at 6 pm, but you can come at 11:30."],
    "te": ["ఆరు గంటలకి కుదరదు అండీ, ఉదయం పదిన్నరకి ఖాళీ ఉంది.", "ఆరు గంటలకి కాదండీ."],
    "hi": ["शाम छह बजे नहीं, सुबह साढ़े दस बजे खाली है जी।", "छह बजे नहीं जी।"],
    "kn": ["ಸಂಜೆ ಆರು ಗಂಟೆಗೆ ಆಗಲ್ಲ, ಬೆಳಿಗ್ಗೆ ಹತ್ತೂವರೆಗೆ ಖಾಲಿ ಇದೆ ರೀ.", "ಆರು ಗಂಟೆಗೆ ಇಲ್ಲ ರೀ."],
}


@pytest.mark.parametrize("language", list(NOT_FREE))
def test_not_at_an_hour_that_is_not_free_in_the_calendar_stays(language: str) -> None:
    """(review, 24 Dec 2026) "Not at 6 pm, but 10:30 is free." had become the opening hours."""
    caller = NOT_AT[language][0]
    for reply in NOT_FREE[language]:
        assert said(caller, reply, language, TUESDAY, slots=SLOTS) == nfc(reply)
    wrong = NOT_AT[language][1][1]
    assert nfc(wrong) not in said(caller, wrong, language, TUESDAY, slots=(*SLOTS, "Wed 23 Dec 18:00")), "that hour is free"


def test_the_calendar_says_nothing_about_when_the_shop_is_open() -> None:
    assert "8:30" in said("Are you open at 6 pm tomorrow?", "Not at 6 pm.", "en", TUESDAY, slots=SLOTS)


OVER = {
    "en": ("Can I come at 11 am today?", ["Not at 11 am, it is already 3 pm.", "Not at 11 am."]), "te": ("ఈరోజు ఉదయం పదకొండు గంటలకి రావచ్చా?", ["పదకొండు గంటలకి కాదండీ."]),
    "hi": ("क्या मैं आज सुबह ग्यारह बजे आ सकता हूँ?", ["ग्यारह बजे नहीं जी।"]), "kn": ("ಇವತ್ತು ಬೆಳಿಗ್ಗೆ ಹನ್ನೊಂದು ಗಂಟೆಗೆ ಬರಬಹುದಾ?", ["ಹನ್ನೊಂದು ಗಂಟೆಗೆ ಇಲ್ಲ ರೀ."]),
}


@pytest.mark.parametrize("language", list(OVER))
def test_not_at_an_hour_that_is_over_stays(language: str) -> None:
    caller, replies = OVER[language]
    for reply in replies:
        assert said(caller, reply, language, TUESDAY.replace(hour=15)) == nfc(reply)


@pytest.mark.parametrize(("language", "caller", "reply"), [
    ("en", "Can I come at 6 pm tomorrow?", "Not at 6 pm, she leaves at five."), ("en", "Can somebody come to my house at 6 pm?", "Not at 6 pm."), ("en", "Can you come at 6 pm to measure?", "Not at 6 pm."),
    ("te", "ప్రియ గారు సాయంత్రం ఆరు గంటలకి ఉంటారా?", "ఆరు గంటలకి లేదండీ."), ("te", "సాయంత్రం ఆరు గంటలకి మా ఇంటికి వస్తారా?", "ఆరు గంటలకి కుదరదు అండీ."), ("te", "రేపు సాయంత్రం ఆరు గంటలకి రావచ్చా?", "ఆరు గంటలకి కుదరదు అండీ, ఆమె ఐదు గంటలకి వెళ్ళిపోతారు."),
    ("hi", "क्या कोई शाम छह बजे मेरे घर आ सकता है?", "छह बजे नहीं जी।"), ("hi", "प्रिया जी शाम छह बजे रहेंगी क्या?", "छह बजे नहीं जी।"),
    ("kn", "ಸಂಜೆ ಆರು ಗಂಟೆಗೆ ನಮ್ಮ ಮನೆಗೆ ಬರ್ತೀರಾ?", "ಆರು ಗಂಟೆಗೆ ಆಗಲ್ಲ ರೀ."), ("kn", "ಪ್ರಿಯಾ ಅವರು ಸಂಜೆ ಆರು ಗಂಟೆಗೆ ಇರ್ತಾರಾ?", "ಆರು ಗಂಟೆಗೆ ಇಲ್ಲ ರೀ."),
])
def test_not_at_six_about_somebody_is_not_about_the_shop(language: str, caller: str, reply: str) -> None:
    assert said(caller, reply, language, TUESDAY) == nfc(reply)


def test_the_right_half_of_a_sentence_stays_when_the_other_half_was_wrong() -> None:
    assert "We stitch blouses in a week" in said("Until when are you open?", "We stitch blouses in a week, and we are open till 10 PM.", "en")
