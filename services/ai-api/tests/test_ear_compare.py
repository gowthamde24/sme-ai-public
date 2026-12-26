"""scripts/ear_compare.py judges what was heard and plays files as a call does. No key, no network: a fake service and made-up sound."""

# ruff: noqa: E501

from __future__ import annotations

import array
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any

import pytest

from app.conversation.parts import SttEvent
from app.conversation.providers import V3, V4
from tests.test_call_language_ear import arun
from tests.test_call_word_hints import Service

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "ear_compare.py"
spec = importlib.util.spec_from_file_location("ear_compare", SCRIPT)
assert spec is not None and spec.loader is not None
ear: Any = importlib.util.module_from_spec(spec)
sys.modules["ear_compare"] = ear
spec.loader.exec_module(ear)
CASES = json.loads(ear.CASES.read_text(encoding="utf-8"))


def tone(seconds: float, rate: int = 24000) -> bytes:
    return array.array("h", (round(8000 * math.sin(2 * math.pi * 700 * n / rate)) for n in range(int(seconds * rate)))).tobytes()


def test_the_misheard_words_of_the_real_calls_count_as_missed_and_other_spellings_as_heard() -> None:
    assert ear.heard("green", "గ్రీన్ కలర్ సారీస్ ఉన్నాయా") and ear.heard("green", "ఆకుపచ్చ చీర") and ear.heard("green", "Green sarees?")
    for wrong in ("బీన్స్ ఉన్నాయా", "పింగో", "బ్లూ సారీస్"):
        assert not ear.heard("green", wrong)
    assert ear.heard("saree", "సారీస్‌లో ఏముంది") and not ear.heard("saree", "సిఆర్ఎస్ ఉన్నాయా")
    assert ear.heard("eleven", "Monday 11") and not ear.heard("eleven", "Monday level")


def test_a_word_of_the_list_that_nobody_said_is_made_up() -> None:
    words = ("గ్రీన్", "Sarees", "రెడ్", "Dharmavaram")
    assert ear.made_up(words, "గ్రీన్ సారీస్", "బీన్స్ ఉన్నాయా") == ["green", "saree"]
    assert ear.made_up(words, "గ్రీన్ సారీస్", "ఆకుపచ్చ చీరలు") == [], "the same word in another language"
    assert ear.made_up(words, "రెడ్డి గారు", "రెడ్డి గారు") == [] and ear.made_up(words, "రెడ్డి గారు", "వెంకట్ గారు") == []


@pytest.mark.parametrize("case", CASES["sentences"], ids=lambda c: c["id"])
def test_every_sentence_holds_its_key_words_and_the_ones_without_hold_none_of_the_list(case: dict[str, Any]) -> None:
    assert not [k for k in case["keys"] if not ear.heard(k, case["text"])]
    assert not [k for k in case.get("never", ()) if ear.heard(k, case["text"])]
    if case.get("without"):
        words = ear.words_for(CASES["businesses"][case["business"]], case["language"])
        assert not [w for w in words if ear.heard(w, case["text"], whole=True)]


def test_the_sentences_cover_what_was_asked() -> None:
    rows = CASES["sentences"]
    assert len(rows) >= 60 and len({r["id"] for r in rows}) == len(rows) and {r["language"] for r in rows} == {"te", "hi", "kn", "en"}
    assert len({r["business"] for r in rows}) >= 5 and sum(bool(r.get("near")) for r in rows) >= 12 and sum(bool(r.get("without")) for r in rows) >= 12


@pytest.mark.parametrize("condition", ["clean", "light", "strong"])
def test_telephone_sound(condition: str) -> None:
    sound, end_s = ear.telephone(tone(1.0), 24000, condition, "x")
    assert abs(end_s - (ear.LEAD_S + 1.0)) < 0.05 and abs(len(sound) / 16000 - (ear.LEAD_S + 1.0 + ear.TAIL_S)) < 0.05
    assert sound == ear.telephone(tone(1.0), 24000, condition, "x")[0], "the same file every time"
    assert (ear.rms(sound[-3200:]) > 50) == (condition != "clean"), "the noise goes on after the speech, as on a real line"


def test_each_language_has_voices_of_both_engines() -> None:
    for language in ("te", "hi", "kn", "en"):
        for engine in ("sarvam", "cartesia"):
            assert len(ear.voices(language, engine, 2)) == 2, (language, engine)


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    async def speak(*_: Any) -> tuple[bytes, int]:
        return tone(0.3), 24000

    async def soon(*_: Any) -> None: ...

    monkeypatch.setattr(ear, "speak", speak)
    monkeypatch.setattr(ear.Door, "through", soon)
    monkeypatch.setenv("SARVAM_API_KEY", "secret-key")
    assert ear.main(["make", str(tmp_path), "--only", "te-01", "--voices", "1", "--conditions", "light", "--spend"]) == 0
    return tmp_path


def test_nothing_is_sent_without_spend(folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    service = Service()
    monkeypatch.setattr("websockets.connect", service.connect)
    assert ear.main(["run", str(folder)]) == 0
    assert service.urls == [] and "nothing was sent" in capsys.readouterr().out


def test_a_run_plays_every_file_to_the_four_requests(folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    service = Service()
    monkeypatch.setattr("websockets.connect", service.connect)
    monkeypatch.setattr(ear, "endpoint_ms", lambda language: 350)
    assert ear.main(["run", str(folder), "--spend", "--ear", "--at-once", "1", "--json", str(folder / "out.json")]) == 0
    said = capsys.readouterr().out
    asked = {(q["model"], q["language_code"], "prompt" in q, "keyterms" in q) for q in map(service.query, range(len(service.urls)))}
    assert asked == {(V3, "te-IN", False, False), (V3, "te-IN", True, False), (V4, "te-IN", False, False), (V4, "te-IN", False, True), (V4, "auto", False, False), (V4, "auto", False, True)}
    assert "MISSED green, colour, saree" in said and "FAILED" not in said and "secret-key" not in said
    assert len(json.loads((folder / "out.json").read_text())) == 6 * 2


@arun
async def test_a_request_the_spare_had_to_take_over_is_not_counted_as_its_own(monkeypatch: pytest.MonkeyPatch) -> None:
    service = Service("hints")
    monkeypatch.setattr("websockets.connect", service.connect)
    case = {"file": "a.wav", "language": "te", "text": "సారీస్", "keys": ["saree"]}
    got = await ear.listen("k", ear.Door(0.0), case, "v4+words", bytes(32000), 0.5, ("సారీస్",), ())
    assert got.failed == "spare_took_over" and " 1      1 " in ear.table([got], ["v4+words"])[1]


@arun
async def test_a_word_that_nobody_said_is_a_miss(monkeypatch: pytest.MonkeyPatch) -> None:
    class Black:
        def __init__(self, *_: Any, **__: Any) -> None: ...

        async def events(self, frames: Any) -> Any:
            async for _ in frames:
                pass
            yield SttEvent("final", "మెరూన్ బ్లాక్ సారీస్")

    monkeypatch.setattr(ear, "SarvamRealtimeStt", Black)
    case = {"file": "a.wav", **next(r for r in CASES["sentences"] if r["id"] == "te-34")}
    got = await ear.listen("k", ear.Door(0.0), case, "v3", bytes(32000), 0.5, (), ())
    assert got.missed == ["colour", "black (never said)"] and got.keys == 4


def test_a_word_can_be_left_out_of_the_list(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    prompts = []
    for more in ([], ["--drop", "black"]):
        service = Service()
        monkeypatch.setattr("websockets.connect", service.connect)
        assert ear.main(["run", str(folder), "--spend", "--arms", "v3+words", *more]) == 0
        prompts.append(service.query(0)["prompt"].split(", "))
    assert "బ్లాక్" in prompts[0] and [w for w in prompts[0] if w != "బ్లాక్"] == prompts[1]
