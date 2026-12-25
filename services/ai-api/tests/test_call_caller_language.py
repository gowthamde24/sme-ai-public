"""The caller's language, repaired after a real call (24 Dec 2026): a Kannada caller on the Telugu line was answered in Kannada by the model, but the call stayed Telugu (its recogniser, its listening sounds
"అవునా", its rules), and the second ear, unsure on half the turns, never switched it. Now the reply's own script moves the call when the caller backed that language; an unsure turn in a running language
carries the run on; one long clear sentence in an Indian language is enough; no listening sound in the call's language while the caller seems to speak another. False switches are worse than late ones:
Telugu callers with Kannada or Hindi words, names and places, a question about Kannada asked in Telugu, and a border caller never move a Telugu call. All words here are invented."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import pytest

from app.conversation.fakes import FakeAudioSource, FakePlayout, FakeStt, FakeTts
from app.conversation.pipeline import Conversation, voice_language
from app.talk_training.guard import PRICE_SAFE, GuardedTts
from app.telephony.language_ear import asked_for, caller_backs, script_of
from tests.test_call_language_ear import KN, KN2, KN_AS_TE, KN_BADLY, TE, TE2, Phone, arun, heard

# the real call's script counts (24 Dec 2026), as invented words: caller turn 1 had Telugu AND Kannada letters, the reply was Kannada
TV_AS_TE = "ఇవత్తిన సుద్దీ బెంగళూరునొలి మళే జాస్తియాగిది"   # a Kannada television as the Telugu-locked recogniser wrote it (gate D)
CALLER_1 = "నామగ హసురు ಸೀರೆ ಬೇಕು ಎಷ್ಟು ಹೇಳಿ"   # what a Telugu-locked recogniser writes for Kannada: mostly Telugu letters, a few Kannada
REPLY_KN = "ಹೌದು ರೀ, ಹಸಿರು ಸೀರೆ ಇದೆ. ಯಾವ ಬಣ್ಣ ಬೇಕು?"
REPLY_HI = "जी, हरी साड़ी है। कौन सा रंग चाहिए?"
REPLY_TE = "అవునండీ, ఆకుపచ్చ చీర ఉంది. ఏ రంగు కావాలి?"
REPLY_TE_EN = "అవునండీ, Gadwal silk saree ఉంది, colour ఏది కావాలి?"


async def reply(phone: Phone, first_piece: str, *, heard: bool = True, interrupted: bool = False) -> str:
    """The call session's own reply path, with the model's reply reduced to its first piece reaching the pipeline's hook: the call's language after the reply. `heard`: some of it was played."""
    s: Any = phone.session

    async def once(text: str, tm: Any) -> None:
        s.conv.on_reply_text(first_piece)

    s._answer_once = once
    await s._answer("", SimpleNamespace(first_audio_at=1.0 if heard else None, interrupted=interrupted, spoken_text="" if interrupted else first_piece))
    return str(s.language)


# ---- the repair ------------------------------------------------------------------------------------------------------------------------------

def test_the_scripts_of_the_real_call_are_read_as_they_were() -> None:
    assert script_of(REPLY_KN) == "kn" and script_of(REPLY_HI) == "hi" and script_of(REPLY_TE) == "te"
    assert script_of(REPLY_TE_EN) == "te", "English words in a Telugu reply: still Telugu"
    assert script_of("Sure, which colour?") is None and script_of("ಹೌದು") is None, "Latin, or too short: no script"
    assert script_of("అవునండీ ಹೌದು ರೀ ಸೀರೆ ಇದೆ ఉంది") is None, "mixed: no script"
    assert caller_backs(CALLER_1, "kn"), "the real turn 1: 14 Kannada of 26 Indian letters (here: enough of both)"


@arun
async def test_a_kannada_reply_backed_by_the_callers_own_letters_moves_the_call_after_that_reply() -> None:
    phone = Phone()
    assert await phone.turn(CALLER_1, heard("kn", KN, 0.5)) == "te", "one unsure turn alone: the ear does not switch"
    assert await reply(phone, REPLY_KN) == "kn", "the reply was Kannada and the caller backed it: Kannada from the caller's next words"
    s: Any = phone.session
    assert s.language_switches[-1]["to"] == "kn" and s.language_switches[-1]["why"] in ("reply_script_ear", "reply_script_letters")
    assert phone.locked[-1] == "kn" and phone.sounds == ["kn"], "the recogniser and the listening sounds follow"


@arun
async def test_the_ears_unsure_kannada_alone_backs_a_kannada_reply() -> None:
    phone = Phone()
    assert await phone.turn(KN_BADLY, heard("kn", KN, 0.45)) == "te"
    assert await reply(phone, REPLY_KN) == "kn"
    assert phone.session.language_switches[-1]["why"] == "reply_script_ear"


@arun
async def test_a_hindi_reply_backed_by_the_ear_moves_the_call_to_hindi() -> None:
    phone = Phone()
    assert await phone.turn("మజ్జే హరీ సాడీ చాయె", heard("hi", "मुझे हरी साड़ी चाहिए", 0.5)) == "te"
    assert await reply(phone, REPLY_HI) == "hi"


@arun
async def test_a_kannada_reply_with_nothing_from_the_caller_moves_nothing() -> None:
    phone = Phone()
    assert await phone.turn(TE, heard("te", TE)) == "te"
    assert await reply(phone, REPLY_KN) == "te", "the model alone never moves the call"
    assert not getattr(phone.session, "language_switches", [])


@arun
async def test_english_replies_never_move_a_call() -> None:
    phone = Phone()
    assert await phone.turn("what is the price", heard("en", "what is the price", 0.95)) == "te"
    assert await reply(phone, "The green saree is in stock, which colour do you like?") == "te"


@arun
async def test_a_language_this_assistant_may_not_switch_to_is_never_reached_by_a_reply() -> None:
    phone = Phone(allowed=("te",))
    assert await phone.turn(CALLER_1, heard("kn", KN, 0.5)) == "te"
    assert await reply(phone, REPLY_KN) == "te"


@arun
async def test_one_clear_telugu_sentence_brings_a_kannada_call_back() -> None:
    phone = Phone()
    await phone.turn(CALLER_1, heard("kn", KN, 0.5))
    assert await reply(phone, REPLY_KN) == "kn"
    tel_in_kn = "ನಾಕು ಆಕುಪಚ್ಚ ಚೀರ ಧರ ತೆಲುಸುಕೋವಾಲಿ"   # Telugu, as the now Kannada-locked recogniser writes it
    assert await phone.turn(tel_in_kn, heard("te", TE, 0.5)) == "te", "(24 Dec review) clear Telugu words in Kannada letters bring the call back at once, also when the detector is unsure"


@arun
async def test_a_long_clear_kannada_sentence_switches_alone_english_never_does() -> None:
    long_kn = "ನನಗೆ ಹಸಿರು ಬಣ್ಣದ ಸೀರೆ ಬೇಕು ಎಷ್ಟು ಬೆಲೆ ಇದೆ ಹೇಳಿ"
    phone = Phone()
    assert await phone.turn(KN_AS_TE, heard("kn", long_kn, 0.95)) == "kn"
    assert phone.session.language_switches == [{"from": "te", "to": "kn", "why": "heard_one"}]
    phone = Phone()
    assert await phone.turn("what is the price of the green silk saree please tell me", heard("en", "what is the price of the green silk saree please tell me")) == "te"


@arun
async def test_unsure_turns_never_start_a_run_four_unsure_kannada_turns_leave_a_telugu_call_telugu() -> None:
    phone = Phone()
    assert [await phone.turn(TE, heard("kn", KN, 0.55)) for _ in range(4)] == ["te"] * 4


@arun
async def test_a_sure_turn_then_two_unsure_ones_in_the_same_language_switch() -> None:
    phone = Phone()
    assert [await phone.turn(KN_BADLY, ev) for ev in (heard("kn", KN, 0.7), heard("kn", KN2, 0.5), heard("kn", KN, 0.45))] == ["te", "te", "kn"]   # (0.7: sure, below the one-turn bar)
    assert phone.session.language_switches[-1]["why"] == "heard_turns"


# ---- false switches are worse than late ones -------------------------------------------------------------------------------------------------

BROTHER = [(TE, heard("te", TE)), (TE2, heard("te", TE2, 0.5)), (TE, heard("en", "rate", 0.4)), (TE2, heard("te", TE2)), (TE, heard("te", TE, 0.3)), (TE2, heard("te", TE2))]   # 6 Telugu turns, 3 sure, 3 unsure


@arun
async def test_the_brothers_telugu_call_pattern_never_switches() -> None:
    phone = Phone()
    for own, ev in BROTHER:
        assert await phone.turn(own, ev) == "te"
        assert await reply(phone, REPLY_TE_EN) == "te"
    assert not getattr(phone.session, "language_switches", [])


@pytest.mark.parametrize(
    "own",
    [
        "ఇల్కల్ చీర ఉందా అండీ, మైసూర్ silk కూడా కావాలి",   # saree and place names
        "నాకు ಮೈಸೂರು silk చీర కావాలి, ధర ఎంత",   # one Kannada-looking name written in Kannada letters
        "ఆ చీర ధర ఎంత, ಬೇಕು అండీ",   # a border caller: Telugu with one Kannada word
        "ఆ चीर చూపించండి అండీ",   # one Hindi word in a Telugu sentence
    ],
)
@arun
async def test_telugu_callers_with_kannada_or_hindi_words_names_and_places_never_switch(own: str) -> None:
    phone = Phone()
    for _ in range(3):
        assert await phone.turn(own, heard("te", TE, 0.5)) == "te"
        assert await reply(phone, REPLY_TE_EN) == "te"
    assert not caller_backs("నాకు ಮೈಸೂರು silk చీర కావాలి, ధర ఎంత", "kn"), "one name in Kannada letters does not back Kannada"


@pytest.mark.parametrize(("own", "after"), [("మీరు కన్నడ మాట్లాడతారా?", ["kn"] * 3), ("मुझे वो चीर చూపించండి", ["te", "hi", "hi"])])
@arun
async def test_what_the_letter_rule_already_did_is_unchanged_by_the_ear(own: str, after: list[str]) -> None:
    """The phone's own letter rule (owner, 6 Nov 2026) takes "do you speak Kannada?" as a request, and two turns of three Hindi words in Devanagari as Hindi: so it was before this repair, with the ear
    off and on alike (a question for the owner, not changed here)."""
    for ear in (False, True):
        phone = Phone(ear=ear)
        assert [await phone.turn(own, heard("te", TE, 0.5) if ear else None) for _ in range(3)] == after


@arun
async def test_a_kannada_reply_to_a_telugu_caller_with_one_kannada_name_moves_nothing() -> None:
    """The bar on the caller's letters: a name alone is not enough, even when the model (wrongly) answers in Kannada."""
    phone = Phone()
    assert await phone.turn("నాకు ಮೈಸೂರು silk చీర కావాలి, ధర ఎంత", heard("te", TE)) == "te"
    assert await reply(phone, REPLY_KN) == "te"


# ---- the listening sounds --------------------------------------------------------------------------------------------------------------------

@arun
async def test_no_listening_sound_in_the_calls_language_while_the_caller_seems_to_speak_another() -> None:
    phone = Phone()
    line: Any = phone.session.socket._line
    hold = line.backchannel_hold
    assert hold is not None and hold() is True, "(24 Dec review) the caller's first turn: nothing is known yet, no sound in the call's language"
    await phone.turn(CALLER_1, heard("kn", KN, 0.5))
    assert hold() is True, "the ear named Kannada (even unsure): no Telugu sound"
    await phone.turn(TE, heard("te", TE))
    assert hold() is False, "Telugu again: the sounds play"
    await phone.turn(TE, heard("en", "ok", 0.3))
    assert hold() is False, "English or nothing named: the sounds play as before"


def test_the_line_leaves_out_a_held_sound_and_counts_it() -> None:
    from app.telephony.line import PhoneLine

    async def go() -> int:
        line: Any = PhoneLine.__new__(PhoneLine)
        line.backchannel_hold, line.backchannels_held = (lambda: True), 0
        line.backchannel_clips = SimpleNamespace(next=lambda: pytest.fail("no clip may be taken"))
        await line._say_backchannel()
        return int(line.backchannels_held)

    assert asyncio.run(go()) == 1


# ---- the reply that switches: its voice, its guard ----------------------------------------------------------------------------------------

def test_the_switching_reply_is_spoken_and_guarded_in_its_own_language_not_the_calls() -> None:
    assert voice_language(REPLY_KN, "te") == "kn" and voice_language(REPLY_HI, "te") == "hi"

    class Inner:
        sample_rate = 24000

        def __init__(self) -> None:
            self.said: list[tuple[str, str]] = []

        def stream(self, text: str, language: str, *a: Any, **k: Any) -> AsyncIterator[bytes]:
            self.said.append((text, language))

            async def gen() -> AsyncIterator[bytes]:
                yield b""

            return gen()

    inner = Inner()
    voice = GuardedTts(inner, [], allowed_paise=frozenset({250000}))
    voice.note_caller("ಹಸಿರು ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು")
    for piece in ("ಆ ಸೀರೆ 1800 ರೂಪಾಯಿ ರೀ.", "वो साड़ी 1800 रुपये की है।", "ಆ ಸೀರೆ ₹1,800 ರೀ.", "ಆ ಸೀರೆ 2500 ರೂಪಾಯಿ ರೀ."):
        voice.note_caller("ಹಸಿರು ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು")
        voice.stream(piece, voice_language(piece, "te"))   # as the pipeline hands it over: the piece's own language, while the call still stands on Telugu
    assert [said for said, _ in inner.said] == [PRICE_SAFE["kn"], PRICE_SAFE["hi"], PRICE_SAFE["kn"], "ಆ ಸೀರೆ 2500 ರೂಪಾಯಿ ರೀ."], "a wrong price is blocked in Kannada and Hindi too, with the fallback line in that language"
    assert voice.amounts_blocked == 3


@pytest.mark.parametrize("text", ["ಆ ಸೀರೆ ಎರಡು ಸಾವಿರ ರೂಪಾಯಿ", "ಆ ಸೀರೆ 2 ಸಾವಿರ ರೂಪಾಯಿ", "वो साड़ी दो हज़ार रुपये की है"])
def test_a_wrong_price_in_kannada_or_hindi_words_is_blocked(text: str) -> None:
    from app.telephony.fact_pack import all_amounts_paise

    assert all_amounts_paise(text, price_context=True) == [200000]


def test_the_pipeline_tells_the_call_its_first_piece_once_per_reply_before_the_voice() -> None:
    order: list[str] = []

    class Tts(FakeTts):
        async def stream(self, text: str, language: str) -> AsyncIterator[bytes]:
            order.append(f"voice:{language}")
            async for chunk in super().stream(text, language):
                yield chunk

    class Llm:
        async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
            for piece in ("ಹೌದು ರೀ, ಹಸಿರು ಸೀರೆ ಇದೆ. ", "ಯಾವ ಬಣ್ಣ ಬೇಕು ರೀ?"):
                yield piece

    async def go() -> None:
        session = SimpleNamespace(language="te", system="", history=[])
        conv = Conversation(stt=FakeStt(), llm=Llm(), tts=Tts(), playout=FakePlayout(), session=session, models={"fast": "f", "strong": "s"})  # type: ignore[arg-type]
        def told(text: str) -> str | None:
            order.append(f"first:{script_of(text)}")
            return script_of(text)

        conv.on_reply_text = told
        await conv.run_turn(FakeAudioSource())
        await conv.run_turn(FakeAudioSource())

    asyncio.run(go())
    firsts = [o for o in order if o.startswith("first:")]
    assert firsts == ["first:kn", "first:kn"], "once per reply"
    assert order[0] == "first:kn" and order[1] == "voice:kn", "told before the first piece is spoken, and that piece is spoken by its own script's voice"


# ---- off by default ------------------------------------------------------------------------------------------------------------------------

@arun
async def test_with_the_ear_off_nothing_new_runs() -> None:
    phone = Phone(ear=False)
    s: Any = phone.session
    assert s.ear is None and getattr(s.conv, "on_reply_text", None) is None
    assert getattr(s.socket._line, "backchannel_hold", None) is None, "the line's sounds are never held"
    assert await phone.turn(CALLER_1) == "te"
    s._answer_once = lambda text, tm: asyncio.sleep(0)
    await s._answer("", SimpleNamespace())
    assert s.language == "te" and not getattr(s, "language_switches", [])


@arun
async def test_each_listened_turn_is_logged_with_codes_and_numbers_only(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        phone = Phone()
        await phone.turn(CALLER_1, heard("kn", KN, 0.5))
        await phone.turn(KN_AS_TE, heard("kn", KN))
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("phone_language_turn")]
    assert len(lines) == 2
    assert lines[0].startswith("phone_language_turn n=1 said=kn conf=0.50 words=") and "result=" in lines[0]
    for line in lines:
        assert not any(ch for ch in line if ord(ch) > 127), "no caller word (no Indian letter) is ever logged"


# ---- practice starts in the phone line's language ------------------------------------------------------------------------------------------

def test_get_talk_training_says_the_phone_lines_language_and_none_without_a_phone_side() -> None:
    from tests.fakes import TENANT_A, auth, make_client
    from tests.test_tt_talk_training import FakePacks, FakeRepo

    url = f"/v1/tenants/{TENANT_A.id}/talk-training"
    for service, want in ((SimpleNamespace(language="te"), "te"), (SimpleNamespace(language="kn"), "kn"), (None, None), (SimpleNamespace(language="xx"), None)):
        client, _ = make_client(talk_training=FakeRepo(), packs=FakePacks(), phone_inbound=service)
        got = client.get(url, headers=auth("a_owner"))
        assert got.status_code == 200, got.text
        assert got.json()["line_language"] == want


def test_a_practice_call_without_a_language_starts_in_the_lines_language_a_picked_one_wins() -> None:
    from app.telephony.line_language import line_language

    runtime = SimpleNamespace(phone_inbound=SimpleNamespace(language="te"))
    assert line_language(runtime) == "te" and line_language(SimpleNamespace()) is None
    import inspect

    from app.browser_voice import routes

    src = inspect.getsource(routes.voice_chat)
    assert 'first.get("mode") == PRACTICE_MODE and first.get("language") in (None, "", "line")' in src and "line_language, runtime, ctx.tenant.id) or language" in src


# ---- the independent review of 24 Dec 2026 (each was a failing test first) -------------------------------------------------------------------

@arun
async def test_review_1_a_telugu_first_reply_never_undoes_a_switch_asked_for_by_name() -> None:
    phone = Phone()
    assert await phone.turn("కన్నడలో మాట్లాడండి", heard("te", "కన్నడలో మాట్లాడండి")) == "kn", "asked by name: Kannada at once"
    assert await reply(phone, REPLY_TE) == "kn", "the reply started in Telugu (its history): the call stays where the caller asked"
    assert [sw["to"] for sw in phone.session.language_switches] == ["kn"]


@arun
async def test_review_1_a_telugu_reply_never_undoes_an_english_switch_or_a_one_turn_switch() -> None:
    phone = Phone()
    await phone.turn(TE, heard("te", TE))
    for own in ("what is the price of the green saree", "do you open the shop tomorrow"):
        await phone.turn(own, heard("en", own))
    assert phone.session.language == "en"
    assert await reply(phone, REPLY_TE) == "en", "Telugu heard BEFORE the switch backs nothing after it"
    phone = Phone()
    assert await phone.turn(CALLER_1, heard("kn", "ನನಗೆ ಹಸಿರು ಬಣ್ಣದ ಸೀರೆ ಬೇಕು ಹೇಳಿ", 0.95)) == "kn"
    assert await reply(phone, REPLY_TE) == "kn", "the Telugu letters of a Telugu-locked recogniser are no evidence for Telugu"


@arun
async def test_review_1_back_and_forth_is_bounded_the_second_recogniser_stops() -> None:
    phone = Phone(turns=2)
    for _ in range(3):   # three switches by request, one quiet turn after each
        await phone.turn("ಕನ್ನಡದಲ್ಲಿ ಮಾತಾಡಿ" if phone.session.language == "te" else "తెలుగులో మాట్లాడండి", heard(None, "x", 0.1))
        await phone.turn("సరే", heard(None, "x", 0.1))
    assert len(phone.session.language_switches) == 3
    assert not phone.ear.listening, "the third switch gives no new listening (RELISTENS = 2): the second recogniser stops"


@arun
async def test_review_2_listening_sounds_come_back_when_the_ear_stops_or_heard_nothing_or_was_unsure() -> None:
    phone = Phone(turns=2)
    hold: Any = phone.session.socket._line.backchannel_hold
    await phone.turn(CALLER_1, heard("kn", KN, 0.5))
    assert hold() is True
    await phone.turn(TE, None)
    assert hold() is False, "the last turn named nothing: the sounds play"
    phone = Phone()
    hold = phone.session.socket._line.backchannel_hold
    await phone.turn(TE, heard("kn", KN, 0.2))
    assert hold() is False, "too unsure to hold"
    phone = Phone(turns=1)
    hold = phone.session.socket._line.backchannel_hold
    await phone.turn(CALLER_1, heard("kn", KN, 0.5))
    assert not phone.ear.listening and hold() is False, "the ear has stopped: never held from an old answer"


@arun
async def test_review_3_an_old_weak_sign_does_not_back_a_reply_four_telugu_turns_later() -> None:
    phone = Phone(turns=9)
    await phone.turn(TE, heard("kn", KN, 0.02))
    for _ in range(4):
        await phone.turn(TE, heard("te", TE))
    assert await reply(phone, REPLY_KN) == "te"
    phone = Phone()
    await phone.turn(TE, heard("kn", KN, 0.3))
    assert await reply(phone, REPLY_KN) == "te", "below BACK_CONFIDENCE"


@arun
async def test_review_4_no_switch_on_a_reply_nobody_heard_or_after_the_call_ended() -> None:
    phone = Phone()
    await phone.turn(CALLER_1, heard("kn", KN, 0.5))
    assert await reply(phone, REPLY_KN, heard=False) == "te", "cut before its first sound"
    assert await reply(phone, REPLY_KN, interrupted=True) == "te", "interrupted with nothing said"
    phone = Phone()
    await phone.turn(CALLER_1, heard("kn", KN, 0.5))
    phone.session.socket._line._closed = True
    assert await reply(phone, REPLY_KN) == "te" and phone.sounds == [], "the call has ended: no switch, no new listening sounds"


@arun
async def test_review_5_no_sound_in_the_calls_language_during_the_first_turn_and_after_two_english_sentences() -> None:
    phone = Phone()
    hold: Any = phone.session.socket._line.backchannel_hold
    assert hold() is True, "the caller's first turn: nothing is known yet, silence rather than a Telugu sound"
    await phone.turn("వాట్ ఈజ్ ది ప్రైస్", heard("en", "what is the price of the green saree", 0.85))   # (English as a Telugu-locked recogniser writes it)
    await phone.turn("డు యు ఓపెన్", heard("en", "do you open the shop tomorrow", 0.85))
    assert hold() is True, "two English sentences at 0.8 or more"
    phone = Phone()
    hold = phone.session.socket._line.backchannel_hold
    await phone.turn(TE, heard("te", TE))
    await phone.turn("ఓకే", heard("en", "okay", 0.96))
    await phone.turn("ఓకే", heard("en", "okay", 0.96))
    assert hold() is False, "a Telugu caller's 'ok' twice is no English"


@arun
async def test_review_6_a_wrong_one_turn_switch_comes_back_with_the_callers_next_clear_telugu_sentence() -> None:
    phone = Phone()
    assert await phone.turn(TV_AS_TE, heard("kn", "ನನಗೆ ಹಸಿರು ಬಣ್ಣದ ಸೀರೆ ಬೇಕು ಹೇಳಿ", 0.9)) == "kn", "a television in Kannada, one clear sentence"
    tel_in_kn = "ನಾಕು ಆಕುಪಚ್ಚ ಚೀರ ಧರ ತೆಲುಸುಕೋವಾಲಿ"
    assert await phone.turn(tel_in_kn, heard("te", TE, 0.9)) == "te", "the caller's own next sentence, clearly Telugu: back"


def test_review_7_digits_in_a_kannada_reply_are_spoken_by_the_kannada_voice_and_the_script_is_read_over_the_first_pieces() -> None:
    voices: list[tuple[str, str]] = []

    class Tts(FakeTts):
        async def stream(self, text: str, language: str) -> AsyncIterator[bytes]:
            voices.append((text, language))
            async for chunk in super().stream(text, language):
                yield chunk

    class Llm:
        async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
            for piece in ("ಹಲೋ ಮೇಡಂ, green silk saree ಇದೆ. ", "ಬೆಲೆ ಎಷ್ಟು ಅಂದರೆ ಹೇಳ್ತೀನಿ ರೀ. ", "₹2,500. "):
                yield piece

    seen: list[str] = []

    async def go() -> None:
        session = SimpleNamespace(language="te", system="", history=[])
        conv = Conversation(stt=FakeStt(), llm=Llm(), tts=Tts(), playout=FakePlayout(), session=session, models={"fast": "f", "strong": "s"})  # type: ignore[arg-type]

        def told(text: str) -> str | None:
            seen.append(text)
            return script_of(text)

        conv.on_reply_text = told
        await conv.run_turn(FakeAudioSource())

    asyncio.run(go())
    assert script_of(seen[0]) is None and script_of(seen[1]) == "kn" and len(seen) == 2, "read over the first pieces until the script is clear"
    assert voices[-1][0].strip() == "₹2,500." and voices[-1][1] == "kn", "the digits of a Kannada reply: the Kannada voice"


def test_review_7_line_language_also_on_put_and_reset() -> None:
    from tests.fakes import TENANT_A, auth, make_client
    from tests.test_tt_talk_training import FakePacks, FakeRepo

    url = f"/v1/tenants/{TENANT_A.id}/talk-training"
    client, _ = make_client(talk_training=FakeRepo(), packs=FakePacks(), phone_inbound=SimpleNamespace(language="te"))
    body = client.get(url, headers=auth("a_owner")).json()["training"]
    assert client.put(url, headers=auth("a_owner"), json=body).json()["line_language"] == "te"
    assert client.post(url + "/reset", headers=auth("a_owner")).json()["line_language"] == "te"


# ---- gate D's findings ---------------------------------------------------------------------------------------------------------------------

@arun
async def test_d_an_everyday_kannada_sentence_counts_and_one_clear_turn_switches() -> None:
    phone = Phone()
    assert await phone.turn("హలో, మదువెగె సీరె నోడ్తా ఇద్దీని", heard("kn", "ಹಲೋ, ಮದುವೆಗೆ ಸೀರೆ ನೋಡ್ತಾ ಇದ್ದೀನಿ", 0.87)) == "kn"
    assert phone.session.language_switches[-1]["why"] == "heard_one"


@arun
async def test_d_between_0_6_and_0_8_two_turns_are_needed_and_names_and_loan_words_never_count() -> None:
    phone = Phone()
    assert [await phone.turn(KN_AS_TE, heard("kn", KN, 0.7)) for _ in range(2)] == ["te", "kn"]
    phone = Phone()
    assert await phone.turn("రవి కుమార్", heard("kn", "ರವಿ ಕುಮಾರ್", 0.95)) == "te", "a name"
    assert await phone.turn("సిల్క్ కలర్ రేట్", heard("kn", "ಸಿಲ್ಕ್ ಕಲರ್ ರೇಟ್", 0.95)) == "te", "loan words a Telugu caller says too"


@arun
async def test_d_short_english_readings_neither_break_nor_carry_a_run() -> None:
    phone = Phone(turns=9)
    assert await phone.turn(KN_BADLY, heard("kn", KN, 0.7)) == "te"
    assert await phone.turn("బెల్లె ఎస్టు", heard("en", "price", 0.45)) == "te"
    assert await phone.turn("సరి", heard("en", "ok", 0.95)) == "te"
    assert await phone.turn(KN_BADLY, heard("kn", KN2, 0.7)) == "kn", "the run of Kannada went on over the short English readings"


# ---- the second review and the television calls of gate D's fresh set (24 Dec 2026; each was a failing test first) ----------------------------------

TV_KN = "ಇವತ್ತಿನ ಸುದ್ದಿ, ಬೆಂಗಳೂರಿನಲ್ಲಿ ಮಳೆ ಜಾಸ್ತಿಯಾಗಿದೆ ಅಂತ ಹೇಳ್ತಾರೆ"   # a television line, as the detector writes it


@arun
async def test_r2_1_a_late_television_answer_loses_to_the_callers_own_clear_telugu_turn(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        phone = Phone()
        assert await phone.turn(TV_AS_TE, heard("kn", TV_KN, 0.9), delay=0.8) == "te", "the detector's answer comes after the reply has begun: weighed with the next turn"
        await asyncio.sleep(0.9)   # (the reply plays meanwhile: the late answer is in before the caller's next turn)
        assert await phone.turn(TE2, heard("te", TE2, 0.95)) == "te", "the caller's own turn, surely Telugu: the late switch is dropped"
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("phone_language_turn")]
    assert any(" n=2 " in line and "result=late_dropped" in line for line in lines), lines


@arun
async def test_r2_1_the_turn_after_a_late_switch_is_looked_at_and_logged(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        phone = Phone()
        await phone.turn(KN_AS_TE, heard("kn", "ನನಗೆ ಹಸಿರು ಬಣ್ಣದ ಸೀರೆ ಬೇಕು ಹೇಳಿ", 0.9), delay=0.8)
        await asyncio.sleep(0.9)
        assert await phone.turn(KN_AS_TE, heard("kn", KN2, 0.7)) == "kn"
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("phone_language_turn")]
    assert any(" n=2 " in line and "result=after_late" in line for line in lines), "before, this turn was never looked at"


@arun
async def test_tv_once_the_caller_has_clearly_spoken_telugu_one_turn_never_switches() -> None:
    phone = Phone()
    assert await phone.turn(TE, heard("te", TE, 0.95)) == "te"
    assert await phone.turn(TE2, heard("kn", TV_KN, 0.94)) == "te", "a television in Kannada after the caller's own Telugu: two clear turns or a request are needed"
    assert await phone.turn(TE, heard("te", TE, 0.9)) == "te"


@arun
async def test_tv_at_the_first_turn_switches_and_the_callers_next_sure_telugu_brings_it_back() -> None:
    phone = Phone()
    assert await phone.turn(TV_AS_TE, heard("kn", TV_KN, 0.94)) == "kn", "nothing known yet: one clear sentence switches (a real Kannada caller speaks Kannada from turn 1)"
    assert await phone.turn("ಅವುನಂಡಿ ಎರುಪು ಚೀರ ಕಾವಾಲಿ", heard("te", "అవునండీ, ఎరుపు రంగు పట్టు చీర కావాలి", 0.85)) == "te"
    assert phone.session.language_switches[-1]["why"] == "heard_home"


@arun
async def test_r2_2_after_a_wrong_switch_short_answers_do_not_use_up_the_ear_and_later_clear_telugu_brings_it_back() -> None:
    phone = Phone(turns=2)
    assert await phone.turn(TV_AS_TE, heard("kn", TV_KN, 0.94)) == "kn"
    for short in ("ಅವುನು", "ಸರೇ", "ಎಂತ", "ಓಕೇ"):
        await phone.turn(short, heard("en", "ok", 0.4))
    assert phone.ear.listening, "four short answers away from the line's language used up no listening turn"
    assert await phone.turn("ನಾಕು ಆಕುಪಚ್ಚ ಚೀರ ಧರ ತೆಲುಸುಕೋವಾಲಿ", heard("te", TE, 0.95)) == "te"


@arun
async def test_r2_2_the_ear_listens_to_at_most_twenty_turns_in_a_call() -> None:
    from app.telephony.language_ear import MAX_LISTENED

    phone = Phone(turns=99)
    for _ in range(MAX_LISTENED):
        await phone.turn(TE, heard("te", TE))
    assert not phone.ear.listening


@pytest.mark.parametrize("asked", ["తెలుగు లో చెప్పండి", "తెలుగు లో చెప్పండి ప్లీజ్", "ತೆಲುಗಲ್ಲಿ ಮಾತಾಡಿ", "तेलुगू"])
@arun
async def test_r2_2_asking_for_telugu_in_any_of_these_words_brings_the_call_back(asked: str) -> None:
    phone = Phone()
    assert await phone.turn(TV_AS_TE, heard("kn", TV_KN, 0.94)) == "kn"
    lang = "kn" if any("\u0c80" <= ch <= "\u0cff" for ch in asked) else "hi" if any("\u0900" <= ch <= "\u097f" for ch in asked) else "te"
    assert await phone.turn("x y", heard(lang, asked, 0.95)) == "te"


@pytest.mark.parametrize(("lang", "said"), [("kn", "ರವಿ ಕುಮಾರ್ ಧರ್ಮವರಂ ಅನಂತಪುರ"), ("kn", "ಗದ್ವಾಲ್ ಬನಾರಸಿ ಕಂಚಿ ಪೋಚಂಪಲ್ಲಿ"), ("kn", "ಬ್ಲೌಸ್ ಪೀಸ್ ಮ್ಯಾಚಿಂಗ್ ಬಾರ್ಡರ್"),
                                           ("hi", "ग्रीन सिल्क साड़ी विथ गोल्ड बॉर्डर"), ("hi", "अट्ठानवे पैंतालीस साठ तीस")])
@arun
async def test_r2_3_one_turn_of_names_saree_names_or_numbers_never_switches(lang: str, said: str) -> None:
    phone = Phone()
    assert await phone.turn("x y z w", heard(lang, said, 0.82)) == "te"


@arun
async def test_r2_4_a_run_survives_two_short_english_readings_not_three() -> None:
    phone = Phone(turns=9)
    await phone.turn(KN_AS_TE, heard("kn", KN, 0.7))
    for _ in range(2):
        await phone.turn("ಸರಿ", heard("en", "ok", 0.4))
    assert await phone.turn(KN_AS_TE, heard("kn", KN2, 0.7)) == "kn", "two short readings: the run went on"
    phone = Phone(turns=9)
    await phone.turn(KN_AS_TE, heard("kn", KN, 0.7))
    for _ in range(3):
        await phone.turn("ಸರಿ", heard("en", "ok", 0.4))
    assert await phone.turn(KN_AS_TE, heard("kn", KN2, 0.7)) == "te", "three: the run ended"


@arun
async def test_r2_5_a_mixed_speaker_switches_by_hearing_at_most_four_times_a_request_still_works() -> None:
    from app.telephony.language_ear import MAX_HEARD_SWITCHES

    phone = Phone(turns=99)
    to_kn = 0
    for _ in range(MAX_HEARD_SWITCHES + 2):
        before = phone.session.language
        await phone.turn(KN_AS_TE, heard("kn", KN, 0.7))
        await phone.turn(KN_AS_TE, heard("kn", KN2, 0.7))
        to_kn += int(before == "te" and phone.session.language == "kn")
        await phone.turn("ನಾಕು ಆಕುಪಚ್ಚ ಚೀರ ಕಾವಾಲಿ", heard("te", TE, 0.95))
    assert to_kn == MAX_HEARD_SWITCHES, "no more switches by hearing (coming back to Telugu always works)"
    assert await phone.turn("x y", heard("kn", "ಕನ್ನಡದಲ್ಲಿ ಮಾತಾಡಿ", 0.95)) == "kn", "a request always works"


# ---- the third review (24 Dec 2026; each was a failing test first) ----------------------------------------------------------------------------

@pytest.mark.parametrize("said", ["హిందీ ట్యూషన్ ఫీజు ఎంత చెప్పండి", "కన్నడ చీరలు గురించి చెప్పండి", "ఇంగ్లీష్ మీడియం అడ్మిషన్ ఫీజు చెప్పండి"])
def test_r3_1_tell_me_about_something_named_after_a_language_is_no_request(said: str) -> None:
    assert asked_for(said) is None


@pytest.mark.parametrize(("said", "want"), [("తెలుగు లో చెప్పండి", "te"), ("ಕನ್ನಡದಲ್ಲಿ ಹೇಳಿ", "kn"), ("ತೆಲುಗಲ್ಲಿ ಹೇಳಿ", "te"), ("हिंदी में बताइए", "hi"), ("ಕನ್ನಡದಲ್ಲಿ ಮಾತಾಡಿ", "kn")])
def test_r3_1_tell_in_a_language_is_a_request(said: str, want: str) -> None:
    assert asked_for(said) == want


@arun
async def test_r3_1_a_telugu_caller_asking_the_hindi_tuition_fee_stays_telugu() -> None:
    phone = Phone()
    assert await phone.turn("హిందీ ట్యూషన్ ఫీజు ఎంత చెప్పండి", heard("te", "హిందీ ట్యూషన్ ఫీజు ఎంత చెప్పండి", 0.95)) == "te"


@arun
async def test_r3_2_six_short_answers_heard_as_unsure_english_after_a_tv_line_never_stop_the_ear() -> None:
    phone = Phone(turns=6)
    assert await phone.turn(TV_AS_TE, heard("kn", TV_KN, 0.94)) == "kn"
    for _ in range(6):
        await phone.turn("ಚೀರ ಧರ", heard("en", "price", 0.4))
    assert phone.ear.listening, "away from the line's language only a turn surely in the call's language uses up listening"
    assert await phone.turn("ನಾಕು ಆಕುಪಚ್ಚ ಚೀರ ಧರ ತೆಲುಸುಕೋವಾಲಿ", heard("te", TE, 0.95)) == "te"


@arun
async def test_r3_3_names_ending_in_ta_are_no_sentence() -> None:
    from app.telephony.language_ear import says_a_sentence

    assert not says_a_sentence("kn", "ಲತಾ ಸೀತಾ ಗೀತಾ")
    assert says_a_sentence("kn", "ನಾನು ಮದುವೆಗೆ ಸೀರೆ ನೋಡ್ತಾ ಇದ್ದೀನಿ")
    phone = Phone()
    assert await phone.turn("x y z", heard("kn", "ಲತಾ ಸೀತಾ ಗೀತಾ", 0.9)) == "te"


@arun
async def test_r3_4_a_name_heard_as_unsure_telugu_does_not_send_a_kannada_caller_back() -> None:
    phone = Phone()
    assert await phone.turn(KN_AS_TE, heard("kn", "ನನಗೆ ಹಸಿರು ಬಣ್ಣದ ಸೀರೆ ಬೇಕು ಹೇಳಿ", 0.9)) == "kn"
    assert await phone.turn("ರವಿ", heard("te", "రవి కుమార్", 0.6)) == "kn", "one name at 0.6: not back to Telugu"


@arun
async def test_r3_5_a_short_yes_does_not_cancel_a_right_late_switch_and_a_late_request_is_never_dropped() -> None:
    phone = Phone()
    await phone.turn(KN_AS_TE, heard("kn", "ನನಗೆ ಹಸಿರು ಬಣ್ಣದ ಸೀರೆ ಬೇಕು ಹೇಳಿ", 0.9), delay=0.8)
    await asyncio.sleep(0.9)
    assert await phone.turn("హాం సరి", heard("te", "హాం సరి", 0.9)) == "kn", "'ಹಾಂ ಸರಿ' has no counted word: the late switch stands"
    phone = Phone()
    await phone.turn("నడదల్లి మాతాడి", heard("kn", "ಕನ್ನಡದಲ್ಲಿ ಮಾತಾಡಿ", 0.9), delay=0.8)   # (the call's own recogniser missed the language's name: the request is the ear's, and late)
    await asyncio.sleep(0.9)
    assert await phone.turn(TE2, heard("te", TE2, 0.95)) == "kn", "a request is never dropped"


@arun
async def test_r3_6_a_dropped_late_switch_does_not_count_towards_the_cap() -> None:
    phone = Phone()
    await phone.turn(TV_AS_TE, heard("kn", TV_KN, 0.9), delay=0.8)
    await asyncio.sleep(0.9)
    assert await phone.turn(TE2, heard("te", TE2, 0.95)) == "te"
    assert phone.ear.may_switch_by_hearing() and phone.ear._heard_switches == 0


# ---- the fourth check (24 Dec 2026; each was a failing test first) --------------------------------------------------------------------------

@arun
async def test_r4_1_two_short_telugu_answers_in_a_row_bring_the_call_home_after_a_tv_line() -> None:
    phone = Phone()
    assert await phone.turn(TV_AS_TE, heard("kn", TV_KN, 0.94)) == "kn"
    assert await phone.turn("ಚೀರ ಧರ", heard("te", "చీర ధర", 0.95)) == "kn", "one short answer: not yet"
    assert await phone.turn("ಪಟ್ಟು ಚೀರ", heard("te", "పట్టు చీర", 0.95)) == "te", "the second in a row, both with everyday Telugu words: home"
    assert phone.session.language_switches[-1]["why"] == "heard_home"


@arun
async def test_r4_1_a_late_tv_answer_loses_to_a_short_telugu_answer_of_the_callers_own() -> None:
    phone = Phone()
    await phone.turn(TV_AS_TE, heard("kn", TV_KN, 0.9), delay=0.8)
    await asyncio.sleep(0.9)
    assert await phone.turn("చీర ధర", heard("te", "చీర ధర", 0.95)) == "te"


@arun
async def test_r4_1_a_name_alone_never_brings_the_call_home_and_a_kannada_caller_giving_name_and_place_stays_kannada() -> None:
    phone = Phone()
    assert await phone.turn(KN_AS_TE, heard("kn", "ನನಗೆ ಹಸಿರು ಬಣ್ಣದ ಸೀರೆ ಬೇಕು ಹೇಳಿ", 0.9)) == "kn"
    assert await phone.turn("ರವಿ ಕುಮಾರ್", heard("te", "రవి కుమార్", 0.9)) == "kn", "a name, even at 0.9"
    assert await phone.turn("ಹುಬ್ಬಳ್ಳಿ ಧಾರವಾಡ", heard("te", "హుబ్బళ్ళి ధారవాడ", 0.9)) == "kn", "name, then place, two turns in a row: no everyday Telugu word in them, so Kannada stays"


@pytest.mark.parametrize(("said", "want"), [("తెలుగులో చెప్పండి ప్లీజ్", "te"), ("తెలుగులో ధర చెప్పండి", "te"), ("ಕನ್ನಡದಲ್ಲಿ ಬೆಲೆ ಹೇಳಿ", "kn")])
def test_r4_2_the_in_form_joined_to_the_name_with_another_word_is_a_request(said: str, want: str) -> None:
    assert asked_for(said) == want


def test_r4_2_still_no_request_without_the_in_form() -> None:
    assert asked_for("హిందీ ట్యూషన్ ఫీజు ఎంత చెప్పండి") is None and asked_for("కన్నడ చీరలు గురించి చెప్పండి") is None


# ---- the last look (24 Dec 2026) -------------------------------------------------------------------------------------------------------------

@arun
async def test_r5_1_a_yes_between_two_short_telugu_answers_keeps_the_count() -> None:
    phone = Phone()
    assert await phone.turn(TV_AS_TE, heard("kn", TV_KN, 0.94)) == "kn"
    await phone.turn("ಚೀರ ಧರ", heard("te", "చీర ధర", 0.95))
    await phone.turn("ಅವುನು", heard("te", "అవును", 0.95))
    assert await phone.turn("ಪಟ್ಟು ಚೀರ", heard("te", "పట్టు చీర", 0.95)) == "te"


@arun
async def test_r5_1_shared_loan_words_never_send_a_kannada_caller_home_numbers_of_the_language_count() -> None:
    phone = Phone()
    assert await phone.turn(KN_AS_TE, heard("kn", "ನನಗೆ ಹಸಿರು ಬಣ್ಣದ ಸೀರೆ ಬೇಕು ಹೇಳಿ", 0.9)) == "kn"
    await phone.turn("ಸಿಲ್ಕ್ ಶಾಪ್", heard("te", "సిల్క్ షాప్", 0.95))
    assert await phone.turn("ಬ್ಲೌಸ್ ರೇಟ್", heard("te", "బ్లౌజ్ రేట్", 0.95)) == "kn"
    phone = Phone()
    assert await phone.turn(TV_AS_TE, heard("kn", TV_KN, 0.94)) == "kn"
    await phone.turn("ರೆಂಡು ವೇಲು", heard("te", "రెండు వేలు", 0.95))
    assert await phone.turn("ತಕ್ಕುವ ಚೀರ", heard("te", "తక్కువ చీర చూపించు", 0.95)) == "te"


@pytest.mark.parametrize(("said", "want"), [("తెలుగులో ధర చెప్పండి", "te"), ("హిందీలో పుస్తకాలు చెప్పండి", None), ("ಕನ್ನಡದಲ್ಲಿ ಬೆಲೆ ಹೇಳಿ", "kn"), ("తెలుగులో చెప్పండి ప్లీజ్", "te")])
def test_r5_2_the_joined_in_form_asks_only_with_tell_polite_or_price_words(said: str, want: str | None) -> None:
    assert asked_for(said) == want


# ---- a slow detector (24 Dec 2026, before ten calls at once) -----------------------------------------------------------------------------------

LONG_KN = "ನನಗೆ ಹಸಿರು ಬಣ್ಣದ ಸೀರೆ ಬೇಕು ಎಷ್ಟು ಬೆಲೆ ಇದೆ ಹೇಳಿ"
NO_SIGN_IN_KN = "ಆಕುಪಚ್ಚ ತೆಲುಸುಕೋವಾಲಿ"   # ... with none of the words of language_signs.TABLE in it
TE_IN_KN = "ನಾಕು ಆಕುಪಚ್ಚ ಚೀರ ಧರ ತೆಲುಸುಕೋವಾಲಿ"


async def _answered(phone: Phone) -> None:
    """The reply is spoken; the late detector finishes meanwhile."""
    while phone.ear._tasks:
        await asyncio.wait(set(phone.ear._tasks))


@arun
async def test_a_late_answer_of_the_detector_switches_one_turn_later_and_is_counted() -> None:
    phone = Phone()
    assert await phone.turn(KN_BADLY, heard("kn", LONG_KN, 0.95), delay=0.1) == "te", "not finished: this turn is answered as before, without waiting"
    assert phone.ear.counts["late"] == 1
    await _answered(phone)
    assert await phone.turn(KN_BADLY, heard("kn", KN, 0.95)) == "kn"
    assert phone.ear.counts["late"] == 1 and phone.ear.counts["lost"] == 0


@arun
async def test_a_late_answer_also_brings_a_switched_call_back_one_turn_later() -> None:
    phone = Phone()
    assert await phone.turn(KN_AS_TE, heard("kn", LONG_KN, 0.95)) == "kn"
    assert await phone.turn(NO_SIGN_IN_KN, heard("te", TE, 0.95), delay=0.1) == "kn"
    await _answered(phone)
    assert await phone.turn(NO_SIGN_IN_KN, heard("te", TE2, 0.95)) == "te"


@arun
async def test_an_answer_later_than_the_callers_next_turn_is_lost_counted_and_never_switches_wrongly() -> None:
    phone = Phone()
    phone.ear._wait_s = 0.0
    for _ in range(4):
        assert await phone.turn(TE, heard("kn", LONG_KN, 0.95), delay=60) == "te"
    assert phone.ear.counts["late"] == 4 and phone.ear.counts["lost"] == 3, "(the last one is still at work when the call ends)"
    await phone.ear.close()


@arun
async def test_a_detector_in_time_counts_nothing_as_late() -> None:
    phone = Phone()
    for own, ev in BROTHER:
        await phone.turn(own, ev)
    assert phone.ear.counts["late"] == 0 and phone.ear.counts["lost"] == 0


def test_the_end_of_call_line_shows_the_slow_answers_and_no_words() -> None:
    from app.telephony.language_ear import LanguageEar

    ear = LanguageEar(lambda: FakeStt(""), ("te", "kn"), "te", turns=6)
    ear.counts.update(heard=3, late=2, lost=1)
    assert ear.summary() == "seconds=0.0 heard=3 unsure=0 silent=0 failed=0 again=0 late=2 lost=1 no_answer=0 gave_way=0 closed=- slowest_ms=0 no_speech=0"
