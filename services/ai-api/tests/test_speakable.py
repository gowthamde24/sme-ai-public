"""A label is never spoken, shown or sent as the assistant's own words (2 Dec 2026, the first staging call 9f00794e: the voice said "ask variety", "ask visit", "ask more" before its lines).

The goal-call prompt asks for {q_...} tags and promises they are removed; the model wrote {ask_silk}, {ask_type}, {ask_type_again}, {ask_visit}, {ask_variety}, {ask_when}, {ask_more} and every remover
only knew q_ tags. These tests use those exact strings through every path: the stream of the conversation loop (phone and browser voice), the goal-call guard, the transcript, every text-to-speech
adapter, the chat answer and the WhatsApp draft; and an empty remainder says the safe line. Fakes only."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from app import speakable
from app.autoreply.drafter import parse
from app.conversation.fakes import FakeAudioSource, FakeLlm, FakePlayout, FakeStt, FakeTts
from app.conversation.parts import Session
from app.conversation.pipeline import Conversation
from app.conversation.providers import CartesiaStreamTts
from app.talk_training.guard import GuardedTts
from app.telephony import apology
from app.telephony.line import QUESTION_TAG
from app.voice.fake import FakeTts as OneShotFakeTts
from app.voice.interface import VoiceError
from app.voice.sarvam import SarvamTts
from tests.test_outbound_frame import Spy, speak

# the seven lines of call 9f00794e, as they were stored (tag, then the words)
FAILED = [
    ("{ask_silk}", "నమస్కారం అండీ, మేము Stack19 నుంచి call చేశాం. మీరు silk sarees చూస్తున్నారా?"),
    ("{ask_type}", "సరే అండీ."),
    ("{ask_type_again}", "ఆ, విన్నాం అండీ."),
    ("{ask_visit}", "మేము Stack19 నుంచే మాట్లాడుతున్నాం అండీ, ఇక్కడే వస్తే చూడొచ్చు. ఎప్పుడు shop కి రావాలనుకుంటున్నారు?"),
    ("{ask_variety}", "ఉంటాయండి, కానీ ఎన్ని రకాలు అన్నది ఈ call లో చెప్పలేను."),
    ("{ask_when}", "సరే అండీ, ప్యూర్ తెలుపు silk noted వినేశాం."),
    ("{ask_more}", "సరే అండీ, ఇంకేమైనా ఉంటే చెప్పండి."),
]
WORDS = [f"{tag} {text}" for tag, text in FAILED]


def run(coro: Any) -> Any:
    return asyncio.run(coro)


# ------------------------------------------------------------------------------------------------------------------ the rule itself
@pytest.mark.parametrize(("tag", "text"), FAILED)
def test_the_exact_failed_lines_lose_their_tag_and_keep_every_word(tag: str, text: str) -> None:
    got = speakable.clean(f"{tag} {text}")
    assert got == " ".join(text.split()) and "{" not in got and "ask_" not in got


def test_any_label_is_taken_out_whatever_it_is_called() -> None:
    assert speakable.clean("{q_parent} Hello") == "Hello"
    assert speakable.clean("{{name}} Hello {x y z} there") == "Hello there"
    assert speakable.clean("Hello {business} ji") == "Hello ji"
    assert speakable.clean("[q_marks_home] Hello <break> there </tag>") == "Hello there"
    assert speakable.clean("a stray } brace { here") == "a stray brace here"
    assert speakable.clean("{refusal} Sorry.") == "Sorry."


def test_real_text_is_left_alone() -> None:
    for text in ("Price 5 < 7 and 9 > 3", "ఏ టైంలో ఓపెనింగ్ ఉంటుంది? [END]", "మార్చి 3 [ok]", "I <3 it"):
        assert speakable.clean(text) == " ".join(text.split()), text
    assert speakable.without_labels("[my_price_list](x)", curly_only=True) == "[my_price_list](x)"


def test_the_count_and_the_log_never_hold_a_word(caplog: pytest.LogCaptureFixture) -> None:
    before = speakable.removed_so_far()
    with caplog.at_level(logging.INFO, logger="app.speakable"):
        speakable.clean("{ask_visit} ఎప్పుడు shop కి రావాలనుకుంటున్నారు?", channel="voice")
    assert speakable.removed_so_far() == before + 1
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "channel=voice" in text and "ask_visit" not in text and "shop" not in text and "ఎప్పుడు" not in text


def test_a_tag_that_arrives_in_pieces_is_held_until_it_is_whole() -> None:
    async def feed(*pieces: str) -> list[str]:
        async def source() -> AsyncIterator[str]:
            for p in pieces:
                yield p

        return [x async for x in speakable.filtered(source())]

    assert "".join(run(feed("{ask_", "visit} ", "ఎప్పుడు ", "రావాలి?"))) == "ఎప్పుడు రావాలి?"
    assert "".join(run(feed("{", "ask_type_again}", " ఆ, విన్నాం అండీ."))) == " ఆ, విన్నాం అండీ."
    assert run(feed("{ask_visit}")) == []   # nothing real
    assert "".join(run(feed("సరే అండీ. {ask_mo"))) == "సరే అండీ. "   # a tag that never closed at the end is not spoken either
    assert "".join(run(feed("[EN", "D]"))) == "[END]"   # the call's own end mark passes, whole


# ------------------------------------------------------------------------------------------------------------------ the conversation loop (phone and browser voice)
def conv_with(pieces: list[str], language: str = "te") -> tuple[Conversation, FakeTts]:
    tts = FakeTts()
    conv = Conversation(stt=FakeStt(), llm=FakeLlm(pieces=pieces), tts=tts, playout=FakePlayout(), session=Session(system="s", language=language), models={"fast": "f", "strong": "s"})
    return conv, tts


@pytest.mark.parametrize("line", WORDS)
def test_the_voice_never_gets_a_tag_from_the_conversation_loop(line: str) -> None:
    async def go() -> tuple[list[str], str]:
        conv, tts = conv_with([line])
        tm = await conv.run_turn(FakeAudioSource())
        return tts.pieces, tm.reply_text

    spoken, shown = run(go())
    assert spoken and all("{" not in p and "}" not in p and "ask_" not in p for p in spoken), spoken
    assert "{" not in shown and "ask_" not in shown


def test_a_reply_that_is_only_tags_is_replaced_by_the_safe_line_not_by_silence() -> None:
    async def go() -> tuple[list[str], str]:
        conv, tts = conv_with(["{ask_visit}", " {ask_more} "], language="te")
        tm = await conv.run_turn(FakeAudioSource())
        return tts.pieces, tm.reply_text

    spoken, shown = run(go())
    assert spoken == [apology.lines_of("te")[0]] and shown == apology.lines_of("te")[0]


def test_the_turn_logs_the_length_and_a_fingerprint_of_what_the_voice_got(caplog: pytest.LogCaptureFixture) -> None:
    async def go() -> None:
        conv, _ = conv_with(["{ask_visit} ఎప్పుడు రావాలి?"])
        await conv.run_turn(FakeAudioSource())

    with caplog.at_level(logging.INFO):
        run(go())
    line = next(r.getMessage() for r in caplog.records if r.getMessage().startswith("tts_input"))
    assert "chars=" in line and "sha=" in line and "labels_removed=" in line and "ask_visit" not in line and "ఎప్పుడు" not in line


# ------------------------------------------------------------------------------------------------------------------ the goal-call guard and the transcript
@pytest.mark.parametrize("line", WORDS)
def test_the_goal_call_guard_and_the_transcript_take_any_tag_out(line: str) -> None:
    spy = Spy()
    guard = GuardedTts(spy, [], goal_tone="friendly")
    said = speak(guard, spy, line)
    assert "{" not in said and "ask_" not in said, said
    assert "{" not in speakable.clean(QUESTION_TAG.sub("", line))


def test_the_topic_tag_still_stops_a_question_that_was_asked_before_whatever_the_tag_is_called() -> None:
    spy = Spy()
    guard = GuardedTts(spy, [], goal_tone="friendly")
    first = speak(guard, spy, "{ask_visit} ఎప్పుడు shop కి రావాలనుకుంటున్నారు?")
    again = speak(guard, spy, "{ask_visit} మీరు ఎప్పుడు రాగలరు చెప్పండి?")
    assert first and "{" not in first and again == first and guard.repeats_blocked == 1   # (the spy keeps everything spoken: the second question added nothing)


# ------------------------------------------------------------------------------------------------------------------ every text-to-speech adapter
def test_every_voice_adapter_drops_a_tag_before_the_engine_and_says_nothing_for_an_empty_remainder() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"audios": ["UklGRg=="]})

    sarvam = SarvamTts("key", client=httpx.Client(transport=httpx.MockTransport(handler)))
    try:
        sarvam.synthesize("{ask_visit} ఎప్పుడు రావాలి?", "te")
    except VoiceError:
        pass   # (the fake answer is not a real wav; only what was SENT matters)
    assert seen and seen[0]["text"] == "ఎప్పుడు రావాలి?"
    with pytest.raises(VoiceError, match="no_text"):
        sarvam.synthesize("{ask_visit}", "te")

    one_shot = OneShotFakeTts()
    one_shot.synthesize("{ask_when} సరే అండీ", "te")
    assert one_shot.calls[-1][0] == len("సరే అండీ")

    bodies: list[dict[str, Any]] = []

    def cartesia(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, content=b"\x00\x00" * 100)

    tts = CartesiaStreamTts("key", voice_id="voice", client=httpx.AsyncClient(transport=httpx.MockTransport(cartesia)))

    async def go() -> list[bytes]:
        empty = [c async for c in tts.stream("{ask_more}", "te")]
        assert empty == [] and bodies == []   # nothing real left: no request at all
        return [c async for c in tts.stream("{ask_more} సరే అండీ, ఇంకేమైనా ఉంటే చెప్పండి.", "te")]

    run(go())
    assert bodies and bodies[0]["transcript"] == "సరే అండీ, ఇంకేమైనా ఉంటే చెప్పండి."


# ------------------------------------------------------------------------------------------------------------------ chat and WhatsApp drafts
def test_a_whatsapp_draft_never_carries_a_tag() -> None:
    raw = json.dumps({"text": "{ask_visit} Yes, we have it in silk. Would you like to come and see it?", "gloss_en": "{ask_visit} We have it.", "confidence": 0.9})
    draft = parse(raw, "en")
    assert draft is not None and draft.text == "Yes, we have it in silk. Would you like to come and see it?" and "{" not in draft.gloss_en


def test_a_draft_that_is_only_a_tag_is_no_draft() -> None:
    assert parse(json.dumps({"text": "{ask_visit}", "gloss_en": "x y", "confidence": 0.9}), "en") is None


def test_the_assistants_chat_answer_never_shows_a_tag() -> None:
    assert speakable.without_labels("{ask_visit} Your stock is low on silk.", channel="chat", curly_only=True) == "Your stock is low on silk."
    assert speakable.without_labels("See [price_list](https://x.test) and <b>this</b>", curly_only=True) == "See [price_list](https://x.test) and <b>this</b>"
