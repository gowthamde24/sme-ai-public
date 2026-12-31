# ruff: noqa: E501
"""The API's stop words (whatsapp/optout.py) and the database's (app.text_is_only_a_stop, in
the newest migration that defines it) are the same list (package 2, 31 Dec 2026): a person who
writes only a stop is stopped by the API AND never made a lead by the database."""

from __future__ import annotations

import re
from pathlib import Path

from app.whatsapp.optout import PHRASES, POLITE, clean, is_optout, mentions_opt_out

MIGRATIONS = Path(__file__).resolve().parents[3] / "supabase" / "migrations"
# the database also leaves replies to a visit message out; the API handles them elsewhere
VISIT_REPLIES = {"reschedule", "cancel"}


def _database_words() -> set[str]:
    mark = "function app.text_is_only_a_stop("
    files = sorted(MIGRATIONS.glob("*.sql"))
    newest = [p for p in files if mark in p.read_text(encoding="utf-8")][-1]
    body = newest.read_text(encoding="utf-8").split(mark, 1)[1].split("$f$;", 1)[0]
    array = body.rsplit("any (array[", 1)[1].split("])", 1)[0]   # the LAST list: the phrases (the first one is the politeness words)
    return {w.replace("''", "'") for w in re.findall(r"'((?:[^']|'')*)'", array)}


def test_the_database_has_exactly_the_api_list() -> None:
    assert _database_words() == set(PHRASES) | VISIT_REPLIES


def test_the_database_list_is_already_normalised() -> None:
    # the database compares a cleaned text with these words as they stand
    assert all(clean(w) == w for w in _database_words())


def _database_polite() -> set[str]:
    mark = "function app.text_is_only_a_stop("
    files = sorted(MIGRATIONS.glob("*.sql"))
    newest = [p for p in files if mark in p.read_text(encoding="utf-8")][-1]
    body = newest.read_text(encoding="utf-8").split(mark, 1)[1].split("$f$;", 1)[0]
    return set(re.findall(r"'((?:[^']|'')*)'", body.split("any (array[", 1)[1].split("])", 1)[0]))


def test_the_database_drops_the_same_politeness_words() -> None:
    assert _database_polite() == set(POLITE)


# the SAME texts are in pgTAP 529 (P10-P13) with the same answers: the API and the database agree on texts, not only on lists
STOPS = ["STOP STOP", "STOP\nstop", "Stop it", "pls stop", "stop pls", "Please stop messaging me", "please stop sending messages", "don't send messages",
         "Don't message me", "unsubscribe me", "S T O P", "STOPP", "దయచేసి ఆపండి", "మెసేజ్ చేయకండి", "మెసేజ్ పంపకండి", "message cheyakandi", "apandi",
         "aapandi please", "बंद कर दो", "band kar do", "कृपया बंद करें", "मैसेज मत करो", "ದಯವಿಟ್ಟು ನಿಲ್ಲಿಸಿ", "ಮೆಸೇಜ್ ಕಳಿಸಬೇಡಿ", "STOP $$$", "₹ stop ₹"]
BARE = ["don't send", "do not send", "mat bhejo", "मत भेजो"]
FALSE_ALARMS = ["bus stop daggara", "non-stop", "stop by tomorrow", "don't send blue, send red", "don't stop", "one stop shop", "బస్ స్టాప్", "दुकान बंद है?",
                "nilabettukondi"]


def test_every_listed_stop_is_a_stop() -> None:
    assert [t for t in STOPS if not is_optout(t)] == []


def test_a_bare_dont_send_is_not_a_stop_but_a_person_looks() -> None:
    assert [t for t in BARE if is_optout(t)] == [] and [t for t in BARE if not mentions_opt_out(t)] == []


def test_a_longer_message_that_asks_to_stop_is_held_not_stopped() -> None:
    text = "Please stop sending me these offers every day, thanks"
    assert not is_optout(text) and mentions_opt_out(text)


def test_the_false_alarms_stay_quiet() -> None:
    assert [t for t in FALSE_ALARMS if is_optout(t) or mentions_opt_out(t)] == []


def test_sixty_characters_after_cleaning() -> None:
    assert is_optout("STOP" + " !" * 200), "punctuation is cleaned away before the limit"
    assert not is_optout("stop " + "x" * 70)


def test_stops_in_every_form() -> None:
    for text in ["నిలిపివేయండి", "STOP 🙏", "don\u2019t send messages", "don't send messages", "बंद करो।",
                 "  Stop!!! ❤️ ", "అన్‌సబ్‌స్క్రైబ్", "అన్సబ్స్క్రైబ్", "ನಿಲ್ಲಿಸಿ.", "STOP\ufe0f"]:
        assert is_optout(text), text


def test_the_whole_text_only() -> None:
    for text in ["please stop by tomorrow", "stop 2", "Stop promotions", "dont stop",
                 "బస్సు ఆపండి ఎక్కడ"]:
        assert not is_optout(text), text


def test_no_stop_is_held_and_a_place_is_not() -> None:
    """Recheck of 31 Dec 2026: "No, stop!" asks to stop (a person looks); a metro stop or a stop nearby is a place."""
    for text in ("No, stop!", "no stop", "I said no. Stop.", "stop my appointment", "Please stop sending me these offers every day"):
        assert mentions_opt_out(text) and not is_optout(text), text
    for text in ("non-stop", "bus stop daggara", "is the metro stop near you?", "స్టాప్ దగ్గర ఉన్నా", "stop by tomorrow", "don't send blue, send red"):
        assert not mentions_opt_out(text) and not is_optout(text), text
