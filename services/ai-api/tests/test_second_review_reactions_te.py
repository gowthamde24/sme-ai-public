"""Second review (2 Dec 2026), finding 9: bare interjections still reached the voice (a bare ఆ with no comma, other marks, other forms, a lone ఆ, later in the sentence), and the OTT service "ఆహా" was damaged.
The reviewer's exact strings, plus our own attacks and false-positive guards (Telugu is the only language the filter touches; en / hi / kn lines stay). Fakes only."""

# ruff: noqa: E501

from __future__ import annotations

import pytest

from app.talk_training.guard import GuardedTts
from app.telephony.reactions import Reactions
from tests.test_outbound_frame import Spy, speak


def f(text: str, language: str = "te", r: Reactions | None = None) -> str:
    return (r or Reactions()).filter(text, language)


# the reviewer's strings
NO_MARK = [
    ("ఆ చెప్పండి", "చెప్పండి"),
    ("ఆ సరే అండీ", "సరే అండీ"),
    ("ఆ అవును", "అవును"),
    ("ఆ okay", "okay"),
    ("హా సరే", "సరే"),
    ("హ్మ్ చెప్పండి", "చెప్పండి"),
]
LONE = ["ఆ", "హా", "ఓహో"]
OTHER_FORMS = ["ఆఆ", "ఆ ఆ", "ఊఊ", "ఊహూ", "ఓ", "హా హా", "హాఁ", "హ్మ్మ్", "మ్మ్", "ఆహ్", "ఆహాహా", "ఔనా"]
OTHER_MARKS = [
    ("ఆ—చెప్పండి", "చెప్పండి"),
    ("ఆ - చెప్పండి", "చెప్పండి"),
    ("ఆ; చెప్పండి", "చెప్పండి"),
    ("ఆ: చెప్పండి", "చెప్పండి"),
    ("ఆ। చెప్పండి", "చెప్పండి"),
    ("ఆ， చెప్పండి", "చెప్పండి"),
    ("ఆ、చెప్పండి", "చెప్పండి"),
    ("ఆ; ", ""),
    ("ఆ: ", ""),
    ("ఆ।", ""),
]
IN_FRONT = [
    ('"ఆ, చెప్పండి"', "చెప్పండి"),
    ("(ఆ) చెప్పండి", "చెప్పండి"),
    ("*ఆ,* చెప్పండి", "చెప్పండి"),
    ("ఆ‌, చెప్పండి", "చెప్పండి"),
    ("ఆ‍ చెప్పండి", "చెప్పండి"),
]
LATER = [
    ("సరే అండీ, ఆ, చెప్పండి", "సరే అండీ, చెప్పండి"),
    ("అవునండీ. ఆ, రండి", "అవునండీ. రండి"),
]


@pytest.mark.parametrize(("raw", "spoken"), NO_MARK + OTHER_MARKS + IN_FRONT + LATER)
def test_the_reviewers_forms_are_taken_out_and_the_sentence_is_kept(raw: str, spoken: str) -> None:
    r = Reactions()
    assert r.filter(raw, "te") == spoken and r.stripped == 1


@pytest.mark.parametrize("raw", LONE + OTHER_FORMS)
def test_a_reaction_that_is_the_whole_piece_says_nothing(raw: str) -> None:
    assert f(raw) == "", raw
    assert f(raw + "!") == "" and f(raw + "…") == "" and f(raw + ".") == ""


def test_dots_left_alone_after_an_interjection_do_not_stay() -> None:
    assert f("ఆ . . .") == "" and f("ఆ ...") == "" and f("ఆ… ?") == ""


# our own attacks
OWN: list[tuple[str, str]] = [
    ("ఆ రండి", "రండి"),
    ("ఆ అవునండీ", "అవునండీ"),
    ("ఆ అలాగే", "అలాగే"),
    ("ఆ ఉన్నాయ్ అండీ", "ఉన్నాయ్ అండీ"),
    ("ఆ ok", "ok"),
    ("ఆ OK అండీ", "OK అండీ"),
    ("హ్మ్ okay అండీ", "okay అండీ"),
    ("హా అలాగే అండీ", "అలాగే అండీ"),
    ("ఊ అవును", "అవును"),
    ("ఓ సరే", "సరే"),
    ("ఆఆ సరే అండీ", "సరే అండీ"),
    ("ఆ ఆ చెప్పండి", "చెప్పండి"),
    ("హా హా సరే", "సరే"),
    ("ఆ సరేనండీ", "సరేనండీ"),
    ("ఆ అలాగేనండీ, చూద్దాం.", "అలాగేనండీ, చూద్దాం."),
    ("ఆహా సరే అండీ", "సరే అండీ"),
    ("హ్మ్మ్, చెప్పండి", "చెప్పండి"),
    ("మ్మ్ సరే", "సరే"),
    ("ఊహూ, లేదండీ.", "లేదండీ."),
    ("ఆహ్, అవునండీ.", "అవునండీ."),
    ("ఔనా? చెప్పండి", "చెప్పండి"),
    ("ఆ - ఆ - చెప్పండి", "చెప్పండి"),
    ("ఆ... చెప్పండి", "చెప్పండి"),
    ("«ఆ» చెప్పండి", "చెప్పండి"),
    ("[ఆ] సరే అండీ", "సరే అండీ"),
    ("“ఆ, సరే అండీ”", "సరే అండీ"),
    ("సరే. ఆ చెప్పండి", "సరే. చెప్పండి"),
    ("సరే అండీ. ఆ; రండి", "సరే అండీ. రండి"),
    ("అలాగే. హా, చెప్పండి అండీ.", "అలాగే. చెప్పండి అండీ."),
    ("మీరు రండి. ఆ ఆ ఆ", "మీరు రండి."),
    ("ఆ, ఓహో, సరే అండీ", "సరే అండీ"),
]


@pytest.mark.parametrize(("raw", "spoken"), OWN)
def test_more_forms_are_taken_out_and_the_sentence_is_kept(raw: str, spoken: str) -> None:
    assert f(raw) == spoken


def test_no_stray_quote_or_bracket_is_left_when_an_interjection_inside_it_goes() -> None:
    for raw in ('"ఆ, చెప్పండి"', "“ఆ, చెప్పండి”", "(ఆ, చెప్పండి)", "*ఆ, చెప్పండి*", "«ఆ, చెప్పండి»"):
        got = f(raw)
        assert got == "చెప్పండి", (raw, got)


# the words that only look like one
STAY = [
    "ఆహా app లో చూడండి",
    "ఆహా OTT లో చూడండి అండీ.",
    "ఆహా Sarees షాప్ దగ్గర ఉన్నాం.",
    "ఆహా యాప్ లో చూడండి",
    "ఆ details ఈ call లో ఇవ్వలేనండీ.",
    "ఆ రోజు వస్తాను అండీ",
    "ఆ చీర ఇక్కడ ఉంది",
    "అవును అండీ, ఆ రోజు వస్తాను",
    "హాయ్ అండీ, చెప్పండి",
    "హాయ్",
    "హాల్ లో ఉన్నాం అండీ",
    "ఆమె వచ్చారు అండీ",
    "ఊరు దూరం అండీ",
    "అవునండీ",
    "అవునండీ, ఉన్నాయి.",
    "ఆహారం ఉంటుంది అండీ",
    "ఆహ్లాదంగా ఉంటుంది అండీ",
    "ఆ. రాము గారు వచ్చారు",
    "ఓహ్ మై గాడ్",
    "ఓహో మై గాడ్ అండీ",
    "ఓ చీర కావాలా అండీ?",
    "సరే అండీ, ఓ చీర కావాలా?",
    "ఊహించలేదు అండీ",
    "మ్మ్మ్మ్ కాదు",  # (not an interjection by itself: no mark, no acknowledgement)
    "ఆ okayness గురించి చెప్పండి",
    "Hmm, okay.",
    "హమ్మయ్య, అయిపోయింది అండీ",
]


@pytest.mark.parametrize("text", STAY)
def test_a_word_that_only_looks_like_an_interjection_stays(text: str) -> None:
    r = Reactions()
    assert r.filter(text, "te") == text and r.stripped == 0


def test_the_ott_service_is_only_kept_in_front_of_a_latin_word_or_its_own_words() -> None:
    assert f("ఆహా app లో చూడండి") == "ఆహా app లో చూడండి"
    assert f("ఆహా! app లో చూడండి") == "app లో చూడండి", "with a mark it is an exclamation again"
    assert f("ఓహో bank లో") == "bank లో", "ఓహో has no such use: the old rule holds"
    assert f("ఆహా చాలా బాగుంది అండీ") == "చాలా బాగుంది అండీ"


def test_a_second_ooho_andi_is_still_removed_and_the_rest_of_the_piece_is_still_cleaned() -> None:
    r = Reactions()
    assert f("ఓహో అండీ, రావచ్చు.", r=r) == "ఓహో అండీ, రావచ్చు."
    assert f("ఓహో అండీ, ఆ చెప్పండి.", r=r) == "చెప్పండి."
    r2 = Reactions()
    assert f("ఓహో అండీ, సరే. ఆ, చెప్పండి.", r=r2) == "ఓహో అండీ, సరే. చెప్పండి.", "the one allowed ఓహో అండీ stays, the bare one after it goes"


def test_other_languages_and_the_casual_tone_are_left_alone() -> None:
    for text, lang in (("ఆ చెప్పండి", "en"), ("आ बताइए", "hi"), ("ಹಾ ಹೇಳಿ", "kn"), ("Oh okay, tell me", "en"), ("हा, बोलिए", "hi"), ("ಆ, ಹೇಳಿ", "kn")):
        assert f(text, lang) == text
    assert Reactions(enabled=False).filter("ఆ చెప్పండి", "te") == "ఆ చెప్పండి"
    assert f("") == "" and f("   ") == ""


def test_the_counter_counts_events_and_holds_no_words() -> None:
    r = Reactions()
    r.filter("ఆ, ఆ చెప్పండి. సరే అండీ, ఆ, రండి", "te")
    assert r.stripped == 3 and r._log == []


def test_the_stripped_text_is_trimmed_and_never_starts_with_a_mark_or_space() -> None:
    for raw in ("  ఆ,   చెప్పండి  ", "\tఆ చెప్పండి\n", "ఆ ,చెప్పండి"):
        got = f(raw)
        assert got == "చెప్పండి", (raw, got)


@pytest.mark.parametrize(("raw", "spoken"), [("ఆ చెప్పండి", "చెప్పండి"), ("హా సరే", "సరే"), ("ఆ—చెప్పండి", "చెప్పండి"), ("సరే అండీ, ఆ, చెప్పండి", "సరే అండీ, చెప్పండి")])
def test_the_goal_call_voice_gets_the_cleaned_line(raw: str, spoken: str) -> None:
    spy = Spy()
    guard = GuardedTts(spy, [], goal_tone="friendly")
    said = speak(guard, spy, raw)
    assert spoken in said and not said.startswith(("ఆ", "హా")), said
    assert guard.reactions.stripped == 1


def test_a_reply_that_is_only_an_interjection_is_not_spoken_at_all() -> None:
    spy = Spy()
    guard = GuardedTts(spy, [], goal_tone="friendly")
    with pytest.raises(IndexError):   # (the spy heard nothing: `speak` has no line to give back)
        speak(guard, spy, "ఆ")
    assert spy.said == [] and guard.reactions.stripped == 1
