"""Named tuned voices (docs/contracts/tuned-voices.md, 1 Dec 2026): a preset is a plain catalogue voice plus delivery numbers. It changes nothing for anybody who did not choose it, applies its numbers on the call's
own path, and is checked on load."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import copy
import json
from typing import Any

import pytest

from app.conversation import style_voice
from app.conversation.fallback import FallbackTts
from app.conversation.voices import (
    DEFAULT_FILE,
    SAMPLES,
    default_config,
    parse_config,
    sample_text_of,
)
from tests.fakes import TENANT_A, auth
from tests.test_nv_picker import world

CFG = default_config()
RAW = json.loads(DEFAULT_FILE.read_text(encoding="utf-8"))
PRESETS = [v for v in CFG.catalogue.values() if v.is_preset]
BASE = f"/v1/tenants/{TENANT_A.id}/ai-assistant"


def approved_raw() -> dict[str, Any]:
    """The same file with every preset approved by ear (what the owner will do one preset at a time): the picker and the badge are tested on this."""
    raw = copy.deepcopy(RAW)
    for entry in raw["catalogue"]:
        if "preset" in entry:
            entry["approved"] = True
    return raw  # type: ignore[no-any-return]


ACFG = parse_config(approved_raw())
# the voices that have delivery numbers tested by ear (the samples of 1 Dec 2026); no others are "tuned"
EXPECTED = {"te-kavitha", "te-bhavani", "te-ramya", "te-sarika", "te-sindhu", "te-divya", "te-deepthi", "te-pavan", "en-janvi", "hi-meera"}


def test_the_ten_presets_are_the_tested_voices_and_nothing_else() -> None:
    assert {v.base_id for v in PRESETS} == EXPECTED and len(PRESETS) == 10
    for v in PRESETS:
        base = CFG.catalogue[v.base_id]
        assert v.id == f"{v.base_id}_call{v.tuned_version}" and v.tuned_version == 1
        assert (v.language, v.gender, v.provider, v.voices, v.name, v.label, v.sounds_like, v.best_for, v.to_confirm, v.tags) == (base.language, base.gender, base.provider, base.voices, base.name, base.label, base.sounds_like, base.best_for, base.to_confirm, base.tags), "the same voice: only the delivery is added"
        assert not v.default and not v.recommended, "never the default and never auto-recommended: a workspace gets one only by choosing it"
        assert not v.approved and not v.listed and not v.tuned, "2 Dec 2026: none of the ten was approved by ear (the owner heard no difference from the plain voice): not listed, still resolvable"
        assert v.delivery and set(v.delivery) <= {"sarvam", "cartesia"}


def test_no_plain_voice_changed_and_none_was_unlisted() -> None:
    plain = {k: v for k, v in CFG.catalogue.items() if not v.is_preset}
    assert len(plain) == 235 and all(v.listed for k, v in plain.items() if k not in ("en-shubh", "ta-arun"))
    defaults = {(v.language, v.gender): v.id for v in plain.values() if v.default}
    assert defaults[("te", "female")] == "te-bhavani" and all(not v.default for v in PRESETS)
    for v in PRESETS:   # a workspace that chose the base voice keeps it
        assert CFG.resolve(v.language, v.base_id, v.gender).id == v.base_id


def test_a_chosen_preset_resolves_and_a_removed_one_falls_back_to_the_default() -> None:
    p = CFG.catalogue["te-bhavani_call1"]
    assert CFG.resolve("te", p.id, "female").id == p.id
    assert CFG.resolve("te", "te-bhavani_call9", "female").id == CFG.default_for("te", "female").id
    assert CFG.resolve("hi", p.id, "female").id == CFG.default_for("hi", "female").id, "a preset of another language is ignored"


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda e: e["preset"].update(of="te-nobody"), "names a plain voice"),
        (lambda e: e["preset"].update(version=2), "'<base id>_call<version>'"),
        (lambda e: e["preset"].update(version=0, of=e["preset"]["of"]), "names a plain voice"),
        (lambda e: e["preset"].update(delivery={}), "non-empty"),
        (lambda e: e["preset"].update(delivery={"google": {"pace": 1.0}}), "delivery engines"),
        (lambda e: e["preset"].update(delivery={"sarvam": {"speed": 1.0}}), "takes"),
        (lambda e: e["preset"].update(delivery={"cartesia": {"speed": 3.0}}), "from 0.6 to 1.5"),
        (lambda e: e["preset"].update(delivery={"cartesia": {"speed": True}}), "must be a number"),
        (lambda e: e["preset"].update(extra=1), "names a plain voice"),
    ],
)
def test_a_mistake_in_a_preset_is_refused_when_the_file_loads(mutate: Any, message: str) -> None:
    raw = copy.deepcopy(RAW)
    entry = next(e for e in raw["catalogue"] if e.get("id") == "te-bhavani_call1")
    mutate(entry)
    with pytest.raises(ValueError, match=message):
        parse_config(raw)


def test_a_preset_of_an_unlisted_voice_is_refused() -> None:
    raw = copy.deepcopy(RAW)
    base = next(e for e in raw["catalogue"] if e.get("id") == "te-bhavani")
    base["listed"] = False
    with pytest.raises(ValueError, match="made from a listed voice"):
        parse_config(raw)


def test_every_preset_number_is_inside_the_documented_range() -> None:
    for v in PRESETS:
        for engine, settings in v.delivery.items():
            for key, value in settings.items():
                low, high = style_voice.RANGES[key]
                assert low <= value <= high, (v.id, engine, key)


class Spy:
    """An engine that remembers the settings it was given."""

    sample_rate = 24000

    def __init__(self) -> None:
        self.style: dict[str, Any] = {}
        self.speed = 1.0

    def set_style(self, settings: dict[str, Any]) -> None:
        self.style = dict(settings)

    def set_pace(self, speed: float) -> None:
        self.speed = speed

    async def stream(self, text: str, language: str) -> Any:
        yield b"\x00\x01" * 4800


def spoken_with(voice_id: str, language: str, style: str | None = None, gender: str = "female") -> list[dict[str, Any]]:
    seen: list[Spy] = []

    def factory(choice: Any, lang: str) -> Spy:
        spy = Spy()
        seen.append(spy)
        return spy

    tts = FallbackTts(CFG, factory, chosen={language: voice_id}, gender=gender, strict=True)  # type: ignore[arg-type]
    tts.style = style

    async def go() -> None:
        tts.begin_turn()
        async for _ in tts.stream("నమస్కారం అండీ", language):
            pass

    asyncio.run(go())
    return [s.style for s in seen]


def test_the_call_speaks_a_preset_with_its_numbers_and_a_plain_voice_without() -> None:
    assert spoken_with("te-kavitha_call1", "te") == [{"pace": 1.1, "pitch": -0.05, "temperature": 0.5}]
    assert spoken_with("te-kavitha", "te") == [{}], "the plain voice is exactly as before"
    assert spoken_with("te-bhavani_call1", "te") == [{"speed": 1.0}]
    assert spoken_with("te-pavan_call1", "te", gender="male") == [{"speed": 0.94}]
    assert spoken_with("te-bhavani", "te") == [{}]


def test_a_speaking_style_overrides_only_the_keys_it_sets() -> None:
    got = spoken_with("te-kavitha_call1", "te", style="respectful")
    assert got == [{"pace": 0.95, "pitch": -0.05, "temperature": 0.45}], "respectful sets pace, pitch and temperature: its numbers win"
    got = spoken_with("te-kavitha_call1", "te", style="quick")
    assert got == [{"pace": 1.15, "pitch": -0.05, "temperature": 0.5}], "quick sets pace and temperature: the preset's pitch stays"
    assert spoken_with("te-kavitha_call1", "te", style="friendly") == [{"pace": 1.1, "pitch": -0.05, "temperature": 0.5}], "friendly is the engine's own sound: the preset's numbers"


def test_the_picker_marks_the_presets_and_filters_them(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.conversation import picker

    monkeypatch.setattr(picker, "default_config", lambda: ACFG)
    client, _repo = world()
    te = next(x for x in client.get(f"{BASE}/voices", headers=auth("a_owner")).json()["languages"] if x["language"] == "te")
    p = next(v for v in te["voices"] if v["id"] == "te-kavitha_call1")
    assert p["tuned"] is True and p["base_voice_id"] == "te-kavitha" and p["tuned_version"] == 1 and p["tuned_note"] == "Settings chosen and tested by Stack19 for phone calls: speech preparation, opening style, address rules. Delivery: pace 1.1, pitch -0.05, temperature 0.5."
    assert p["provider"] == "sarvam" and p["name"] == "Kavitha" and p["sample_url"] == "/v1/voice-samples/te-kavitha_call1.mp3" and p["sample_ready"] is True
    plain = next(v for v in te["voices"] if v["id"] == "te-kavitha")
    assert plain["tuned"] is False and plain["base_voice_id"] is None and plain["tuned_note"] is None
    only = client.get(f"{BASE}/voices?tuned=true", headers=auth("a_owner")).json()
    assert {v["id"] for lang in only["languages"] for v in lang["voices"]} == {v.id for v in PRESETS} and all(v["tuned"] for lang in only["languages"] for v in lang["voices"])
    none = client.get(f"{BASE}/voices?tuned=false", headers=auth("a_owner")).json()
    assert not [v for lang in none["languages"] for v in lang["voices"] if v["tuned"]]


def test_the_samples_use_the_same_fixed_sentence_and_exist() -> None:
    for v in PRESETS:
        assert (SAMPLES / f"{v.id}.mp3").is_file() and v.sample_ready
        assert sample_text_of(v) == sample_text_of(CFG.catalogue[v.base_id])


def test_the_words_never_claim_the_voice_is_ours() -> None:
    from app.conversation import picker

    for v in (x for x in ACFG.catalogue.values() if x.is_preset):
        note = (picker.tuned_note(v) or "").lower()
        assert "stack19" in note and not any(w in note for w in ("our voice", "own voice", "exclusive", "trained", "custom"))
    # only a number that differs from the provider's own is named: a Cartesia voice at speed 1.0 claims no custom pace
    assert picker.tuned_note(ACFG.catalogue["te-bhavani_call1"]) == picker.TUNED_NOTE
    assert picker.tuned_note(ACFG.catalogue["te-pavan_call1"]) == picker.TUNED_NOTE + " Delivery: speed 0.94."
    assert picker.tuned_note(ACFG.catalogue["te-kavitha"]) is None
    assert picker.tuned_note(CFG.catalogue["te-pavan_call1"]) is None, "an unapproved preset claims nothing"


# ---------------------------------------------------------------------------------------------------------------------------------- 2 Dec 2026: approved by ear and the owner's names are DATA
def test_no_preset_of_the_file_is_listed_or_tuned_until_the_data_says_it_was_approved() -> None:
    assert PRESETS and all(not v.approved and not v.listed and not v.tuned for v in PRESETS)
    assert all(e.get("approved") is False for e in RAW["catalogue"] if "preset" in e), "the file says it, explicitly, for every preset"
    client, _repo = world()
    listed = {v["id"] for lang in client.get(f"{BASE}/voices", headers=auth("a_owner")).json()["languages"] for v in lang["voices"]}
    assert not {v.id for v in PRESETS} & listed, "a hidden preset is not offered"
    assert not [1 for lang in client.get(f"{BASE}/voices?tuned=true", headers=auth("a_owner")).json()["languages"] for _ in lang["voices"]]


def test_a_workspace_that_chose_a_hidden_preset_still_gets_its_voice_and_its_numbers() -> None:
    assert CFG.resolve("te", "te-pavan_call1", "male").id == "te-pavan_call1"
    assert spoken_with("te-pavan_call1", "te", gender="male") == [{"speed": 0.94}]


def test_the_owners_name_of_a_tuned_voice_is_data_and_only_an_approved_preset_is_shown() -> None:
    raw = approved_raw()
    entry = next(e for e in raw["catalogue"] if e["id"] == "te-bhavani_call1")
    entry["name"] = "Anjali"
    cfg = parse_config(raw)
    voice = cfg.catalogue["te-bhavani_call1"]
    assert voice.name == "Anjali" and voice.tuned and voice.listed and voice.base_id == "te-bhavani" and voice.provider == "cartesia"
    assert cfg.catalogue["te-bhavani"].name == "Bhavani", "the plain voice keeps its own name"
    entry["approved"] = "yes"
    with pytest.raises(ValueError, match="approved"):
        parse_config(raw)
    entry["approved"] = True
    entry["note"] = "x"
    with pytest.raises(ValueError, match="only id, name, label, approved and preset"):
        parse_config(raw)
