"""Options beside each voice and the preview that plays a SHORT SAMPLE OF A CALL with all of them (docs/contracts/voice-options-preview.md, 2 Dec 2026). Fake engines only: nothing is rendered, nothing is paid."""

# ruff: noqa: E501

from __future__ import annotations

import base64
import io
import wave
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.conversation import voice_options as vo
from app.conversation.fallback import FallbackTts
from app.conversation.preview import CallVoicePreview
from app.conversation.voices import default_config
from tests.fakes import TENANT_A, auth, make_client
from tests.test_nv_picker import FakeChoices

CFG = default_config()
BASE = f"/v1/tenants/{TENANT_A.id}/ai-assistant"
PREVIEW = f"{BASE}/voices/options-preview"
BHAVANI = CFG.catalogue["te-bhavani"]     # Cartesia: speed and volume
KAVITHA = CFG.catalogue["te-kavitha"]     # Sarvam: speed, volume, pitch, variation
ENGLISH = CFG.catalogue["en-janvi"]


class Engine:
    """An engine that remembers what it was told (the pace, the style numbers) and every text it was given."""

    sample_rate = 24000

    def __init__(self, log: list[dict[str, Any]], voice: str) -> None:
        self.log, self.voice, self.pace, self.style = log, voice, 1.0, {}  # type: ignore[var-annotated]

    async def prewarm(self) -> None: ...

    def set_pace(self, speed: float) -> None:
        self.pace = speed

    def set_style(self, settings: dict[str, Any]) -> None:
        self.style = dict(settings)

    async def stream(self, text: str, language: str) -> AsyncIterator[bytes]:
        self.log.append({"voice": self.voice, "text": text, "pace": self.pace, "style": dict(self.style)})
        yield b"\x00\x01" * 2400


def world(*, on: bool = True) -> tuple[Any, FakeChoices, list[dict[str, Any]], Any]:
    log: list[dict[str, Any]] = []
    engines: dict[tuple[str, str], Engine] = {}

    def factory(choice: Any, language: str) -> Engine:
        return engines.setdefault((choice.engine, choice.voice), Engine(log, choice.voice))

    repo = FakeChoices()
    from tests.test_tt_talk_training import FakeRepo as TrainingRepo

    training = TrainingRepo()
    service = CallVoicePreview(CFG, factory, today=lambda: "2026-12-02")
    if on:
        service.options = vo.VoiceOptionsPreview(CFG, factory, today=lambda: "2026-12-02")
    client, _ = make_client(workspace=repo, talk_training=training, call_voice=service)
    return client, repo, log, training


def post(client: Any, **body: Any) -> Any:
    return client.post(PREVIEW, json={"language": "te", "voice_id": "te-bhavani", **body}, headers=auth("a_owner"))


# ---------------------------------------------------------------------------------------------------------------------------------- the rules
def test_a_control_a_voice_does_not_have_is_refused_never_ignored_and_numbers_are_rounded_then_checked() -> None:
    assert vo.parse({"speed": 1.07}, BHAVANI).speed == 1.1 and vo.parse({"speed": 1.02}, BHAVANI).speed is None and vo.parse({"volume": 0.96}, BHAVANI).volume is None   # snapped to the nearest button; "Normal" is null
    for name, value in (("pitch", 0.1), ("variation", 0.5)):
        with pytest.raises(vo.OptionError) as err:
            vo.parse({name: value}, BHAVANI)
        assert err.value.code == "option_not_supported" and err.value.fields == [name]
    assert vo.parse({"pitch": 0.1, "variation": 0.5, "speed": 1.2}, KAVITHA).numbers() == {"speed": 1.2, "pitch": 0.15}   # 0.5 is Normal for variation: null
    for bad in ({"speed": 1.4}, {"speed": 0.5}, {"volume": 2.0}, {"speed": True}, {"speed": "warp"}):
        with pytest.raises(vo.OptionError) as err:
            vo.parse(bad, BHAVANI)
        assert err.value.code == "option_out_of_range", bad
    with pytest.raises(vo.OptionError):
        vo.parse({"colour": 1}, BHAVANI)
    with pytest.raises(vo.OptionError):
        vo.parse({"address": "sir"}, ENGLISH)   # only Telugu has the three words
    with pytest.raises(vo.OptionError) as err:
        vo.parse({"style": "angry"}, BHAVANI)
    assert err.value.fields == ["style"]


def test_sir_and_madam_are_savable_choices_since_2_dec_when_the_business_fixes_the_title() -> None:
    for word in ("auto", "andi", "sir", "madam"):
        assert vo.parse({"address": word}, BHAVANI, saving=True).address == word
    assert vo.CALLER_ADDRESS_OF == {"andi": "andi_only", "sir": "sir", "madam": "madam"}


def test_the_controls_of_a_voice_are_what_its_provider_really_has() -> None:
    assert set(vo.controls_for(BHAVANI)) == {"speed", "volume", "address", "style"} and vo.no_controls(BHAVANI) == ["pitch", "variation"]
    assert set(vo.controls_for(KAVITHA)) == {"speed", "volume", "pitch", "variation", "address", "style"} and vo.no_controls(KAVITHA) == []
    assert "address" not in vo.controls_for(ENGLISH)
    speed = vo.controls_for(BHAVANI)["speed"]
    assert (speed["min"], speed["max"], speed["step"], speed["default"]) == (0.75, 1.25, 0.05, 1.0)
    assert [(s["id"], s["value"]) for s in speed["steps"]] == [("slow", 0.85), ("slower", 0.9), ("normal", None), ("faster", 1.1), ("fast", 1.2)]
    assert [(s["id"], s["value"]) for s in vo.controls_for(BHAVANI)["volume"]["steps"]] == [("softer", 0.8), ("normal", None), ("louder", 1.2)]
    assert [(s["id"], s["value"]) for s in vo.controls_for(KAVITHA)["pitch"]["steps"]] == [("lower", -0.15), ("normal", None), ("higher", 0.15)]
    assert [(s["id"], s["value"]) for s in vo.controls_for(KAVITHA)["variation"]["steps"]] == [("calmer", 0.4), ("normal", None), ("livelier", 0.7)]


@pytest.mark.parametrize("language", ["te", "en", "hi", "kn"])
@pytest.mark.parametrize("style", list(vo.STYLES))
def test_the_sample_is_four_assistant_lines_and_two_caller_lines_in_every_language_and_style(language: str, style: str) -> None:
    script = vo.script_for(language, style, "auto", "O" * 70)   # (an opening is about 70 characters)
    assert [(x.who, x.part) for x in script] == [("assistant", "opening"), ("caller", ""), ("assistant", "reply_reaction"), ("caller", ""), ("assistant", "reply_visit"), ("assistant", "closing")]
    assert script[0].text == "O" * 70 and [x.spoken for x in script] == [True, False, True, False, True, True]
    spoken = " ".join(x.text for x in script if x.spoken)
    assert "Monday" in spoken and "two years" in spoken.lower() and "{" not in spoken
    assert 190 <= sum(len(x.text) for x in script if x.spoken) <= 300


def test_the_address_word_changes_the_telugu_lines_and_nothing_else_has_one() -> None:
    words = {a: " ".join(x.text for x in vo.script_for("te", "friendly", a, "O") if x.spoken) for a in ("auto", "andi", "sir", "madam")}
    assert words["auto"] == words["andi"] and "అండీ" in words["andi"] and "సార్" in words["sir"] and "మేడం" in words["madam"]
    assert "సార్" not in words["andi"] and "మేడం" not in words["sir"]
    assert vo.script_for("en", "friendly", "auto", "O") == vo.script_for("en", "friendly", "andi", "O")


def test_every_option_changes_the_preview_id_so_no_change_is_ever_only_one_sound() -> None:
    def pid(voice: Any, **opt: Any) -> str:
        options = vo.parse(opt, voice)
        style = options.style if options.style != "auto" else "friendly"
        return vo.preview_id(voice.id, options, style, vo.script_for(voice.language, style, options.address, "OPENING"))

    base = pid(KAVITHA)
    changed = {pid(KAVITHA, speed=1.1), pid(KAVITHA, volume=1.2), pid(KAVITHA, pitch=0.1), pid(KAVITHA, variation=0.7), pid(KAVITHA, address="madam"), pid(KAVITHA, style="calm_caring"), pid(BHAVANI), pid(CFG.catalogue["te-kavitha"], speed=1.1, volume=1.2)}
    assert base not in changed and len(changed) == 8
    assert pid(KAVITHA, speed=1.1) == pid(KAVITHA, speed=1.12), "rounded to the step, so near-identical settings are the same sound (and free)"


# ---------------------------------------------------------------------------------------------------------------------------------- the engine path: a preview and a call send the same numbers
def spoken_with(voice_id: str, language: str, options: vo.Options, *, style: str | None = None, workspace: float = 1.0, gender: str = "female") -> dict[str, Any]:
    log: list[dict[str, Any]] = []
    engines: dict[Any, Engine] = {}

    def factory(choice: Any, lang: str) -> Engine:
        return engines.setdefault((choice.engine, choice.voice), Engine(log, choice.voice))

    tts = FallbackTts(CFG, factory, chosen={language: voice_id}, gender=gender, strict=True)
    tts.pace, tts.style, tts.options = workspace, style, {language: (voice_id, options)}
    import asyncio

    async def go() -> None:
        tts.begin_turn()
        async for _ in tts.stream("నమస్కారం అండీ", language):
            pass

    asyncio.run(go())
    return log[0]


def test_an_explicit_speed_replaces_the_workspace_speed_and_the_styles_speed_factor_and_volume_is_sent_in_the_engines_own_name() -> None:
    cartesia = spoken_with("te-bhavani", "te", vo.Options(speed=1.1, volume=1.2), style="calm_caring", workspace=0.9)
    assert cartesia["pace"] == 1.1 and cartesia["style"].get("volume") == 1.2 and "speed" not in cartesia["style"], "calm_caring's 0.88 speed factor is not applied on top of the person's own 1.1"
    sarvam = spoken_with("te-kavitha", "te", vo.Options(speed=1.0, volume=1.3, pitch=0.1, variation=0.7), style="quick")
    assert sarvam["pace"] == 1.0 and sarvam["style"] == {"loudness": 1.3, "pitch": 0.1, "temperature": 0.7}
    untouched = spoken_with("te-bhavani", "te", vo.Options(), workspace=0.9)
    assert untouched["pace"] == 0.9, "no option set: the workspace speed, exactly as before"


def test_the_options_of_another_voice_are_never_applied() -> None:
    log = spoken_with("te-ramya", "te", vo.Options(speed=1.2))
    other = FallbackTts(CFG, lambda choice, lang: Engine([], choice.voice), chosen={"te": "te-ramya"}, gender="female", strict=True)
    other.options = {"te": ("te-bhavani", vo.Options(speed=1.2))}
    engine = other._engine(CFG.catalogue["te-ramya"].voices.primary, "te")   # noqa: SLF001
    assert log["pace"] == 1.2 and engine.pace == 1.0   # type: ignore[attr-defined]


def test_a_saved_option_is_read_back_for_a_call_only_while_its_voice_is_the_chosen_one() -> None:
    training = {"voice_options": {"te": {"voice_id": "te-bhavani", "speed": 1.1, "volume": 1.2}}, "caller_address": "andi_only"}
    got = vo.saved_for(training, {"te": "te-bhavani"})
    assert got["te"][0] == "te-bhavani" and got["te"][1].numbers() == {"speed": 1.1, "volume": 1.2} and got["te"][1].address == "andi"
    assert vo.saved_for(training, {"te": "te-ramya"}) == {} and vo.saved_for(training, {}) == {} and vo.saved_for({}, {"te": "te-bhavani"}) == {} and vo.saved_for(None, {}) == {}


# ---------------------------------------------------------------------------------------------------------------------------------- the routes
def test_the_preview_is_one_audio_file_of_a_short_call_with_every_option_applied() -> None:
    client, _repo, log, _ = world()
    r = post(client, speed=1.1, volume=1.2, address="madam", style="calm_caring")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["cached"] is False and body["voice_id"] == "te-bhavani" and len(body["preview_id"]) == 16 and body["not_applied"] == []
    assert [x["part"] for x in body["script"] if x["spoken"]] == ["opening", "reply_reaction", "reply_visit", "closing"] and [x["who"] for x in body["script"]] == ["assistant", "caller", "assistant", "caller", "assistant", "assistant"]
    assert body["applied"] == {"speed": 1.1, "volume": 1.2, "address": "madam", "style": "calm_caring"}
    wav = base64.b64decode(body["audio"]["base64"])
    with wave.open(io.BytesIO(wav)) as w:
        assert w.getnchannels() == 1 and w.getframerate() == 24000 and w.getnframes() > 4 * 2400, "four lines and the pauses between them, in one file"
    assert body["audio"]["mime"] == "audio/wav" and body["audio"]["seconds"] > 0.4 and body["chars"] == sum(len(x["text"]) for x in body["script"] if x["spoken"])
    assert len(log) == 4 and all(e["pace"] == 1.1 and e["style"].get("volume") == 1.2 for e in log), "EVERY line is spoken with ALL the options, not one sound"
    assert "మేడం" in log[1]["text"] and "మేడం" not in log[3]["text"], "the address word reaches the voice (the call's guard lets it through for a preview of it)"


def test_the_same_combination_again_is_free_and_every_change_is_a_new_render() -> None:
    client, _, log, _ = world()
    first = post(client, speed=1.1).json()
    again = post(client, speed=1.1).json()
    assert again["cached"] is True and again["preview_id"] == first["preview_id"] and len(log) == 4
    other = post(client, speed=1.2).json()
    assert other["cached"] is False and other["preview_id"] != first["preview_id"] and len(log) == 8


def test_refusals_are_422_with_the_field_and_never_a_silent_ignore() -> None:
    client, _, log, _ = world()
    for body, code in (({"pitch": 0.1}, "option_not_supported"), ({"speed": 2.0}, "option_out_of_range"), ({"address": "boss"}, "option_not_supported"), ({"voice_id": "te-nobody"}, "unknown_voice")):
        r = post(client, **body)
        assert r.status_code == 422 and r.json()["error"]["code"] == code, (body, r.text)
    assert post(client, colour=1).status_code == 422
    assert not log, "nothing was rendered for a refused request"


def test_the_runaway_guard_is_the_only_limit_and_the_switch_off_is_a_404() -> None:
    client, *_ = world()
    combos = [{"speed": s, "style": st} for st in vo.STYLES for s in (0.85, 0.9, 1.1, 1.2)]   # 28 distinct sounds, then 5 more
    combos += [{"speed": s, "volume": 0.8, "style": st} for st in vo.STYLES[:2] for s in (0.85, 0.9, 1.1)]
    codes = [post(client, **combo).status_code for combo in combos[:33]]
    assert codes[:30] == [200] * 30 and codes[30:] == [429] * 3
    last = post(client, speed=1.2, volume=1.2, style="cheerful")
    assert last.status_code == 429 and last.json()["error"]["code"] == "rate_limited" and last.json()["error"]["retry_after"] == 60 and "wait a minute" in last.json()["error"]["message"]
    off, *_ = world(on=False)
    assert post(off).status_code == 404 and post(off).json()["error"]["code"] == "no_preview"
    assert off.get(f"{BASE}/voices/options-ledger", headers=auth("a_owner")).status_code == 404
    assert off.get(f"{BASE}/voices", headers=auth("a_owner")).json()["languages"][0]["voices"][0]["controls"] is None


def test_only_owner_and_admin_may_preview_and_read_the_ledger() -> None:
    client, *_ = world()
    for user in ("a_sales", "a_viewer"):
        assert client.post(PREVIEW, json={"language": "te", "voice_id": "te-bhavani"}, headers=auth(user)).status_code == 403
        assert client.get(f"{BASE}/voices/options-ledger", headers=auth(user)).status_code == 403
    assert client.post(PREVIEW, json={"language": "te", "voice_id": "te-bhavani"}, headers=auth("a_admin")).status_code == 200


def test_the_ledger_counts_characters_and_credits_without_a_word_and_the_log_says_so(caplog: pytest.LogCaptureFixture) -> None:
    import logging

    client, *_ = world()
    with caplog.at_level(logging.INFO, logger="app.voice_options"):
        body = post(client).json()
        post(client)
    ledger = client.get(f"{BASE}/voices/options-ledger", headers=auth("a_owner")).json()
    day = ledger["days"]["2026-12-02"]["cartesia"]
    assert day["renders"] == 1 and day["chars"] == body["chars"] and day["credits_or_inr"] == body["chars"], "Cartesia: one credit a character; the repeat cost nothing"
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "cached=false" in text and "cached=true" in text and "నమస్కారం" not in text and "Monday" not in text


def test_the_voice_list_carries_the_controls_and_use_this_voice_saves_exactly_what_was_heard() -> None:
    client, _repo, _, training = world()
    te = client.get(f"{BASE}/voices", headers=auth("a_owner")).json()
    bhavani = next(v for v in te["languages"][0]["voices"] if v["id"] == "te-bhavani")
    kavitha = next(v for v in te["languages"][0]["voices"] if v["id"] == "te-kavitha")
    assert set(bhavani["controls"]) == {"speed", "volume", "address", "style"} and bhavani["no_controls"] == ["pitch", "variation"] and bhavani["saved_options"] is None
    assert "pitch" in kavitha["controls"] and kavitha["no_controls"] == [] and [p["id"] for p in te["option_presets"]] == ["calm", "warm", "quick"]
    options = {"speed": 1.1, "volume": 1.2, "address": "andi", "style": "calm_caring"}
    put = {"language": "te", "voice_id": "te-bhavani", "options": options}
    refused = client.put(f"{BASE}/voices", json=put, headers=auth("a_owner"))
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "options_not_heard"
    heard = post(client, **options).json()["preview_id"]
    assert client.put(f"{BASE}/voices", json={**put, "heard": "0" * 16}, headers=auth("a_owner")).status_code == 409, "an id that is not the heard one"
    assert client.put(f"{BASE}/voices", json={**put, "options": {**options, "speed": 1.2}, "heard": heard}, headers=auth("a_owner")).status_code == 409, "options that differ from the ones heard"
    ok = client.put(f"{BASE}/voices", json={**put, "heard": heard}, headers=auth("a_owner"))
    assert ok.status_code == 200, ok.text
    doc = training.rows[TENANT_A.id]["doc"]
    assert doc["voice_options"] == {"te": {"voice_id": "te-bhavani", "speed": 1.1, "volume": 1.2, "pitch": None, "variation": None}} and doc["caller_address"] == "andi_only" and doc["tone"] == "calm_caring"
    saved = next(v for v in ok.json()["languages"][0]["voices"] if v["id"] == "te-bhavani")["saved_options"]
    assert saved == {"speed": 1.1, "volume": 1.2, "address": "andi", "style": "calm_caring"}
    fixed = {**options, "address": "madam"}
    assert client.put(f"{BASE}/voices", json={**put, "options": fixed, "heard": heard}, headers=auth("a_owner")).status_code == 409, "madam was not the one that was heard"
    heard_madam = post(client, **fixed).json()["preview_id"]
    ok_madam = client.put(f"{BASE}/voices", json={**put, "options": fixed, "heard": heard_madam}, headers=auth("a_owner"))
    assert ok_madam.status_code == 200 and training.rows[TENANT_A.id]["doc"]["caller_address"] == "madam"
    assert next(v for v in ok_madam.json()["languages"][0]["voices"] if v["id"] == "te-bhavani")["saved_options"]["address"] == "madam"
    auto = {**options, "address": "auto"}
    heard_auto = post(client, **auto).json()["preview_id"]
    assert client.put(f"{BASE}/voices", json={**put, "options": auto, "heard": heard_auto}, headers=auth("a_owner")).status_code == 200
    assert training.rows[TENANT_A.id]["doc"]["caller_address"] is None, "auto: back to the call deciding once the gender is clear"
    cleared = client.put(f"{BASE}/voices", json={"language": "te", "voice_id": "te-bhavani", "options": None}, headers=auth("a_owner"))
    assert cleared.status_code == 200 and training.rows[TENANT_A.id]["doc"]["voice_options"] == {}


# ---------------------------------------------------------------------------------------------------------------------------------- buttons: fixed steps, "Normal" is null, the quick presets
def test_every_number_is_snapped_to_the_nearest_button_and_a_button_id_is_as_good_as_its_number() -> None:
    assert [vo.snap("speed", v) for v in (0.8, 0.88, 0.97, 1.0, 1.04, 1.08, 1.16, 1.25)] == [0.85, 0.9, None, None, None, 1.1, 1.2, 1.2]
    assert vo.snap("speed", 1.15) == 1.1 and vo.snap("speed", 0.95) is None, "a tie goes to the step nearer Normal"
    assert vo.parse({"speed": "faster", "volume": "louder"}, BHAVANI).numbers() == {"speed": 1.1, "volume": 1.2}
    assert vo.parse({"speed": "normal"}, BHAVANI).numbers() == {} and vo.parse({"speed": None}, BHAVANI).numbers() == {}
    assert vo.parse({"pitch": "lower", "variation": "livelier"}, KAVITHA).numbers() == {"pitch": -0.15, "variation": 0.7}
    with pytest.raises(vo.OptionError):
        vo.parse({"speed": "warp"}, BHAVANI)
    assert all(v is None or CFGCONTROLS[name][0] <= v <= CFGCONTROLS[name][1] for name, steps in vo.STEPS.items() for _i, _l, v in steps)


CFGCONTROLS = vo.CONTROLS


def test_the_normal_button_is_one_cache_entry_with_the_voices_own_sound() -> None:
    client, _, log, _ = world()
    first = post(client).json()
    second = post(client, speed=None, volume=1.0, style="auto").json()
    assert second["cached"] is True and second["preview_id"] == first["preview_id"] and len(log) == 4
    assert first["applied"] == {"address": "auto", "style": "auto"}, "nothing is sent for Normal: the engine's and the workspace's own values"


def test_the_render_cache_is_bounded_by_size_and_drops_the_oldest_sample(monkeypatch: pytest.MonkeyPatch) -> None:
    client, *_ = world()
    size = len(base64.b64decode(post(client, speed=0.85).json()["audio"]["base64"]))
    monkeypatch.setattr(vo, "CACHE_BYTES", 2 * size)
    post(client)
    post(client, speed=1.2)   # the third sample does not fit
    assert post(client, speed=1.2).json()["cached"] is True and post(client).json()["cached"] is True
    assert post(client, speed=0.85).json()["cached"] is False


def test_the_quick_presets_are_data_use_only_button_values_and_are_listed_when_approved() -> None:
    presets = vo.option_presets()
    assert [p["id"] for p in presets] == ["calm", "warm", "quick"] and all(p["approved"] is True for p in presets)
    for preset in presets:
        assert set(preset["options"]) == {"cartesia", "sarvam"}
        for provider, options in preset["options"].items():
            assert set(options) <= {*vo.SUPPORTED[provider], "style"}, (preset["id"], provider)
            for name in vo.CONTROLS:
                if name in options:
                    assert options[name] in {v for _i, _l, v in vo.STEPS[name]}, (preset["id"], name)
            assert options["style"] in vo.STYLES
    by = {p["id"]: p["options"] for p in presets}
    assert by["calm"]["cartesia"]["speed"] < 1.0 and by["calm"]["cartesia"]["volume"] < 1.0 and by["quick"]["cartesia"]["speed"] > 1.0 and by["warm"]["sarvam"]["variation"] > 0.5
    assert by["calm"]["cartesia"] != by["warm"]["cartesia"] != by["quick"]["cartesia"], "audibly different numbers"
    client, *_ = world()
    listed = client.get(f"{BASE}/voices", headers=auth("a_owner")).json()
    assert [p["id"] for p in listed["option_presets"]] == ["calm", "warm", "quick"]
    for provider, voice in (("cartesia", BHAVANI), ("sarvam", KAVITHA)):   # a preset FILLS the buttons: what it holds for a provider is accepted for that provider's voice
        for preset in presets:
            options = preset["options"][provider]
            parsed = vo.parse(options, voice)
            assert parsed.style == options["style"]
