"""Second review (2 Dec 2026), finding 10: the speak guard (app/speakable.py) missed labels the model wrote in other shapes. The reviewer's exact strings, plus our own attacks and false-positive guards
(en / te / hi / kn). Spoken text is `clean`; written text (chat answer, WhatsApp draft) is `without_labels(..., curly_only=True)`. Fakes only."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator

import pytest

from app import speakable

ZW = "​"

# the reviewer's strings, with what a caller must hear
REVIEWER: list[tuple[str, str]] = [
    ("[ask] hello", "hello"),
    ("[ask visit] hello", "hello"),
    ("[ask-visit] hello", "hello"),
    ("[askVisit] hello", "hello"),
    ("[q1] hello", "hello"),
    ("[end] bye", "bye"),
    ("<ASK_VISIT> hello", "hello"),
    ("<Ask> hello", "hello"),
    ("<ask visit> hello", "hello"),
    ("(ask_visit) hello", "hello"),
    ("ask_visit: hello", "hello"),
    ("ask_more hello", "hello"),
    ("q_parent hello", "hello"),
    ("**ask_visit** hello", "hello"),
    ("#ask_visit hello", "hello"),
    ("｛ask_visit｝ hello", "hello"),
    ("【ask_visit】 hello", "hello"),
    ("〔ask_visit〕 hello", "hello"),
    ("«ask_visit» hello", "hello"),
    (f"[ask{ZW}_visit] hello", "hello"),
    ("{ask{x}} hello", "hello"),
    ("{a{b}c}", ""),
    ("x {a{b}} y", "x y"),
    ("[[ask_visit]] hello", "hello"),
    ("{ask\nvisit} hello", "hello"),
]

# our own attacks (the same idea in other shapes and other languages)
OWN: list[tuple[str, str]] = [
    ("[Ask_More] హలో అండీ", "హలో అండీ"),
    ("[ASK] Hi there", "Hi there"),
    ("[Ask visit] नमस्कार", "नमस्कार"),
    ("<q_parent> ನಮಸ್ಕಾರ", "ನಮಸ್ಕಾರ"),
    ("(q_parent) नमस्ते", "नमस्ते"),
    ("{ask_visit}{ask_more} ನಮಸ್ಕಾರ", "ನಮಸ್ಕಾರ"),
    ("[q2] ok then", "ok then"),
    ("[q12] ok then", "ok then"),
    ("[ask a b] x", "x"),
    ("[ask visit when] x", "x"),
    ("**q_parent** మీరు ఎప్పుడు రాగలరు?", "మీరు ఎప్పుడు రాగలరు?"),
    ("end_call bye", "bye"),
    ("Hi askVisit now", "Hi now"),
    ("［ask_visit］ hello", "hello"),
    ("｛｛ask_visit｝｝ hello", "hello"),
    ("「ask_visit」 hello", "hello"),
    ("『q1』 hello", "hello"),
    ("𝐚𝐬𝐤_visit hello", "hello"),
    (f"<ask{ZW}_visit> hello", "hello"),
    (f"(ask{ZW}_visit) hello", "hello"),
    ("{ { ask_visit } } hello", "hello"),
    ("a {b {c {d}}} e", "a e"),
    ("{x{y}z", "xz"),
    ("[ ask_visit ] hello", "hello"),
    ("hello [q_parent] world {ask_x} more", "hello world more"),
    ("సరే అండీ. #ask_more ఇంకేమైనా?", "సరే అండీ. ఇంకేమైనా?"),
    ("[[ ask visit ]] hello", "hello"),
    ("ask_visit:hello", "hello"),
    ("{ask\nvisit}", ""),
]

# real text that must never be touched
KEEP = [
    "price < 5000 and more",
    "Price 5 < 7 and 9 > 3",
    "I <3 it",
    "మార్చి 3 [ok]",
    "see this [ok] one",
    "ఏ టైంలో ఓపెనింగ్ ఉంటుంది? [END]",
    "(see below) for the price",
    "(ask the shop) about it",
    "(వివరాలు కింద ఉన్నాయి) అండీ",
    "ask the shop owner about it",
    "Please ask me anything",
    "I asked [him] to come",
    "[asked] is not a label",
    "[ask a b c d] is a sentence of five words",
    "mail ask_us@shop.test for it",
    "see shop.test/ask_visit for it",
    "the end of the day",
    "a<b and c>d",
    "x > y and y < z",
    "#1 pick and #2 pick",
    "**bold** and *plain* words",
    "[END]",
    "नमस्ते (जी) कैसे हैं",
    "ನಮಸ್ಕಾರ [ok] ಹೇಳಿ",
    "Queue q to the line, Q&A at 5",
    "(3) items [5] left",
]


@pytest.mark.parametrize(("raw", "spoken"), REVIEWER + OWN)
def test_a_label_in_any_shape_is_not_spoken_and_every_real_word_stays(raw: str, spoken: str) -> None:
    assert speakable.clean(raw) == spoken


@pytest.mark.parametrize("text", KEEP)
def test_real_text_is_untouched_by_the_speak_guard(text: str) -> None:
    assert speakable.clean(text) == " ".join(text.split())
    assert speakable.without_labels(text, curly_only=True) == text


def test_the_calls_own_end_mark_survives_only_in_upper_case() -> None:
    assert speakable.clean("సరే అండీ, thanks. [END]") == "సరే అండీ, thanks. [END]"
    assert speakable.clean("[END] bye") == "[END] bye" and speakable.clean("[end] bye") == "bye" and speakable.clean("[End] bye") == "bye"
    assert speakable.clean("[END_CALL] bye") == "bye"


def test_no_empty_bracket_pair_is_left_behind() -> None:
    for raw in ("[[ask_visit]] hello", "[ {ask_x} ] hello", "( {ask_x} ) hello", "[[[q_parent]]] hello"):
        got = speakable.clean(raw)
        assert got == "hello" and "[" not in got and "(" not in got, raw


def test_a_zero_width_character_does_not_hide_a_label_but_real_telugu_joiners_stay() -> None:
    for tag in (f"[a{ZW}sk_visit]", "[ask‌_visit]", "[ask⁠_visit]", "[ask﻿_visit]", "<ask‍_visit>"):
        assert speakable.clean(f"{tag} hello") == "hello", repr(tag)
    real = "టీమ్‌తో మాట్లాడి చెప్తానండీ."   # a ZWNJ in a real word is not a label
    assert speakable.clean(real) == real


def test_the_count_and_the_log_never_hold_a_word_for_the_new_shapes(caplog: pytest.LogCaptureFixture) -> None:
    before = speakable.removed_so_far()
    with caplog.at_level(logging.INFO, logger="app.speakable"):
        speakable.clean("[ask visit] ఎప్పుడు shop కి రావాలనుకుంటున్నారు?", channel="voice")
    assert speakable.removed_so_far() == before + 1
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "channel=voice" in text and "ask visit" not in text and "shop" not in text


def test_has_label_agrees_with_the_cleaner_and_still_lets_the_end_mark_pass() -> None:
    for raw, _ in REVIEWER + OWN:
        assert speakable.has_label(raw), raw
    for text in KEEP:
        assert not speakable.has_label(text), text


# ------------------------------------------------------------------------------------------------------------------ written text (WhatsApp draft, chat answer)
@pytest.mark.parametrize(
    ("raw", "written"),
    [
        ("[ask_visit] hello", "hello"),
        ("<ask_visit> hello", "hello"),
        ("<ASK_VISIT> hello", "hello"),
        ("<ask visit> hello", "hello"),
        ("<Ask> hello", "hello"),
        ("[Q_PARENT] hello", "hello"),
        ("Yes, we have it. [ask_more]", "Yes, we have it."),
        ("{ask{x}} hello", "hello"),
        ("{a{b}c}", ""),
        ("x {a{b}} y", "x y"),
        ("[[ask_visit]] hello", "hello"),
        ("｛ask_visit｝ hello", "hello"),
        (f"[ask{ZW}_visit] hello", "hello"),
        ("అవును అండీ, ఉంది. [ask_visit] ఎప్పుడు వస్తారు?", "అవును అండీ, ఉంది. ఎప్పుడు వస్తారు?"),
        ("[ask_visit] [q_parent] hello", "hello"),
    ],
)
def test_written_text_never_carries_a_bracketed_label(raw: str, written: str) -> None:
    assert speakable.without_labels(raw, channel="draft", curly_only=True).strip() == written


@pytest.mark.parametrize(
    "text",
    [
        "See [price_list](https://x.test) and <b>this</b>",
        "[my_price_list](x)",
        "Read the [return_policy](https://shop.test/returns) first",
        "a <b>bold</b> and <i>italic</i> and <br/> word",
        "price < 5000 and 5 < 7",
        "[ok] [ask] [q1] [end] stay in written text (a footnote can be real)",
        "(ask_visit) in parentheses is code, not a label, in written text",
        "see shop.test/ask_visit and mail ask_us@shop.test",
        "ask_visit: stays in written text",
    ],
)
def test_written_text_keeps_links_markup_and_real_words(text: str) -> None:
    assert speakable.without_labels(text, curly_only=True) == text


# ------------------------------------------------------------------------------------------------------------------ the stream (finding 10, low: the hold must not delay maths)
def run(coro: object) -> object:
    return asyncio.run(coro)  # type: ignore[arg-type]


async def _feed(*pieces: str) -> list[str]:
    async def source() -> AsyncIterator[str]:
        for p in pieces:
            yield p

    return [x async for x in speakable.filtered(source())]


def _streamed(*pieces: str) -> str:
    out = run(_feed(*pieces))
    assert isinstance(out, list)
    return " ".join("".join(out).split())


STREAM_PHRASES = [raw for raw, _ in REVIEWER + OWN] + [
    "price < 5000 and then more words",
    "x > y and y < z",
    "I <3 it so much",
    "(see below) for the price",
    "(ask the shop) about it",
    "మార్చి 3 [ok] అండీ",
    "ఎప్పుడు రావాలి? [END]",
    "hello [q_parent] world {ask_x} more",
    "x **ask_visit** y #ask_more z",
    "Hi askVisit and end_call and q_parent now",
    "a <b> c and ask the shop",
    "అవునండీ #1 pick ok",
]


@pytest.mark.parametrize("phrase", STREAM_PHRASES)
def test_the_stream_says_what_the_one_shot_says_at_every_split_point(phrase: str) -> None:
    want = speakable.clean(phrase)
    for i in range(len(phrase) + 1):
        assert _streamed(phrase[:i], phrase[i:]) == want, (phrase, i)


@pytest.mark.parametrize("phrase", STREAM_PHRASES)
def test_the_stream_says_the_same_when_it_comes_in_three_pieces_and_one_character_at_a_time(phrase: str) -> None:
    want = speakable.clean(phrase)
    assert _streamed(*phrase) == want, phrase
    for i in range(0, len(phrase) + 1, 2):
        for j in range(i, len(phrase) + 1, 3):
            assert _streamed(phrase[:i], phrase[i:j], phrase[j:]) == want, (phrase, i, j)


def test_maths_in_the_stream_is_not_held_back() -> None:
    async def go() -> list[tuple[str, int]]:
        fed: list[str] = []

        async def source() -> AsyncIterator[str]:
            for p in ("The price < ", "5000 for this saree, ", "and <3 for the rest."):
                fed.append(p)
                yield p

        return [(x, len(fed)) async for x in speakable.filtered(source())]

    got = run(go())
    assert isinstance(got, list)
    assert got[0] == ("The price < ", 1), "text after a < that is plainly maths is spoken at once"
    assert got[1] == ("5000 for this saree, ", 2) and "".join(x for x, _ in got) == "The price < 5000 for this saree, and <3 for the rest."


def test_a_label_held_in_the_stream_is_still_not_spoken_when_it_never_closes() -> None:
    assert "".join(run(_feed("సరే అండీ. [ask_mo")) or []) == "సరే అండీ. "  # type: ignore[arg-type]
    assert "".join(run(_feed("సరే అండీ. <ask_vis")) or []) == "సరే అండీ. "  # type: ignore[arg-type]
    assert "".join(run(_feed("సరే అండీ. (see")) or []) == "సరే అండీ. (see"  # type: ignore[arg-type]
