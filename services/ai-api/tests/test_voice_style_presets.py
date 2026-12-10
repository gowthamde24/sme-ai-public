"""Ready-made voice styles, a loudness choice and the background place beside "Hear it" (docs/contracts/voice-styles-ui.md, 10 Dec 2026). Fake engines only: nothing is rendered, nothing is paid."""

# ruff: noqa: E501

from __future__ import annotations

import array
import asyncio
import math
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.conversation import style_voice, voice_styles
from app.conversation import voice_options as vo
from app.conversation.fallback import FallbackTts
from app.conversation.voices import default_config
from app.telephony import ambience
from app.voice import loudness
from tests.fakes import TENANT_A, auth
from tests.test_voice_options import BASE, PREVIEW, Engine, post, world

CFG = default_config()
BHAVANI = CFG.catalogue["te-bhavani"]   # Cartesia


def styled_world() -> tuple[Any, Any, list[dict[str, Any]], Any]:
    client, repo, log, training = world()
    service = client.app.state.runtime.call_voice
    service.options.styles = True
    return client, repo, log, training


# ---------------------------------------------------------------------------------------------------------------------------------- the styles
def test_there_are_five_styles_and_every_one_has_words_in_four_languages_and_a_setting_for_each_engine() -> None:
    assert voice_styles.STYLE_IDS == ("natural", "warm", "calm", "brisk", "clear")
    for table in (voice_styles.LABELS, voice_styles.BLURBS):
        assert set(table) == set(voice_styles.STYLE_IDS) and all(set(v) == {"en", "te", "hi", "kn"} and all(v.values()) for v in table.values())
    assert set(voice_styles.LOUDNESS_LABELS) == set(voice_styles.LOUDNESS_IDS) and all(set(v) == {"en", "te", "hi", "kn"} for v in voice_styles.LOUDNESS_LABELS.values())
    for style in voice_styles.STYLE_IDS:
        assert set(voice_styles.DELIVERY[style]) == {"sarvam", "cartesia"}


def test_the_numbers_are_the_ones_already_in_use_clamped_and_never_carry_a_loudness() -> None:
    assert voice_styles.settings_for("calm", "sarvam", "te") == {"pace": 0.88, "pitch": -0.08, "temperature": 0.55}   # calm_caring without its loudness 0.9
    assert voice_styles.settings_for("calm", "cartesia", "en") == {"speed": 0.88, "emotion": "sympathetic"}
    assert voice_styles.settings_for("brisk", "sarvam", "hi") == style_voice.settings_for("quick", "sarvam") and voice_styles.settings_for("brisk", "cartesia", "te") == {"speed": 1.15}
    assert voice_styles.settings_for("clear", "sarvam", "te") == {"pitch": -0.05, "temperature": 0.35}
    assert voice_styles.settings_for("warm", "sarvam", "te") == {"pitch": 0.15, "temperature": 0.7}   # the approved "Warm" preset's numbers
    for style in voice_styles.STYLE_IDS:
        for family in ("sarvam", "cartesia"):
            got = voice_styles.settings_for(style, family, "hi", "hi-anuj")
            assert not {"loudness", "volume"} & set(got), "loudness is its own choice"
            for key, value in got.items():
                if key != "emotion":
                    low, high = style_voice.RANGES[key]
                    assert low <= value <= high
    assert voice_styles.settings_for(None, "sarvam", "te") == {} and voice_styles.settings_for("loud", "sarvam", "te") == {} and voice_styles.settings_for("calm", "unknown", "te") == {}


def test_natural_is_the_engines_own_sound_with_the_few_numbers_the_owners_landing_samples_used() -> None:
    assert voice_styles.settings_for("natural", "cartesia", "te", "te-bhavani") == {}   # speed 1.0 is the engine's own
    assert voice_styles.settings_for("natural", "cartesia", "te", "te-pavan") == {"speed": 0.94}
    assert voice_styles.settings_for("natural", "sarvam", "hi") == {"temperature": 0.72} and voice_styles.settings_for("natural", "sarvam", "kn") == {"temperature": 0.7}
    assert voice_styles.settings_for("natural", "sarvam", "en") == {} and voice_styles.settings_for("natural", "sarvam", "te") == {}


def test_the_voice_list_part_is_the_same_words_in_four_languages() -> None:
    got = voice_styles.listing()
    assert [s["id"] for s in got["voice_styles"]] == list(voice_styles.STYLE_IDS) and [s["default"] for s in got["voice_styles"]] == [True, False, False, False, False]
    assert [x["id"] for x in got["loudness"]] == ["soft", "normal", "loud"] and [x["db"] for x in got["loudness"]] == [-4.0, 0.0, 4.0]


# ---------------------------------------------------------------------------------------------------------------------------------- the options record
def test_an_options_record_without_the_new_choices_keeps_its_old_id_and_the_new_ones_change_it() -> None:
    plain = vo.Options(speed=1.1, address="andi", style="calm_caring")
    assert plain.canonical() == {"speed": 1.1, "address": "andi", "style": "calm_caring"} and not plain.styled()
    assert vo.Options().empty and not vo.Options(voice_style="calm").empty and not vo.Options(loudness="loud").empty
    ids = {vo.preview_id("te-bhavani", o, "friendly", []) for o in (vo.Options(), vo.Options(voice_style="calm"), vo.Options(voice_style="warm"), vo.Options(loudness="soft"), vo.Options(loudness="loud"))}
    assert len(ids) == 5


def test_the_choices_are_refused_while_the_switch_is_off_and_when_they_are_not_in_the_closed_list() -> None:
    for raw in ({"voice_style": "calm"}, {"loudness": "loud"}):
        with pytest.raises(vo.OptionError) as err:
            vo.parse(raw, BHAVANI)
        assert err.value.code == "option_not_supported" and err.value.fields == [next(iter(raw))]
    got = vo.parse({"voice_style": "calm", "loudness": "soft", "speed": 1.1}, BHAVANI, styles=True)
    assert got.voice_style == "calm" and got.loudness == "soft" and got.speed == 1.1 and got.styled() == {"voice_style": "calm", "loudness": "soft"}
    for raw in ({"voice_style": "angry"}, {"loudness": "loudest"}, {"voice_style": "loud"}):
        with pytest.raises(vo.OptionError):
            vo.parse(raw, BHAVANI, styles=True)
    assert vo.parse({"voice_style": None, "loudness": None}, BHAVANI, styles=True).empty


def test_a_saved_document_reads_back_for_a_call_inbound_and_outbound_use_the_same_function() -> None:
    training = {"voice_options": {"te": {"voice_id": "te-bhavani", "voice_style": "brisk", "loudness": "loud"}}}
    got = vo.saved_for(training, {"te": "te-bhavani"})["te"][1]
    assert got.voice_style == "brisk" and got.loudness == "loud"
    old = vo.saved_for({"voice_options": {"te": {"voice_id": "te-bhavani", "speed": 1.1}}}, {"te": "te-bhavani"})["te"][1]
    assert old.voice_style is None and old.loudness is None and old.speed == 1.1, "a document saved before today behaves exactly as before"
    assert vo.saved_for(training, {"te": "te-ramya"}) == {}, "another voice's choices are never applied"


# ---------------------------------------------------------------------------------------------------------------------------------- what the engine is told
def run(tts: FallbackTts, text: str = "నమస్కారం అండీ") -> bytes:
    async def go() -> bytes:
        out = b""
        async for chunk in tts.stream(text, "te"):
            out += chunk
        return out

    return asyncio.run(go())


def tts_with(options: vo.Options | None, voice: str = "te-kavitha", log: list[dict[str, Any]] | None = None, *, engine_cls: Any = Engine) -> FallbackTts:
    log = log if log is not None else []
    engines: dict[tuple[str, str], Any] = {}
    tts = FallbackTts(CFG, lambda choice, language: engines.setdefault((choice.engine, choice.voice), engine_cls(log, choice.voice)), chosen={"te": voice}, strict=True)
    if options is not None:
        tts.options = {"te": (voice, options)}
    return tts


def test_a_style_sends_the_engines_settings_and_what_the_person_set_by_number_still_wins() -> None:
    log: list[dict[str, Any]] = []
    run(tts_with(vo.Options(voice_style="calm"), "te-kavitha", log))
    assert log[-1]["style"] == {"pace": 0.88, "pitch": -0.08, "temperature": 0.55}, "the engine gets the settings, never the word"
    log.clear()
    run(tts_with(vo.Options(voice_style="calm", pitch=0.15, speed=1.1), "te-kavitha", log))
    assert log[-1]["pace"] == 1.1 and log[-1]["style"]["pitch"] == 0.15 and "pace" not in log[-1]["style"], "an explicit pitch and speed win over the style's"
    log.clear()
    run(tts_with(vo.Options(), "te-kavitha", log))
    run(tts_with(None, "te-kavitha", log))
    assert log[0]["style"] == log[1]["style"], "no choice: the voice sounds as it did before today"


def test_a_choice_is_used_only_while_its_voice_is_the_one_that_speaks() -> None:
    log: list[dict[str, Any]] = []
    tts = tts_with(vo.Options(voice_style="brisk", loudness="loud"), "te-kavitha", log)
    tts.options = {"te": ("te-ramya", vo.Options(voice_style="brisk", loudness="loud"))}   # saved for another voice
    run(tts)
    assert log[-1]["style"].get("pace") != 1.15
    assert tts._loudness_db("te") == 0.0  # noqa: SLF001


class Steady:
    """An engine that speaks a steady 440 Hz tone at about -33 dBFS, one second a piece."""

    sample_rate = 24000

    def __init__(self, log: list[dict[str, Any]], voice: str) -> None:
        pass

    async def prewarm(self) -> None: ...

    def set_pace(self, speed: float) -> None: ...

    def set_style(self, settings: dict[str, Any]) -> None: ...

    async def stream(self, text: str, language: str) -> AsyncIterator[bytes]:
        samples = array.array("h", (int(1500 * math.sin(2 * math.pi * 440 * i / 24000)) for i in range(24000)))
        yield samples.tobytes()


def level_after(options: vo.Options | None) -> float:
    tts = tts_with(options, "te-bhavani", engine_cls=Steady)
    last = b""
    for _ in range(12):   # the voice's level is learned over the first seconds; the last piece is the settled one
        last = run(tts)
    return 20 * math.log10(loudness.rms_of(last) / 32768)


def test_loudness_is_a_real_gain_after_the_one_level_every_voice_has() -> None:
    normal, soft, loud = level_after(vo.Options(loudness="normal")), level_after(vo.Options(loudness="soft")), level_after(vo.Options(loudness="loud"))
    assert level_after(None) == pytest.approx(normal, abs=0.05), "no choice is Normal"
    assert normal - soft == pytest.approx(4.0, abs=0.6) and loud - normal == pytest.approx(4.0, abs=0.6), (soft, normal, loud)
    assert normal == pytest.approx(20 * math.log10(loudness.TARGET_RMS / 32768), abs=0.8), "Normal is the level every voice has"


def test_the_limiter_still_holds_every_peak_at_the_loudest_choice() -> None:
    norm = loudness.StreamNormaliser(24000)
    norm.trim_db = 12.0
    hot = array.array("h", (int(20000 * math.sin(2 * math.pi * 300 * i / 24000)) for i in range(24000))).tobytes()
    out = array.array("h")
    for _ in range(3):
        out.frombytes(norm.process(hot))
    assert max(abs(x) for x in out) <= loudness.CEILING
    norm.trim_db = 99.0
    assert norm.trim_db == pytest.approx(12.0), "the trim is held to +-12 dB"


# ---------------------------------------------------------------------------------------------------------------------------------- the routes
def test_the_voice_list_carries_the_styles_only_while_the_switch_is_on() -> None:
    on, *_ = styled_world()
    got = on.get(f"{BASE}/voices", headers=auth("a_owner")).json()
    assert [s["id"] for s in got["voice_styles"]] == ["natural", "warm", "calm", "brisk", "clear"] and [x["id"] for x in got["loudness"]] == ["soft", "normal", "loud"]
    assert got["languages"][0]["voices"][0]["controls"] is not None, "the old controls stay for old clients"
    off, *_ = world()
    got_off = off.get(f"{BASE}/voices", headers=auth("a_owner")).json()
    assert got_off.get("voice_styles") is None and got_off.get("loudness") is None


def test_a_request_that_names_a_style_while_the_switch_is_off_is_refused_and_the_old_requests_are_unchanged() -> None:
    off, *_ = world()
    for body in ({"voice_style": "calm"}, {"loudness": "loud"}, {"background": "shop"}):
        r = post(off, **body)
        assert r.status_code == 422 and r.json()["error"]["code"] == "option_not_supported", body
    assert post(off, speed=1.1).status_code == 200 and post(off).status_code == 200


def test_the_preview_with_a_style_and_loudness_is_one_render_and_says_what_was_applied() -> None:
    client, _repo, log, _ = styled_world()
    r = post(client, voice_id="te-kavitha", voice_style="calm", loudness="soft")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["applied"]["voice_style"] == "calm" and body["applied"]["loudness"] == "soft" and body["background"] is None
    assert any(x["style"].get("pace") == 0.88 for x in log), "the engine was told calm's numbers"
    again = post(client, voice_id="te-kavitha", voice_style="calm", loudness="soft").json()
    assert again["cached"] is True and again["preview_id"] == body["preview_id"]
    other = post(client, voice_id="te-kavitha", voice_style="brisk", loudness="soft").json()
    assert other["preview_id"] != body["preview_id"] and post(client, voice_id="te-kavitha", voice_style="calm", loudness="loud").json()["preview_id"] != body["preview_id"]
    for bad in ({"voice_style": "angry"}, {"loudness": "loudest"}):
        assert post(client, **bad).status_code == 422


def test_the_preview_answers_the_background_loop_with_the_gains_a_call_has_and_never_mixes_it_into_the_audio() -> None:
    client, *_ = styled_world()
    plain = post(client, voice_style="warm").json()
    shop = post(client, voice_style="warm", background="shop", background_volume_db=-29).json()
    assert shop["preview_id"] == plain["preview_id"] and shop["audio"]["base64"] == plain["audio"]["base64"], "the sample is the same sound; the place is played by the browser"
    bed = shop["background"]
    assert bed["id"] == "shop" and bed["url"] == "/v1/background-samples/shop.mp3" and bed["speaking_gain_db"] == pytest.approx(bed["gain_db"] + ambience.DUCK_DB, abs=0.11)
    loud = post(client, background="shop", background_volume_db=-17).json()["background"]
    quiet = post(client, background="shop", background_volume_db=-29).json()["background"]
    assert loud["gain_db"] - quiet["gain_db"] == pytest.approx(12.0, abs=0.11)
    assert post(client, background="off").json()["background"] is None
    for place in ("supermarket", "restaurant"):
        assert post(client, background=place).json()["background"]["url"] == f"/v1/background-samples/{place}.mp3"
    assert post(client, background="moon").status_code == 422
    assert post(client, background="shop", background_volume_db=-5).status_code == 422


def test_use_this_voice_saves_the_style_and_the_loudness_that_were_heard_and_reads_them_back() -> None:
    client, _repo, _, training = styled_world()
    options = {"voice_style": "calm", "loudness": "loud"}
    put = {"language": "te", "voice_id": "te-kavitha", "options": options}
    assert client.put(f"{BASE}/voices", json=put, headers=auth("a_owner")).status_code == 409, "not heard yet"
    heard = post(client, voice_id="te-kavitha", **options).json()["preview_id"]
    assert client.put(f"{BASE}/voices", json={**put, "options": {"voice_style": "brisk", "loudness": "loud"}, "heard": heard}, headers=auth("a_owner")).status_code == 409, "another style than the one heard"
    ok = client.put(f"{BASE}/voices", json={**put, "heard": heard}, headers=auth("a_owner"))
    assert ok.status_code == 200, ok.text
    assert {k: v for k, v in training.rows[TENANT_A.id]["doc"]["voice_options"]["te"].items() if v is not None} == {"voice_id": "te-kavitha", "voice_style": "calm", "loudness": "loud"}   # (the unset numbers are stored as null, as before)
    saved = next(v for v in ok.json()["languages"][0]["voices"] if v["id"] == "te-kavitha")["saved_options"]
    assert saved == {"voice_style": "calm", "loudness": "loud"}
    assert vo.saved_for(training.rows[TENANT_A.id]["doc"], {"te": "te-kavitha"})["te"][1].voice_style == "calm"
    cleared = client.put(f"{BASE}/voices", json={"language": "te", "voice_id": "te-kavitha", "options": None}, headers=auth("a_owner"))
    assert cleared.status_code == 200 and "te" not in training.rows[TENANT_A.id]["doc"]["voice_options"]


def test_only_owner_and_admin_may_preview_with_a_style() -> None:
    client, *_ = styled_world()
    assert client.post(PREVIEW, json={"language": "te", "voice_id": "te-bhavani", "voice_style": "calm"}, headers=auth("a_viewer")).status_code == 403


# ---------------------------------------------------------------------------------------------------------------------------------- the two new places
def test_supermarket_and_restaurant_are_beds_with_words_a_loop_and_a_preview_and_are_marked_as_placeholders() -> None:
    assert ambience.BACKGROUNDS[-2:] == ("supermarket", "restaurant")
    for place in ("supermarket", "restaurant"):
        assert ambience.load_bed(place) is not None and all(ambience.LABELS[place].values()) and set(ambience.LABELS[place]) == set(ambience.LANGUAGES)
        assert ambience.placeholder(place) != ambience.placeholder("shop")
        assert (ambience.DATA / f"{place}.pcm").read_bytes() == ambience.placeholder(place), "the shipped file is the generator's own output"
    assert "PLACEHOLDERS" in open(ambience.__file__, encoding="utf-8").read()
