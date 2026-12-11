"""The voices of the website samples (voices.json `house`; docs/contracts/voice-styles-ui.md section 6): a voice offered in another language, two variants, the numbers each was tuned with, and a Hear it preview for every voice
of the list. Fake engines only: nothing is rendered, nothing is paid."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

import pytest

from app.conversation import voice_options as vo
from app.conversation.fallback import FallbackTts
from app.conversation.voices import DEFAULT_FILE, catalogue_for, default_config, parse_config
from tests.fakes import auth
from tests.test_voice_options import BASE, Engine, post, world
from tests.test_voice_style_presets import styled_world

CFG = default_config()
CROSS = {"te-esha": "hi-esha", "te-anuj": "hi-anuj", "te-atharv": "hi-atharv", "te-dev": "hi-dev", "te-rehan": "hi-rehan"}
VARIANTS = {"kn-chaitra_high": "kn-chaitra", "kn-prakash_steady": "kn-prakash"}


def test_the_house_voices_are_the_approved_ones_and_none_is_part_of_the_ordinary_list() -> None:
    assert set(CFG.house) == set(CROSS) | set(VARIANTS) and not set(CFG.house) & set(CFG.catalogue)
    for vid, of in {**CROSS, **VARIANTS}.items():
        voice, base = CFG.house[vid], CFG.catalogue[of]
        assert voice.language == vid[:2] and voice.gender == base.gender and voice.house and not voice.listed and not voice.default
        assert voice.voices.primary == base.voices.primary, "the same voice of the same engine"
        usual = CFG.default_for(voice.language, voice.gender)
        spoken = (usual.voices.primary, usual.voices.fallback)
        assert voice.voices.fallback == base.voices.fallback if vid in VARIANTS else voice.voices.fallback.voice in {v.voice for v in spoken}, "a fallback that speaks the language, of the same gender"
        assert voice.voices.fallback.engine != voice.voices.primary.engine and voice.voices.fallback.gender == voice.gender
    assert CFG.house["kn-chaitra_high"].delivery == {"sarvam": {"pitch": 0.12}} and CFG.house["kn-prakash_steady"].delivery == {"cartesia": {"speed": 0.95}}


def test_each_voice_of_the_samples_has_the_numbers_it_was_tuned_with() -> None:
    t = CFG.tuned
    assert t["te-divya"]["cartesia"] == {"speed": 1.0} and t["te-ramya"]["cartesia"] == {"speed": 0.97} and t["kn-prakash"]["cartesia"] == {"speed": 1.0}
    assert t["kn-prakash_steady"]["cartesia"] == {"speed": 0.95}
    assert t["kn-chaitra"]["sarvam"] == {"temperature": 0.3, "loudness": 0.85} and t["kn-chaitra_high"]["sarvam"] == {"temperature": 0.3, "loudness": 0.85, "pitch": 0.12}
    assert t["kn-chetan"]["sarvam"] == {"temperature": 0.25, "loudness": 0.65} and t["kn-chetan"]["trim_db"] == -2.3, "the quieter man stays quieter after the one level every voice gets"
    assert all(vid in CFG.catalogue or vid in CFG.house for vid in t) and set(CFG.house) <= set(t)


@pytest.mark.parametrize("bad", [
    {"voices": [{"id": "te-ramya", "of": "hi-anuj"}]},                     # an id that is taken
    {"voices": [{"id": "te-nobody", "of": "hi-nobody"}]},                  # a base that does not exist
    {"voices": [{"id": "xx-anuj", "of": "hi-anuj"}]},                      # not a call language
    {"voices": [{"id": "te-anuj2", "of": "hi-anuj", "listed": True}]},     # a key it may not set
    {"tuned": {"te-nobody": {"cartesia": {"speed": 1.0}}}},
    {"tuned": {"te-ramya": {"cartesia": {"speed": 9}}}},                   # out of the engine's range
    {"tuned": {"te-ramya": {"cartesia": {"speed": 1.0}, "trim_db": 40}}},
])
def test_a_wrong_house_section_is_refused_when_the_file_is_loaded(bad: dict[str, Any]) -> None:
    data = json.loads(DEFAULT_FILE.read_text(encoding="utf-8"))
    data["house"] = bad
    with pytest.raises(ValueError, match="voices"):
        parse_config(data)


def listed(client: Any, language: str) -> dict[str, dict[str, Any]]:
    got = client.get(f"{BASE}/voices", headers=auth("a_owner")).json()
    return {v["id"]: v for lang in got["languages"] if lang["language"] == language for v in lang["voices"]}


def test_the_list_has_them_only_while_the_switch_is_on() -> None:
    on, *_ = styled_world()
    te, kn = listed(on, "te"), listed(on, "kn")
    assert set(CROSS) <= set(te) and set(VARIANTS) <= set(kn)
    assert te["te-esha"]["sample_voice"] is True and te["te-esha"]["gender"] == "female" and te["te-esha"]["name"] == "Esha" and te["te-esha"]["controls"] is not None
    assert te["te-divya"]["sample_voice"] is True and te["te-kavitha"]["sample_voice"] is False and kn["kn-chaitra_high"]["name"] == "Chaitra (higher)"
    off, *_ = world()
    te_off, kn_off = listed(off, "te"), listed(off, "kn")
    assert not set(CROSS) & set(te_off) and not set(VARIANTS) & set(kn_off) and te_off["te-divya"]["sample_voice"] is None
    assert len(te) == len(te_off) + len(CROSS) and len(kn) == len(kn_off) + len(VARIANTS)


def test_a_house_voice_can_be_chosen_only_while_the_switch_is_on_and_stays_the_voice_of_a_workspace_that_chose_it() -> None:
    off, *_ = world()
    r = off.put(f"{BASE}/voices", json={"language": "te", "voice_id": "te-esha"}, headers=auth("a_owner"))
    assert r.status_code == 422
    on, repo, *_ = styled_world()
    r = on.put(f"{BASE}/voices", json={"language": "te", "voice_id": "te-esha"}, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    row = next(x for x in r.json()["languages"] if x["language"] == "te")
    assert row["chosen_id"] == "te-esha" and row["active_id"] == "te-esha"
    on.app.state.runtime.call_voice.options.styles = False   # the switch goes off again
    te = listed(on, "te")
    assert te["te-esha"]["chosen"] is True and "te-anuj" not in te
    assert CFG.resolve("te", "te-esha", "female").id == "te-esha", "a call still speaks with it"
    assert CFG.resolve("te", "te-esha", "male").id != "te-esha", "and never against the workspace's voice gender"


def test_hear_it_works_for_a_house_voice_with_the_switch_on_and_not_without() -> None:
    off, *_ = world()
    assert post(off, voice_id="te-anuj").status_code == 422
    on, _repo, log, _ = styled_world()
    r = post(on, voice_id="te-anuj", voice_style="flat")
    assert r.status_code == 200, r.text
    assert r.json()["voice_id"] == "te-anuj" and any(x["voice"] == CFG.catalogue["hi-anuj"].voices.primary.voice for x in log), "the Hindi voice speaks the Telugu lines"


def test_flat_uses_the_voices_own_numbers_and_another_style_does_not() -> None:
    def said(voice: str, style: str | None) -> dict[str, Any]:
        log: list[dict[str, Any]] = []
        picked = CFG.get(voice)
        assert picked is not None
        tts = FallbackTts(catalogue_for(True), lambda choice, language: Engine(log, choice.voice), chosen={picked.language: voice}, gender=picked.gender, strict=True)
        tts.options = {picked.language: (voice, vo.Options(voice_style=style))}

        async def go() -> None:
            async for _ in tts.stream("hello there", picked.language):
                pass

        asyncio.run(go())
        return dict(log[-1]["style"])

    assert said("te-divya", "flat")["speed"] == 1.0 and said("te-ramya", "flat")["speed"] == 0.97 and said("te-esha", "flat")["speed"] == 0.97
    chetan = said("kn-chetan", "flat")
    assert chetan["temperature"] == 0.25 and chetan["loudness"] == 0.65
    assert said("kn-chaitra_high", "flat")["pitch"] == 0.12 and said("kn-chaitra_high", None)["pitch"] == 0.12, "the variant is itself with no style too"
    assert said("kn-prakash_steady", "flat")["speed"] == 0.95
    assert said("te-divya", "energetic")["speed"] == 1.15, "another style is the style's own numbers"


def test_the_quieter_voice_is_levelled_a_little_lower_in_flat_only() -> None:
    def db(style: str) -> float:
        tts = FallbackTts(catalogue_for(True), lambda choice, language: Engine([], choice.voice), chosen={"kn": "kn-chetan"}, gender="male", strict=True)
        tts.options = {"kn": ("kn-chetan", vo.Options(voice_style=style, loudness="loud"))}
        return tts._loudness_db("kn")

    assert db("flat") == pytest.approx(4.0 - 2.3) and db("calm") == pytest.approx(4.0)


def heard(voice: str, options: vo.Options | None, *, on: bool = True) -> tuple[dict[str, Any], float]:
    """(what the engine is told, the level gain) for a workspace that picked `voice` on the list, with or without saved settings."""
    log: list[dict[str, Any]] = []
    config = catalogue_for(on)
    picked = config.get(voice)
    assert picked is not None
    tts = FallbackTts(config, lambda choice, language: Engine(log, choice.voice), chosen={picked.language: voice}, gender=picked.gender, strict=True)
    if options is not None:
        tts.options = {picked.language: (voice, options)}

    async def go() -> None:
        async for _ in tts.stream("hello there", picked.language):
            pass

    asyncio.run(go())
    return dict(log[-1]["style"]), tts._loudness_db(picked.language)  # noqa: SLF001


def test_a_sample_voice_with_no_saved_style_speaks_as_its_sample() -> None:
    for voice in ("te-divya", "te-ramya", "kn-chetan", "kn-prakash_steady"):
        assert heard(voice, None) == heard(voice, vo.Options(voice_style="flat")), voice
    assert heard("te-ramya", None)[0]["speed"] == 0.97 and "emotion" not in heard("te-ramya", None)[0]
    assert heard("kn-chetan", None)[1] == pytest.approx(-2.3) and heard("kn-chetan", vo.Options(loudness="loud"))[1] == pytest.approx(4.0 - 2.3), "settings saved without a style still get Flat"
    assert heard("te-ramya", vo.Options(speed=1.1))[0] == {k: v for k, v in heard("te-ramya", None)[0].items() if k != "speed"}, "a number the person set still wins"


def test_a_saved_style_wins_and_nothing_changes_for_other_voices_or_with_the_switch_off() -> None:
    assert heard("te-divya", vo.Options(voice_style="energetic"))[0]["speed"] == 1.15
    assert not CFG.is_sample_voice("te-divya") and catalogue_for(True).is_sample_voice("te-divya")
    other = next(v.id for v in CFG.catalogue.values() if v.listed and v.id not in CFG.tuned and v.language == "te")
    assert heard(other, None) == heard(other, None, on=False)
    assert heard("kn-chetan", None, on=False)[1] == 0.0 and heard("te-ramya", None, on=False)[0] != heard("te-ramya", None)[0]


SCRIPTS = {"te": (0x0C00, 0x0C7F), "hi": (0x0900, 0x097F), "kn": (0x0C80, 0x0CFF), "ta": (0x0B80, 0x0BFF), "ml": (0x0D00, 0x0D7F), "en": (0x0041, 0x007A)}


def test_every_voice_of_the_list_has_a_hear_it_preview_in_its_own_language() -> None:
    client, *_ = styled_world()
    service = client.app.state.runtime.call_voice.options
    voices = [v for v in CFG.catalogue.values() if v.listed] + list(CFG.house.values())
    assert {v.language for v in voices} == set(SCRIPTS)

    async def go() -> None:
        for voice in voices:
            done = await service.render(uuid.uuid4(), voice, vo.Options(voice_style="flat"), "friendly", "Hello.", gender=voice.gender)
            assert done.wav[:4] == b"RIFF" and done.voice_id == voice.id, voice.id
            low, high = SCRIPTS[voice.language]
            reply = [x["text"] for x in done.script if x.get("part") == "reply_visit"][0]
            assert any(low <= ord(c) <= high for c in reply), (voice.id, voice.language)

    asyncio.run(go())


def test_without_the_switch_the_sample_lines_of_tamil_and_malayalam_are_as_before() -> None:
    assert vo.script_for("ta", "friendly", "auto", "x")[2].text == vo.script_for("en", "friendly", "auto", "x")[2].text
    assert vo.script_for("ta", "friendly", "auto", "x", more=True)[2].text != vo.script_for("en", "friendly", "auto", "x", more=True)[2].text
    assert vo.script_for("te", "friendly", "auto", "x", more=True) == vo.script_for("te", "friendly", "auto", "x")


def test_with_the_switch_on_the_telugu_mans_default_is_pavan_and_a_saved_choice_is_untouched() -> None:
    on_list, off_list = catalogue_for(True), catalogue_for(False)
    assert off_list.default_for("te", "male").id == "te-tarun" and on_list.default_for("te", "male").id == "te-pavan"
    assert on_list.resolve("te", None, "male").id == "te-pavan" and on_list.resolve("te", "te-tarun", "male").id == "te-tarun", "a business that saved Tarun keeps Tarun"
    assert on_list.default_for("te", "female") == off_list.default_for("te", "female"), "no other default moves"
    assert {(c.language, c.gender): c.id for c in on_list.catalogue.values() if c.default and (c.language, c.gender) != ("te", "male")} == {(c.language, c.gender): c.id for c in off_list.catalogue.values() if c.default and (c.language, c.gender) != ("te", "male")}
    assert on_list.house == off_list.house and set(on_list.catalogue) == set(off_list.catalogue)

    def male_te(client: Any) -> dict[str, Any]:
        r = client.put(f"{BASE}/voices", json={"gender": "male"}, headers=auth("a_owner"))
        assert r.status_code == 200, r.text
        return next(x for x in r.json()["languages"] if x["language"] == "te")

    on, *_ = styled_world()
    row = male_te(on)
    assert row["default_id"] == "te-pavan" and row["active_id"] == "te-pavan" and row["chosen_id"] is None
    off, *_ = world()
    assert male_te(off)["active_id"] == "te-tarun"


@pytest.mark.parametrize("bad", [["te-nobody"], ["te-pavan", "te-vikram"], ["te-pavan_call1"]])
def test_a_wrong_default_is_refused_when_the_file_is_loaded(bad: list[str]) -> None:
    data = json.loads(DEFAULT_FILE.read_text(encoding="utf-8"))
    data["house"]["defaults"] = bad
    with pytest.raises(ValueError, match="voices"):
        parse_config(data)


def test_the_house_voices_are_accepted_wherever_a_voice_is_chosen_only_while_the_switch_is_on() -> None:
    from types import SimpleNamespace

    from app.conversation.picker import voice_by_id

    def runtime(on: bool) -> Any:
        return SimpleNamespace(call_voice=SimpleNamespace(options=SimpleNamespace(styles=on)))

    for voice in ("te-esha", "kn-prakash_steady"):
        assert voice_by_id(runtime(True), voice) is not None and voice_by_id(runtime(False), voice) is None, voice
    assert voice_by_id(runtime(False), "te-ramya") is not None and voice_by_id(runtime(True), "te-nobody") is None


def test_the_voice_sample_route_plays_a_house_voice_only_while_the_switch_is_on() -> None:
    for on, status in ((True, 200), (False, 422)):
        client, *_ = styled_world() if on else world()
        got = client.get(f"{BASE}/voice-sample?language=te&voice_id=te-esha", headers=auth("a_owner"))
        assert got.status_code == status, (on, got.status_code, got.text)
