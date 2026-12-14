"""14 Dec 2026 (owner): the live talk's filler is chosen by the situation (a request to do something, a question, or neither), one a reply, never the same line twice in a row, and it plays only when the answer is
one second late: at 900 ms nothing, at 1,000 ms the line. The phone is not changed: it never says a situation line and keeps its own 2.2 s. Against the real loop with fakes."""

# ruff: noqa: E501

from __future__ import annotations

from app.browser_voice.limits import Limits
from app.config import Settings
from app.conversation import fillers
from app.conversation.fakes import FakeLlm, FakePlayout, FakeTts, ScriptedStt
from app.conversation.fillers import ACK, GROUP_LINES, LOOK, FillerBank, group_lines, situation
from app.conversation.parts import Session
from app.conversation.pipeline import Conversation
from app.telephony.call_session import CALL_FILLER_AFTER_MS
from tests.test_dv_browser_voice import arun

CLIP = {"neutral": b"\x01\x00" * 500, "ack1": b"\x02\x00" * 501, "ack2": b"\x03\x00" * 502, "look1": b"\x04\x00" * 503, "look2": b"\x05\x00" * 504}
TAGS = {"ack1": ACK, "ack2": ACK, "look1": LOOK, "look2": LOOK}


def bank_with_groups(seed: int = 1) -> FillerBank:
    bank = FillerBank(seed=seed)
    bank._audio[("en", "v")] = dict(CLIP)   # noqa: SLF001
    bank._groups[("en", "v")] = dict(TAGS)   # noqa: SLF001
    return bank


def conv(bank: FillerBank, *, first_token: float, after_ms: int, by_situation: bool = True) -> tuple[Conversation, FakePlayout]:
    playout = FakePlayout(rate=16000)
    c = Conversation(stt=ScriptedStt([]), llm=FakeLlm(("Here you go. ",), first_token_delay=first_token), tts=FakeTts(first_audio_delay=0.0, chunks=2, chunk_ms=50), playout=playout, session=Session(system="", language="en"),
                     models={"fast": "f", "strong": "s"}, fillers=bank, voice="v", filler_after_ms=after_ms, filler_on_casual=False, router=lambda text, tools, turn: "strong")
    c.filler_by_situation = by_situation
    return c, playout


def said_sizes(playout: FakePlayout) -> list[int]:
    sizes = {len(v) for v in CLIP.values()}
    return [n for _, n in playout.writes if n in sizes]


# ---- the situation is read from what the owner said ---------------------------------------------------------------------------------------------
def test_a_request_to_do_something_is_an_ack_and_a_question_is_a_look() -> None:
    assert situation("book the visit for Saturday at 2:30") == ACK == situation("can you send the offer to Ravi")
    assert situation("how many enquiries came today?") == LOOK == situation("what is pending")
    assert situation("thanks, that is all") is None and situation("hello how are you") is None
    assert situation("who called yesterday?") == LOOK and situation("నిన్న ఎవరు call చేశారు?") == LOOK, "a question that names an action is still a question"
    assert situation("మీరు ఎలా ఉన్నారు?") is None and situation("आप कैसे हैं?") is None and situation("ಹೇಗಿದ್ದೀರಿ?") is None, "small talk gets no look-up line"
    assert situation("ఆ visit book చేయండి") == ACK and situation("ఈ రోజు ఎన్ని leads వచ్చాయి") == LOOK
    assert situation("इस ग्राहक को ऑफ़र भेजो") == ACK and situation("आज कितने लीड आए") == LOOK
    assert situation("ಈ ಗ್ರಾಹಕರಿಗೆ ಸಂದೇಶ ಕಳುಹಿಸಿ") == ACK and situation("ಇವತ್ತು ಎಷ್ಟು ಬಂದಿವೆ") == LOOK


def test_the_lines_exist_for_te_hi_kn_en_with_three_variants_each_and_none_claims_to_be_done() -> None:
    assert set(GROUP_LINES) == {"te", "hi", "kn", "en"}
    for language in GROUP_LINES:
        for group in (ACK, LOOK):
            lines = group_lines(language, group)
            assert len(lines) == 3 and len(set(lines)) == 3 and all(len(t) <= 40 for t in lines), (language, group)
    assert group_lines("ta", ACK) == () and group_lines("ml", LOOK) == (), "the other languages keep their old lines"
    done_words = ("అయిపోయింది", "हो गया", "ಆಯ್ತು ಆಯ್ತು", "done", "booked", "sent")
    assert not any(w in t.lower() for g in GROUP_LINES.values() for ts in g.values() for t in ts for w in done_words), "a filler plays before the work is done: it never says it is"
    assert not any(w in t for t in (x for g in GROUP_LINES["hi"].values() for x in g) for w in ("करता हूँ", "करती हूँ", "देखता हूँ", "देखती हूँ")), "no gendered verb in Hindi"


# ---- the bank --------------------------------------------------------------------------------------------------------------------------------
def test_a_group_picks_only_its_own_lines_rotating_and_never_the_same_twice() -> None:
    bank = bank_with_groups(seed=3)
    acks = [bank.pick("en", "v", None, ACK)[0] for _ in range(100)]   # type: ignore[index]
    assert set(acks) == {"ack1", "ack2"} and all(a != b for a, b in zip(acks, acks[1:], strict=False))
    looks = {bank.pick("en", "v", None, LOOK)[0] for _ in range(100)}   # type: ignore[index]
    assert looks == {"look1", "look2"}


def test_no_group_means_only_the_neutral_lines_so_the_phone_never_says_a_situation_line() -> None:
    bank = bank_with_groups()
    assert {bank.pick("en", "v")[0] for _ in range(50)} == {"neutral"}   # type: ignore[index]
    assert {bank.pick("en", "v", lambda t: True, None)[0] for _ in range(50)} == {"neutral"}   # type: ignore[index]


def test_a_voice_without_situation_clips_falls_back_to_the_neutral_lines() -> None:
    bank = FillerBank(seed=1)
    bank._audio[("en", "v")] = {"neutral": CLIP["neutral"]}   # noqa: SLF001
    assert bank.pick("en", "v", None, ACK)[0] == "neutral"   # type: ignore[index]


def test_the_index_reads_the_group_of_each_line(tmp_path) -> None:  # type: ignore[no-untyped-def]
    import json

    (tmp_path / "a.pcm").write_bytes(b"\x01\x00" * 100)
    (tmp_path / "b.pcm").write_bytes(b"\x02\x00" * 100)
    (tmp_path / "index.json").write_text(json.dumps({"v": {"language": "en", "lines": [{"text": "One moment", "file": "a.pcm"}, {"text": "Sure.", "file": "b.pcm", "group": "ack"}]}}), encoding="utf-8")
    bank = FillerBank.from_disk(tmp_path, seed=1)
    assert bank.pick("en", "v", None, ACK)[0] == "Sure." and bank.pick("en", "v")[0] == "One moment"   # type: ignore[index]


# ---- the loop: late means one second --------------------------------------------------------------------------------------------------------
@arun
async def test_no_filler_when_the_answer_comes_at_900_ms_and_one_at_1000_ms() -> None:
    on_time, playout = conv(bank_with_groups(), first_token=0.9, after_ms=1000)
    tm = await on_time.respond("book the visit for Saturday")
    assert not tm.filler_played and said_sizes(playout) == [], "the answer's first sound came before the second was up"
    late, playout2 = conv(bank_with_groups(), first_token=1.3, after_ms=1000)
    tm2 = await late.respond("book the visit for Saturday")
    assert tm2.filler_played and len(said_sizes(playout2)) == 1, "one second late: the line, once"
    assert tm2.filler_at is not None and tm2.first_audio_at is not None and tm2.filler_at < tm2.first_audio_at, "the filler is before the answer, never after it"


@arun
async def test_a_late_reply_gets_the_line_of_its_situation_once() -> None:
    c, playout = conv(bank_with_groups(), first_token=0.4, after_ms=100)
    await c.respond("book the visit for Saturday")
    await c.respond("how many enquiries came today?")
    await c.respond("thanks, that is all")
    sizes = said_sizes(playout)
    assert len(sizes) == 3 and sizes[0] in (1002, 1004) and sizes[1] in (1006, 1008) and sizes[2] == 1000, "a request -> ack, a question -> look, anything else -> the neutral line"


@arun
async def test_without_the_situation_switch_the_loop_says_only_neutral_lines() -> None:
    c, playout = conv(bank_with_groups(), first_token=0.4, after_ms=100, by_situation=False)
    await c.respond("book the visit for Saturday")
    assert said_sizes(playout) == [1000]


# ---- one number --------------------------------------------------------------------------------------------------------------------------------
def test_the_live_talk_has_one_second_in_all_three_places_and_the_phone_keeps_its_own() -> None:
    assert fillers.BROWSER_FILLER_AFTER_MS == 1000 == Limits().filler_after_ms == Settings(api_env="development").browser_voice_filler_after_ms
    assert CALL_FILLER_AFTER_MS == 2200


def test_the_rendered_situation_clips_are_all_there_with_the_words_of_their_group_and_are_not_silent() -> None:
    """The index lists, per voice, one clip for every line of its language's request and question groups; each file exists and has sound (a render that failed would leave a silent or tiny file)."""
    import array
    import json

    directory = fillers.BANK_DIR
    index = json.loads((directory / "index.json").read_text(encoding="utf-8"))
    seen = 0
    for voice, entry in index.items():
        grouped = {line["text"]: line for line in entry["lines"] if line.get("group")}
        want = {t: g for g in (ACK, LOOK) for t in group_lines(entry["language"], g)}
        if not grouped and not want:
            continue   # a voice of a language that keeps its old lines
        assert {t: line["group"] for t, line in grouped.items()} == want, voice
        for text, line in grouped.items():
            samples = array.array("h")
            raw = (directory / line["file"]).read_bytes()
            samples.frombytes(raw[: len(raw) // 2 * 2])
            assert 0.2 <= len(samples) / 24000 <= 4.0 and max(abs(s) for s in samples) > 1500, (voice, text)
            seen += 1
    assert seen == 210
