"""A caller who speaks another language than the line's (23 Dec 2026: a Kannada caller on the Telugu line was answered in Telugu for seven turns). The call's own recogniser is locked to the line's language, so it writes
every language in Telugu letters; a second one, on "auto", hears which language it is. All words here are invented."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from functools import partial, wraps
from types import SimpleNamespace
from typing import Any

import pytest

from app.assistant.language import _counts
from app.conversation import providers
from app.conversation.parts import SttEvent
from app.telephony import language_rule
from app.telephony.call_session import CallVoiceSession
from app.telephony.language_ear import (
    LanguageEar,
    allowed_languages,
    asked_for,
    says_something,
    speech_only,
)

ALL = ("te", "kn", "hi", "en")
KN_AS_TE = "నమగె హసిరు సీరె బేకు ఎష్టు"   # Kannada as the locked Telugu recogniser writes it
KN_BADLY = "నామగ హసురు శీరే బెక్క ఎస్టు"   # the same, written so badly that no word of language_signs.TABLE is in it: for the rules that have only the detector to go by
KN = "ನಮಗೆ ಹಸಿರು ಸೀರೆ ಬೇಕು ಎಷ್ಟು"
KN2 = "ನಾಳೆ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತದೆಯೇ ಹೇಳಿ"
HI, HI2 = "मुझे हरी साड़ी की कीमत जाननी है", "क्या कल दुकान खुली रहेगी"
EN, EN2 = "what is the price of the green saree", "do you open the shop tomorrow"
TE, TE2 = "నాకు ఆకుపచ్చ చీర ధర తెలుసుకోవాలి", "రేపు షాప్ తెరిచి ఉంటుందా"


def arun(fn: Callable[..., Awaitable[None]]) -> Callable[..., None]:
    @wraps(fn)
    def run(**kw: Any) -> None:
        async def main() -> None:
            await fn(**kw)

        asyncio.run(main())

    return run


class Stt:
    """Says one line for one listening, after `delay`."""

    sample_rate = 16000

    def __init__(self, event: SttEvent | None, delay: float = 0.0, boom: bool = False) -> None:
        self.event, self.delay, self.boom, self.got = event, delay, boom, 0
        self.ended = False

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
        if self.boom:
            raise RuntimeError("no connection")
        async for frame in frames:
            self.got += len(frame)
            if self.got >= 3 * 640:
                break
        await asyncio.sleep(self.delay)
        if self.event is not None:
            yield self.event


async def mic() -> AsyncIterator[bytes]:
    for _ in range(3):
        yield b"\0" * 640
    await asyncio.sleep(30)


_DEFAULT = object()


def heard(language: str | None, text: str, confidence: Any = _DEFAULT) -> SttEvent:
    """(24 Dec 2026) By default sure: English 0.95 (its bar is 0.9); our Indian languages 0.7, below the one-turn bar ONE_TURN_CONFIDENCE, so these tests keep the two-turn rule."""
    if confidence is _DEFAULT:
        confidence = 0.95 if language == "en" else 0.7
    return SttEvent("final", text, language, confidence)


class Phone:
    """A phone session with only its language parts, driven one caller turn at a time through the real wrapper."""

    def __init__(self, start: str = "te", allowed: Any = ALL, turns: int = 6, ear: bool = True) -> None:
        self.detected: list[Stt] = []
        self.used: list[Stt] = []
        self.locked: list[str] = []
        s: Any = CallVoiceSession.__new__(CallVoiceSession)
        self.session = s
        s.language, s._speakable = start, lambda lang: lang
        s.conv = SimpleNamespace(session=SimpleNamespace(language=start, system=""), stt=None)
        self.own = Stt(None)
        self.sounds: list[str] = []
        s.socket = SimpleNamespace(_line=SimpleNamespace(listening_sounds=self.sounds.append, whispers=[]))

        def stt_for(lang: str) -> Any:
            self.locked.append(lang)
            return self.own

        async def send(message: Any) -> None: ...

        s.parts = SimpleNamespace(system_for=lambda lang: f"system {lang}", stt_for=stt_for, pinned_language=lambda: None, language_ear=(lambda home: self.ear) if ear else None)
        s.usage = SimpleNamespace(stt_seconds=0.0)
        s._send = send
        s.conv.stt = stt_for(start)
        self.ear: LanguageEar = LanguageEar(self._detector, allowed, start, turns=turns, open_after_s=0.0, wait_s=0.3)
        s.listen_for_languages()

    def _detector(self) -> Any:
        self.used.append(self.detected.pop(0))
        return self.used[-1]

    async def at_hang_up(self) -> str | None:
        """As run_call does it: "stop" or "unsure" is recorded, None is not."""
        for one in await self.ear.leftover():
            self.session.call_again.heard(one.n, one.own, one.heard)
        return None if self.session.call_again.changed_their_mind else self.session.take_late_refusal()

    async def turn(self, locked_text: str, detected: SttEvent | None = None, delay: float = 0.0, boom: bool = False) -> str:
        """What the own recogniser wrote, what the detector heard -> the call's language when the reply starts."""
        self.detected[:] = [Stt(detected, delay, boom)]
        self.own.event, self.own.got = SttEvent("final", locked_text), 0
        async for ev in self.session.conv.stt.events(mic()):
            if ev.kind == "final":
                assert ev.text == locked_text, "the call's own words are untouched"
                break
        await asyncio.sleep(0.01)
        while self.detected and self.ear._now.open:   # (25 Dec 2026) the turn's detector is taken before the next turn puts its own there, however busy the machine is
            await asyncio.sleep(0.001)
        while not delay and self.ear._now.open:   # a detector without a `delay` has answered before the reply is decided, however busy the machine is
            await asyncio.wait(set(self.ear._now.open))
        await self.session._follow_language(locked_text)
        return str(self.session.language)


# ---- the fault -------------------------------------------------------------------------------------------------------------------------------

@arun
async def test_the_fault_without_the_ear_kannada_in_telugu_letters_never_switches() -> None:
    phone = Phone(ear=False)
    for _ in range(7):
        assert await phone.turn(KN_AS_TE) == "te"
    assert phone.locked == ["te"]


def test_one_line_with_both_scripts_is_not_enough_for_the_letters_rule() -> None:
    """The real call's one mixed line had 24 Telugu and 10 Kannada letters."""
    line = "నమగెహసిరుసీరె బేకుఎష్టుహే ಬೇಕುಹೇಳಿನೀ"
    per, _ = _counts(line)
    assert (per["te"], per["kn"]) == (24, 10)
    assert language_rule.decide("te", line, ("kn", 1)).switch_to is None


@arun
async def test_the_mixed_line_does_switch_when_the_ear_hears_kannada() -> None:
    phone = Phone()
    mixed = "నమగెహసిరుసీరె బేకుఎష్టుహే ಬೇಕುಹೇಳಿನೀ"
    assert await phone.turn(KN_AS_TE, heard("kn", KN)) == "te"
    assert await phone.turn(mixed, heard("kn", KN2)) == "kn"


# ---- the other languages on a Telugu line ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("lang", "one", "two"), [("kn", KN, KN2), ("hi", HI2, HI), ("en", EN, EN2)])   # (24 Dec 2026: a Hindi sentence of 6 counted words now switches alone, so the short one comes first)
@arun
async def test_a_caller_in_another_language_gets_it_by_the_second_answer(lang: str, one: str, two: str) -> None:
    phone = Phone()
    assert await phone.turn(KN_AS_TE, heard(lang, one)) == "te", "one turn alone never switches"
    assert await phone.turn(KN_AS_TE, heard(lang, two)) == lang
    assert phone.session.language_switches == [{"from": "te", "to": lang, "why": "heard_turns"}]
    assert phone.locked == ["te", lang], "the recogniser is locked again, to the new language"
    assert phone.session._heard_text == two, "the reply answers the words in the caller's own letters"
    assert phone.sounds == [lang], "the listening sounds are made again: none in the old language is left"


@arun
async def test_a_sentence_and_a_short_turn_are_enough_in_either_order_short_ones_alone_never_are() -> None:
    short, short_as_te = "ಬೆಲೆ ಎಷ್ಟು", "బెలె ఎష్టు"
    for first, second in ((KN, short), (short, KN)):
        phone = Phone()
        assert [await phone.turn(KN_AS_TE, heard("kn", t)) for t in (first, second)] == ["te", "kn"]
    phone = Phone()
    assert [await phone.turn(short_as_te, heard("kn", short)) for _ in range(4)] == ["te"] * 4


@arun
async def test_a_language_asked_for_by_name_switches_at_once() -> None:
    phone = Phone()
    assert await phone.turn("మాతాడి దయవిట్టు నీవు", heard("kn", "ದಯವಿಟ್ಟು ಕನ್ನಡದಲ್ಲಿ ಮಾತನಾಡಿ")) == "kn"
    assert phone.session.language_switches[0]["why"] == "heard_request"


# ---- a Telugu call stays Telugu --------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("said", ["hello", "ok", "hello hello, can you hear me?", "thank you madam", "Ravi Kumar", "nine eight four zero two", "silk saree green colour price", "WhatsApp photo catalogue delivery", "नमस्ते जी", "ಸರಿ",
                                  "नौ आठ चार शून्य दो पांच", "नाइन एट फोर जीरो टू", "रवि कुमार", "रवि कुमार का", "रवि कुमार का और लक्ष्मी का", "सिल्क साड़ी ग्रीन कलर", "ಒಂಬತ್ತು ಎಂಟು ನಾಲ್ಕು ಸೊನ್ನೆ ಎರಡು", "ರವಿ ಕುಮಾರ್", "ಸಿಲ್ಕ್ ಸೀರೆ ಗ್ರೀನ್ ಕಲರ್"])
@arun
async def test_hello_ok_names_numbers_and_product_words_never_switch(said: str) -> None:
    phone = Phone()
    lang = max(_counts(said)[0], key=lambda k: _counts(said)[0][k])   # as the detector would name it: by its letters
    for _ in range(5):
        assert await phone.turn("హలో", heard(lang, said)) == "te"


@arun
async def test_a_telugu_turn_in_between_ends_the_run() -> None:
    phone = Phone()
    assert [await phone.turn(TE, ev) for ev in (heard("hi", HI2), heard("te", TE), heard("hi", HI2))] == ["te"] * 3   # (HI2: 5 words; a sure 6-word Hindi sentence switches alone since 24 Dec)


@arun
async def test_a_detector_that_is_not_sure_or_does_not_say_how_sure_decides_nothing() -> None:
    for confidence in (0.4, None):
        phone = Phone()
        assert [await phone.turn(TE, heard("kn", KN, confidence)) for _ in range(4)] == ["te"] * 4
        assert phone.ear.counts["unsure"] == 4


@arun
async def test_a_telugu_call_never_waits_for_the_detector() -> None:
    phone = Phone()
    clock = asyncio.get_running_loop().time
    for _ in range(3):
        began = clock()
        assert await phone.turn(TE, heard("te", TE), delay=0.2) == "te"
        assert clock() - began < 0.1
    await phone.ear.close()


@arun
async def test_the_reply_waits_only_after_a_turn_in_another_language() -> None:
    phone = Phone()
    await phone.turn(KN_AS_TE, heard("kn", KN))
    assert await phone.turn(KN_AS_TE, heard("kn", KN2), delay=0.15) == "kn"
    assert phone.session._heard_text == KN2


@arun
async def test_a_late_detector_still_switches_at_the_second_answer() -> None:
    phone = Phone()
    assert await phone.turn(KN_AS_TE, heard("kn", KN), delay=0.05) == "te"
    await asyncio.sleep(0.1)   # (the reply is being spoken)
    assert await phone.turn(KN_AS_TE, heard("kn", KN2), delay=0.05) == "kn"


@arun
async def test_a_detector_that_fails_changes_nothing_is_tried_twice_more_and_given_up() -> None:
    phone = Phone()
    assert [await phone.turn(TE, boom=True) for _ in range(6)] == ["te"] * 6
    assert not phone.ear.listening and len(phone.used) == 3 and "failed=3 again=2" in phone.ear.summary(), "one try per turn, two new tries per call, then it is left alone"


@arun
@pytest.mark.parametrize("bad", [1, 2])
async def test_a_detector_refused_once_or_twice_still_finds_the_callers_language(bad: int) -> None:
    phone = Phone()
    for _ in range(bad):
        assert await phone.turn(KN_BADLY, boom=True) == "te"
    assert await phone.turn(KN_BADLY, heard("kn", KN)) == "te"
    assert await phone.turn(KN_BADLY, heard("kn", KN2)) == "kn"
    assert f"failed={bad} again={bad}" in phone.ear.summary()


@arun
async def test_a_refused_detector_is_not_tried_again_in_the_same_turn_and_never_waited_for() -> None:
    phone = Phone()
    phone.detected[:] = [Stt(None, boom=True), Stt(heard("kn", KN))]
    piece, _ = phone.ear.start()
    piece.spoke.set()
    await asyncio.wait(set(phone.ear._now.open))
    assert not phone.ear.listening, "the caller goes on in the same turn: no second connection"
    began = asyncio.get_running_loop().time()
    await phone.ear.verdict("te", TE)
    assert asyncio.get_running_loop().time() - began < 0.1 and phone.ear.listening and len(phone.used) == 1


@arun
async def test_the_new_try_is_counted_only_when_a_connection_is_made() -> None:
    phone = Phone()
    await phone.turn(TE, boom=True)
    for _ in range(3):
        await phone.ear.read(TE, "te")   # turns in which nothing was heard by the detector: no connection
    assert phone.ear.counts["again"] == 0 and phone.ear.listening


@arun
async def test_a_pause_with_no_words_is_dropped_and_is_not_a_failure() -> None:
    phone = Phone()
    phone.detected[:] = [Stt(None, delay=30)]
    phone.own.event, phone.own.got = None, 0
    assert [ev async for ev in phone.session.conv.stt.events(mic())] == []
    await asyncio.sleep(0.01)
    assert not phone.ear._now.open and phone.ear.listening and phone.ear.counts["failed"] == 0


# ---- the shop's languages, and going back ----------------------------------------------------------------------------------------------------

def test_which_languages_are_the_shops() -> None:
    assert allowed_languages(None) == set(), "a record that could not be read: only by asking, as before"
    assert allowed_languages({"persona_in": "my_assistant", "languages": ["te"]}) == set(ALL), "the main assistant's row only repeats its main language"
    assert allowed_languages({"persona_in": "employee", "languages": ["te", "kn"], "auto_switch_language": True}) == {"te", "kn"}
    assert allowed_languages({"persona_in": "employee", "languages": ["te", "kn"], "auto_switch_language": False}) == set()


@arun
async def test_a_language_that_is_not_switched_on_is_not_switched_to_unless_asked_for() -> None:
    phone = Phone(allowed=("te", "kn"))
    assert [await phone.turn(KN_AS_TE, heard("hi", HI)) for _ in range(4)] == ["te"] * 4
    assert await phone.turn("హిందీలో మాట్లాడండి") == "hi", "asking for it by name works as before"


@arun
async def test_with_no_other_language_the_second_recogniser_is_never_opened() -> None:
    phone = Phone(allowed=())
    await phone.turn(TE, heard("kn", KN))
    assert len(phone.detected) == 1 and phone.ear.seconds == 0


@arun
async def test_the_caller_can_switch_back() -> None:
    phone = Phone(turns=3)
    for ev in (heard("te", TE), heard("kn", KN), heard("kn", KN2)):
        await phone.turn(KN_AS_TE, ev)
    assert phone.session.language == "kn"
    assert await phone.turn("ನಾಕು ಚೀರ ಧರ ಕಾವಾಲಿ", heard("te", TE)) == "te", "(24 Dec 2026) back to the line's own language: one sure turn is enough"
    assert phone.session.language_switches[-1]["why"] == "heard_home"
    assert phone.sounds == ["kn", "te"]


@arun
async def test_it_listens_for_the_first_turns_only_and_counts_the_seconds() -> None:
    phone = Phone(turns=2)
    for _ in range(4):
        await phone.turn(TE, heard("te", TE))
    assert phone.ear.seconds == pytest.approx(2 * 3 * 0.02) == phone.session.usage.stt_seconds, "counted for the ledger with the call's own seconds"


def test_what_counts_for_a_language() -> None:
    assert [says_something(lang, said) > 0 for lang, said in (("kn", KN), ("kn", "ಬೆಲೆ ಎಷ್ಟು"), ("kn", "ಬೆಲೆ"), ("en", "green saree price"), ("en", EN), ("hi", "ठीक है जी"))] == [True, True, False, False, True, False]


def test_only_a_request_to_speak_a_language_is_a_request() -> None:
    assert [asked_for(t) for t in ("speak in Hindi", "Hindi please", "ಕನ್ನಡದಲ್ಲಿ ಮಾತನಾಡಿ", "हिंदी में बात कीजिए")] == ["hi", "hi", "kn", "hi"]
    assert [asked_for(t) for t in ("do you have hindi books", "hindi books in stock", "I can't speak Hindi", "English and Hindi")] == [None] * 4


@arun
async def test_other_indian_languages_heard_as_unsure_english_do_not_make_the_call_english() -> None:
    phone = Phone()
    assert [await phone.turn("కల్ సుబహ్ కాల్", heard("en", "call the customer tomorrow what is it", 0.77)) for _ in range(4)] == ["te"] * 4


@arun
async def test_the_run_ends_with_an_unsure_turn_or_a_third_language_and_survives_one_empty_turn_only() -> None:
    kn, kn2 = heard("kn", KN), heard("kn", KN2)
    for between, end in (([heard("ta", "எனக்கு பச்சை சேலை வேண்டும்")], "te"), ([heard("hi", HI2)], "te"), ([heard("kn", "ರವಿ ಕುಮಾರ್")], "kn"), ([heard("kn", "ರವಿ ಕುಮಾರ್")] * 2, "te")):
        phone = Phone(turns=9)
        await phone.turn(KN_BADLY, kn)
        for ev in between:
            assert await phone.turn("హలో", ev) == "te"
        assert await phone.turn(KN_BADLY, kn2) == end, between
    phone = Phone()
    assert [await phone.turn(KN_BADLY, ev) for ev in (kn, heard("kn", KN, 0.3), kn2)] == ["te"] * 3, "a turn the detector is not sure of ends it"
    phone = Phone()
    assert [await phone.turn(KN_BADLY, ev) for ev in (kn, heard("kn", KN, 0.4), kn2)] == ["te", "te", "kn"], "(24 Dec 2026) unsure at 0.4 in the RUNNING language carries the run on"


def test_the_earlier_audio_is_only_the_speech_in_it() -> None:
    quiet, loud = b"\0" * 32000, b"\x00\x20" * 8000
    assert len(loud) < len(speech_only(quiet + loud + quiet)) <= len(loud) + 12 * 640


# ---- a turn in several pieces, and the end of a call -----------------------------------------------------------------------------------------

async def listen(phone: Phone, words: str, ev: SttEvent, delay: float = 0.0) -> None:
    phone.detected.append(Stt(ev, delay))
    phone.own.event, phone.own.got = SttEvent("final", words), 0
    async for one in phone.session.conv.stt.events(mic()):
        if one.kind == "final":
            break


@arun
async def test_a_turn_in_two_pieces_is_answered_from_all_of_it_or_from_the_calls_own_words() -> None:
    for late in (False, True):
        phone = Phone()
        await phone.turn(KN_AS_TE, heard("kn", KN))
        await listen(phone, "బెలె ఎష్టు", heard("kn", "ಬೆಲೆ ಎಷ್ಟು"))
        await asyncio.sleep(0.01)
        await listen(phone, "కాల్ మాడబేడి", heard("kn", "ಬೆಲೆ ಎಷ್ಟು ಮತ್ತೆ ಕಾಲ್ ಮಾಡಬೇಡಿ"), 5.0 if late else 0.0)
        await phone.session._follow_language("బెలె ఎష్టు కాల్ మాడబేడి")
        assert phone.session.language == ("te" if late else "kn")
        if not late:
            assert "ಮಾಡಬೇಡಿ" in phone.session._heard_text and any("కాల్" in t for t in phone.session.also_heard())
        await phone.ear.close()


@arun
async def test_do_not_call_me_heard_only_by_the_second_recogniser_is_acted_on_without_a_switch() -> None:

    phone = Phone()
    assert await phone.turn("నో కాల్స్ ఇట్", heard("en", "please do not call me again")) == "te"

    rules = Rules(phone)
    await rules.say("నో కాల్స్ ఇట్")
    assert rules.events == ["stop"]


class Rules:
    """The phone model's fixed rules over a session's two recognisers; the model itself answers "MODEL"."""

    def __init__(self, phone: Phone) -> None:
        from app.telephony.phone_llm import PhoneLlm

        class Model:
            async def stream(self, *a: Any) -> AsyncIterator[str]:
                yield "MODEL"

        self.events: list[str] = []
        self.phone, self.said = phone, list[dict[str, str]]()
        self.llm = PhoneLlm(Model(), "Padma Silks", lambda: str(phone.session.language), on_event=self.events.append)
        self.llm.also_heard, self.llm.late_refusal = phone.session.also_heard, phone.session.take_late_refusal
        phone.ear.needed = lambda: self.llm.awaiting_confirm or phone.session.refusal_open()

    async def say(self, text: str) -> str:
        self.said.append({"role": "user", "content": text})
        out = "".join([p async for p in self.llm.stream("s", self.said, "m")])
        self.said.append({"role": "assistant", "content": out})
        return out

    async def turn(self, own: str, ev: SttEvent | None, delay: float = 0.3) -> str:
        await self.phone.turn(own, ev, delay)
        out = await self.say(self.phone.session._heard_text or own)
        await asyncio.sleep(0.35)   # the reply is spoken; the late detector finishes
        return out


@arun
async def test_the_ai_line_is_said_once_and_the_price_question_after_it_is_answered() -> None:
    from app.telephony import persona

    rules = Rules(Phone())
    assert await rules.turn("are you a robot?", heard("en", "are you a robot?")) == persona.HONEST_AI["te"]
    assert await rules.turn("చీర ధర ఎంత", heard("te", "చీర ధర ఎంత")) == "MODEL"
    rules = Rules(Phone())
    assert await rules.turn("ఆర్ యు రో", heard("en", "are you a robot?")) == "MODEL"
    assert await rules.turn("చీర ధర ఎంత", heard("te", "చీర ధర ఎంత")) == "MODEL", "late words of the turn before are no question of this one"


@arun
async def test_no_please_do_call_after_dont_call_is_not_recorded_as_do_not_call() -> None:
    rules = Rules(Phone())
    await rules.turn("నో కాల్స్ ఇట్", heard("en", "please do not call me again"))
    assert await rules.turn("please call me tomorrow", heard("en", "please call me tomorrow"), 0.0) == "MODEL" and rules.events == [], "the newer words win"


@arun
async def test_a_late_do_not_call_me_that_only_the_detector_wrote_is_acted_on_at_the_next_turn() -> None:
    rules = Rules(Phone())
    assert await rules.turn("నో కాల్స్ ఇట్", heard("en", "please do not call me again")) == "MODEL"
    await rules.turn("చీర ధర ఎంత", heard("te", "చీర ధర ఎంత"))
    assert rules.events == ["stop"]


@pytest.mark.parametrize(("own", "lang", "answer"), [("నో ప్లీస్ డూ కాల్", "en", "no, please do call"), ("నహీ కాల్ కీజియే", "hi", "नहीं नहीं, कॉल कीजिए"), ("ఇల్ల కాల్ మాడి", "kn", "ಇಲ್ಲ ಇಲ್ಲ, ಕಾಲ್ ಮಾಡಿ")])
@pytest.mark.parametrize("turns", [6, 1])
@arun
async def test_no_please_do_call_after_the_question_is_understood_in_every_language(own: str, lang: str, answer: str, turns: int) -> None:
    rules = Rules(Phone(turns=turns))   # (also when the first turns, in which it listens for the language, are over)
    await rules.turn("నో కాల్స్ ఇట్", heard("en", "please do not call me again", 0.77), 0.0)
    assert rules.llm.awaiting_confirm
    assert await rules.turn(own, heard(lang, answer), 0.2) == "MODEL", "the reply waits for the detector"
    assert rules.events == [] and await rules.phone.at_hang_up() is None


@arun
async def test_one_turn_heard_both_ways() -> None:
    from app.telephony import persona

    for delay in (0.0, 0.2):   # the call's own recogniser heard "please call", the detector "do not call"
        rules = Rules(Phone())
        assert await rules.turn("please call me", heard("en", "please do not call me"), delay) == "MODEL"
        assert rules.events == [] and await rules.phone.at_hang_up() is None
    rules = Rules(Phone())   # the other way round: asked once
    assert await rules.turn("please do not call me", heard("en", "please do call me"), 0.0) == persona.DNC_CONFIRM["te"] and rules.events == []


@pytest.mark.parametrize(("words", "recorded"), [(("please do not call me again", "please call, bye"), None), (("please call me", "do not call me again, bye"), "stop"), (("hello", "bye"), None)])
@arun
async def test_at_goodbye_the_newest_clear_words_count(words: tuple[str, str], recorded: str | None) -> None:
    phone = Phone()
    told: list[str] = []
    s = phone.session

    async def nothing(*a: Any, **kw: Any) -> None: ...

    s._say, s._end_turn, s.on_refusal = nothing, nothing, told.append
    await phone.turn("నో కాల్స్ ఇట్", heard("en", words[0]), 0.05)
    await asyncio.sleep(0.1)
    phone.detected[:] = [Stt(heard("en", words[1]))]
    await listen(phone, words[1] if recorded is None else "బై", heard("en", words[1]))
    await asyncio.sleep(0.01)
    await s._say_goodbye(words[1] if recorded is None else "బై")
    assert told == ([recorded] if recorded else [])
    assert await phone.at_hang_up() is None


@arun
async def test_while_a_person_has_the_call_the_newest_clear_words_count_too() -> None:
    for first, then, recorded in (("please do not call me again", "please do call me", None), ("please do call me", "please do not call me again", "stop")):
        phone = Phone()
        phone.session._taken_over = lambda: True
        for said in (first, then):
            await phone.turn("నో కాల్స్ ఇట్", heard("en", said))
            await phone.session._answer("నో కాల్స్ ఇట్", None)
        assert await phone.at_hang_up() == recorded


@arun
async def test_a_very_slow_result_from_before_please_call_is_dropped_and_one_from_after_it_is_not() -> None:
    phone = Phone()
    await phone.turn("నో కాల్స్ ఇట్", heard("en", "please do not call me again"), 1.2)
    await phone.turn("కాల్ చేయండి", heard("te", "కాల్ చేయండి"))
    await asyncio.sleep(0.4)
    assert await phone.at_hang_up() is None
    phone = Phone()
    await phone.turn("కాల్ చేయండి", heard("te", "కాల్ చేయండి"))
    await phone.turn("నో కాల్స్ ఇట్", heard("en", "please do not call me again"), 0.6)
    assert await phone.at_hang_up() == "stop"
    phone = Phone()   # both in the last breath, and they hung up
    for words in ("please do call", "please do call, no, please do not call me again"):
        await listen(phone, "నో", heard("en", words))
    assert await phone.at_hang_up() == "unsure"
    phone = Phone()   # and "please call" itself so late that only the hang-up reads it
    await phone.turn("నో కాల్స్ ఇట్", heard("en", "please do not call me again"), 0.0)
    await phone.turn("నో ప్లీస్", heard("en", "no, please do call"), 0.6)
    assert await phone.at_hang_up() is None


@pytest.mark.parametrize(("lines", "recorded"), [(("please do not call me again",), True), (("please do not call me again", "no, please do call"), False), (("please do call", "please do not call me again"), True)])
@arun
async def test_a_whole_call_records_the_newest_clear_words(lines: tuple[str, ...], recorded: bool) -> None:
    from dataclasses import replace

    from app.conversation.fakes import FakeLlm, FakeStt
    from tests.test_dv_browser_voice import until
    from tests.test_ph_call import Call, parts_for

    said = list(lines)

    class Hears(FakeStt):
        """The detector answers a little after the reply has begun; the call's own recogniser never understands."""

        async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
            async for ev in super().events(frames):
                if ev.kind == "final":
                    await asyncio.sleep(0.2)
                    yield heard("en", said.pop(0))
                else:
                    yield ev

    call = await Call(replace(parts_for("what time do you open?"), language_ear=lambda home: LanguageEar(lambda: Hears(), ("te", "en"), home, turns=6, open_after_s=0.0)),
                      outcome_llm=FakeLlm((json.dumps({"summary": "They spoke about calls.", "outcome": "negative", "category": "do_not_call"}),)), model="m").start()   # (the summary would always say it)
    await call.after_opening()
    for n in range(len(lines)):
        await call.say()
        await until(lambda n=n: sum(t["who"] == "caller" for t in call.line.transcript) > n and not call.line.playing(), 8)  # type: ignore[misc]
        await asyncio.sleep(0.4)
    assert said == [], "every turn was heard"
    if not call.line.over:
        await call.sim.hang_up()
    assert (await call.result()).do_not_call is recorded


@arun
async def test_an_unsure_do_not_call_me_is_asked_about_and_not_dropped() -> None:
    from app.telephony import persona

    rules = Rules(Phone())
    assert await rules.turn("నో కాల్స్ ఇట్", heard("en", "please do not call me again", 0.77), 0.0) == persona.DNC_CONFIRM["te"]
    assert rules.llm.awaiting_confirm and rules.events == []


@arun
async def test_a_do_not_call_me_survives_a_switch_and_a_refused_second_piece() -> None:
    phone = Phone()   # the old letters rule switches while the detector is still at work
    await phone.turn("నో కాల్స్ ఇట్", heard("en", "please do not call me again"), 0.1)
    await phone.turn("హిందీలో మాట్లాడండి", heard("te", TE), 0.1)
    assert phone.session.language == "hi"
    await asyncio.sleep(0.15)
    assert await phone.at_hang_up() == "stop"
    phone = Phone()   # a late switch, and the detector is slower than the reply can wait
    await phone.turn(KN_AS_TE, heard("kn", KN))
    phone.ear._wait_s = 0.01
    await phone.turn(KN_AS_TE, heard("kn", KN2), 0.05)
    await asyncio.sleep(0.1)
    assert await phone.turn("నో కాల్స్ ఇట్", heard("en", "please do not call me again"), 0.2) == "kn"
    assert phone.session.also_heard() == () and await phone.at_hang_up() == "stop"
    phone = Phone()   # a turn in two pieces, the second connection refused
    await listen(phone, "నో కాల్స్", heard("en", "please do not call me again"))
    await asyncio.sleep(0.01)
    phone.detected.append(Stt(None, boom=True))
    phone.own.event, phone.own.got = SttEvent("final", "ఇట్"), 0
    async for ev in phone.session.conv.stt.events(mic()):
        if ev.kind == "final":
            break
    await asyncio.sleep(0.01)
    await phone.session._follow_language("నో కాల్స్ ఇట్")
    assert phone.session.also_heard() == ("please do not call me again",)


@arun
async def test_the_time_the_second_recogniser_takes_to_close_is_not_charged() -> None:
    from dataclasses import replace

    from tests.test_dv_browser_voice import until
    from tests.test_ph_call import Call, parts_for

    class Slow(LanguageEar):
        async def close(self) -> None:
            await asyncio.sleep(1.5)
            await super().close()

    call = await Call(replace(parts_for(), language_ear=lambda home: Slow(lambda: Stt(None), ALL, home, turns=6))).start()
    clock = asyncio.get_running_loop().time
    began = clock()
    await call.after_opening()
    await call.sim.hang_up()
    await until(lambda: bool(call.line.over), 5)
    ended = clock()
    await call.result()
    assert clock() - ended > 1.4
    seconds = call.store.finished[0][2]
    assert seconds < ended - began + 0.5, "the call's own seconds only"


@arun
async def test_words_said_just_before_hanging_up_are_still_read_and_nothing_is_left_running() -> None:
    phone = Phone()
    await listen(phone, "నో కాల్స్ ఇట్", heard("en", "please do not call me again"), 0.1)
    assert await phone.at_hang_up() == "stop"
    await listen(phone, KN_AS_TE, heard("kn", KN), 30)
    await phone.ear.close()
    await asyncio.sleep(0)
    assert not phone.ear._tasks


@arun
async def test_what_was_said_in_a_turn_after_a_late_switch_is_not_lost() -> None:
    phone = Phone()
    await phone.turn(KN_AS_TE, heard("kn", KN))
    phone.ear._wait_s = 0.01
    assert await phone.turn(KN_AS_TE, heard("kn", KN2), delay=0.1) == "te", "too late for this reply"
    await asyncio.sleep(0.15)
    phone.ear._wait_s = 0.3
    assert await phone.turn("నో కాల్స్", heard("kn", "ಮತ್ತೆ ಕಾಲ್ ಮಾಡಬೇಡಿ ನನಗೆ"), delay=0.05) == "kn"
    assert "ಮಾಡಬೇಡಿ" in str(phone.session._heard_text) and any("కాల్స్" in t for t in phone.session.also_heard())


@arun
async def test_two_calls_at_once_do_not_share_anything() -> None:
    one, two = Phone(), Phone()
    for _ in range(2):
        await asyncio.gather(one.turn(TE, heard("te", TE)), two.turn(KN_AS_TE, heard("kn", KN)))
    assert (one.session.language, two.session.language) == ("te", "kn")


# ---- the provider and the settings -----------------------------------------------------------------------------------------------------------

@arun
async def test_the_provider_reads_the_detected_language_and_its_confidence(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[str] = []
    final = {"event": "transcript.final", "text": KN, "language": "kn-IN", "language_confidence": "0.91"}

    class Ws:
        async def __aenter__(self) -> Any:
            return self

        async def __aexit__(self, *exc: Any) -> None: ...

        async def send(self, raw: str) -> None:
            sent.append(raw)

        async def __aiter__(self) -> AsyncIterator[str]:
            await asyncio.sleep(0.01)
            yield json.dumps(final)

    def connect(url: str, **kw: Any) -> Any:
        sent.append(url)
        return Ws()

    monkeypatch.setattr("websockets.connect", connect)
    out = [ev async for ev in providers.SarvamRealtimeStt("k", language="auto").events(mic())]
    assert out == [SttEvent("final", KN, "kn", 0.91)] and "language_code=auto" in sent[0]
    del final["language"], final["language_confidence"]
    assert [ev async for ev in providers.SarvamRealtimeStt("k", language="te").events(mic())] == [SttEvent("final", KN)]


@arun
async def test_the_detector_is_told_when_the_turn_is_over(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[str] = []
    told = asyncio.Event()

    class Ws:
        async def __aenter__(self) -> Any:
            return self

        async def __aexit__(self, *exc: Any) -> None: ...

        async def send(self, raw: str) -> None:
            sent.append(json.loads(raw)["event"])
            if sent[-1] == "end":
                told.set()

        async def __aiter__(self) -> AsyncIterator[str]:
            await asyncio.wait_for(told.wait(), 1)
            yield json.dumps({"event": "session.end"})

    async def two() -> AsyncIterator[bytes]:
        yield b"\0" * 640
        yield b"\0" * 640

    monkeypatch.setattr("websockets.connect", lambda url, **kw: Ws())
    assert [ev async for ev in providers.SarvamRealtimeStt("k", language="auto", end=True).events(two())] == []
    assert sent == ["audio_input", "audio_input", "end"]


def test_it_is_off_by_default_and_the_calls_own_recogniser_stays_locked() -> None:
    from app.config import Settings
    from app.telephony.inbound_routes import phone_parts
    from tests.test_outbound_frame import voice

    assert Settings.model_fields["telephony_language_listen_turns"].default == 0
    off, _ = phone_parts(voice(), "Padma Silks", "te", "haiku")
    assert off.language_ear is None
    on, _ = phone_parts(voice(), "Padma Silks", "te", "haiku", listen_turns=6, languages=frozenset(ALL))
    assert on.language_ear is not None and on.stt_for("te")._language == "te"  # type: ignore[attr-defined]
    ear = on.language_ear("te")
    assert ear.listening and ear._detector()._language == "auto"


# ---- a whole call ----------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("key", ["1", "2"])
@arun
async def test_a_whole_call_a_kannada_caller_on_the_telugu_line_gets_kannada_at_the_second_answer(key: str) -> None:
    import uuid
    from dataclasses import replace

    from app.conversation.fakes import FakeStt
    from app.telephony import persona
    from app.telephony.call_session import CallPlan
    from tests.test_dv_browser_voice import until
    from tests.test_ph_call import TENANT, Call, parts_for

    class Hears(FakeStt):
        async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
            async for ev in super().events(frames):
                yield heard("kn", KN) if ev.kind == "final" else ev

    asked: list[tuple[str, str]] = []

    class Model:
        async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
            asked.append((system, messages[-1]["content"]))
            yield "ಸರಿ. " if system == "kn" else "సరే అండి. "

    parts = replace(parts_for(llm=Model()), stt_for=lambda lang: FakeStt(KN_AS_TE if lang == "te" else KN), system_for=lambda lang: lang,
                    language_ear=lambda home: LanguageEar(lambda: Hears(), ALL, home, turns=6, open_after_s=0.05))
    call = await Call(parts, CallPlan(call_id=uuid.uuid4(), tenant_id=TENANT, direction="inbound", language="te", business="Sri Textiles", max_call_s=60)).start()
    await call.after_opening()

    def answered(n: int) -> bool:
        return len(asked) >= n and not call.line.playing()

    for n in (1, 2, 3):
        await call.say()
        await until(partial(answered, n), 8)
        await asyncio.sleep(0.4)
    await call.sim.press(key)
    out = await call.result()
    ack = (persona.HANDOVER_ACK if key == "1" else persona.STOP_ACK)["kn"]
    assert ack in [t["text"] for t in call.line.transcript], "the keys answer in the call's new language"
    assert (out.handover, out.do_not_call) == (key == "1", key == "2")
    assert [system for system, _ in asked] == ["te", "kn", "kn"]
    assert [KN in said for _, said in asked] == [False, True, True], "the model reads the switching turn in the caller's own letters"
    assert call.line.languages == {"start": "te", "end": "kn", "switches": [{"from": "te", "to": "kn", "why": "heard_turns"}]}  # type: ignore[attr-defined]


@arun
async def test_the_listening_sounds_are_made_again_in_the_new_language(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.telephony import backchannel, inbound_routes

    made: list[tuple[Any, str]] = []

    async def render(clips: Any, tts: Any, language: str, **kw: Any) -> None:
        made.append((clips, language))

    monkeypatch.setattr(backchannel, "render", render)
    line: Any = SimpleNamespace(backchannel_clips=None)
    make = inbound_routes.listening_sounds_of(line, SimpleNamespace(listening_tts="voice", respectful=True, title=None))  # type: ignore[arg-type]
    for language in ("te", "kn"):
        make(language)
        await asyncio.sleep(0)
    assert [language for _, language in made] == ["te", "kn"]
    assert line.backchannel_clips is made[1][0] is not made[0][0], "the Telugu sounds are gone"


def test_a_practice_call_listens_too_and_closes_the_second_recogniser(monkeypatch: pytest.MonkeyPatch) -> None:
    from dataclasses import replace

    from app.browser_voice import routes as bv_routes
    from tests.fakes import TENANT_A, make_client
    from tests.test_dv_browser_voice import bv_of, fake_parts, token_of

    ears: list[Any] = []

    class Ear(LanguageEar):
        was_closed = False

        async def close(self) -> None:
            self.was_closed = True
            await super().close()

    def ear(home: str) -> LanguageEar:
        one = Ear(lambda: Stt(None), ALL, home, turns=6)
        ears.append(one)
        return one

    async def practice_fake(*a: Any, **kw: Any) -> Any:
        return replace(fake_parts(), language_ear=ear)

    monkeypatch.setattr(bv_routes, "practice_parts", practice_fake)
    client, _ = make_client(browser_voice=bv_of())
    with client.websocket_connect(f"/v1/tenants/{TENANT_A.id}/voice-chat", headers={"origin": "https://staging.stack19.com"}) as ws:
        ws.send_json({"type": "start", "access_token": token_of("a_owner"), "language": "te", "mode": "practice_call"})
        assert ws.receive_json()["type"] == "ready"
    assert len(ears) == 1 and ears[0].was_closed
