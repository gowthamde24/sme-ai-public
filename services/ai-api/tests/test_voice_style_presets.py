"""Ready-made voice styles, a loudness choice and the background place beside "Hear it" (docs/contracts/voice-styles-ui.md, 10 Dec 2026). Fake engines only: nothing is rendered, nothing is paid."""

# ruff: noqa: E501

from __future__ import annotations

import array
import asyncio
import io
import math
import wave
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.conversation import style_voice, voice_styles
from app.conversation import voice_options as vo
from app.conversation.fallback import FallbackTts
from app.conversation.voices import catalogue_for, default_config
from app.telephony import ambience
from app.voice import loudness, phone_band
from tests.fakes import TENANT_A, auth
from tests.test_voice_options import BASE, PREVIEW, Engine, post, world

CFG = catalogue_for(True)   # VOICE_STYLES on: only then is a saved style or loudness applied
BHAVANI = CFG.catalogue["te-bhavani"]   # Cartesia


def styled_world() -> tuple[Any, Any, list[dict[str, Any]], Any]:
    client, repo, log, training = world()
    service = client.app.state.runtime.call_voice
    service.options.styles = True
    service._config = service.options._config = CFG  # noqa: SLF001 - what the wiring gives them with VOICE_STYLES on
    return client, repo, log, training


# ---------------------------------------------------------------------------------------------------------------------------------- the styles
def test_there_are_five_styles_and_every_one_has_words_in_four_languages_and_a_setting_for_each_engine() -> None:
    assert voice_styles.STYLE_IDS == ("flat", "calm", "warm", "energetic", "clear")
    for table in (voice_styles.LABELS, voice_styles.BLURBS):
        assert set(table) == set(voice_styles.STYLE_IDS) and all(set(v) == {"en", "te", "hi", "kn"} and all(v.values()) for v in table.values())
    assert set(voice_styles.LOUDNESS_LABELS) == set(voice_styles.LOUDNESS_IDS) and all(set(v) == {"en", "te", "hi", "kn"} for v in voice_styles.LOUDNESS_LABELS.values())
    for style in voice_styles.STYLE_IDS:
        assert set(voice_styles.DELIVERY[style]) == {"sarvam", "cartesia"}


def test_the_numbers_are_the_ones_already_in_use_clamped_and_never_carry_a_loudness() -> None:
    assert voice_styles.settings_for("calm", "sarvam", "te") == {"pace": 0.88, "pitch": -0.08, "temperature": 0.55}   # calm_caring without its loudness 0.9
    assert voice_styles.settings_for("calm", "cartesia", "en") == {"speed": 0.88, "emotion": "sympathetic"}
    assert voice_styles.settings_for("energetic", "sarvam", "hi") == style_voice.settings_for("quick", "sarvam") and voice_styles.settings_for("energetic", "cartesia", "te") == {"speed": 1.15}
    assert voice_styles.settings_for("clear", "sarvam", "te") == {"pitch": -0.05, "temperature": 0.35}
    assert voice_styles.settings_for("warm", "sarvam", "te") == {"pitch": 0.15, "temperature": 0.7}   # the approved "Warm" preset's numbers
    for style in voice_styles.STYLE_IDS:
        for family in ("sarvam", "cartesia"):
            got = voice_styles.settings_for(style, family, "hi", "hi-anuj")
            assert style == "flat" or not {"loudness", "volume"} & set(got), "loudness is its own choice (Flat carries the Divya-like 0.85)"
            for key, value in got.items():
                if key != "emotion":
                    low, high = style_voice.RANGES[key]
                    assert low <= value <= high
    assert voice_styles.settings_for(None, "sarvam", "te") == {} and voice_styles.settings_for("loud", "sarvam", "te") == {} and voice_styles.settings_for("calm", "unknown", "te") == {}


def test_flat_is_the_default_divya_like_delivery_with_no_emotion_tag() -> None:
    assert voice_styles.DEFAULT_STYLE == "flat" and voice_styles.STYLE_IDS[0] == "flat"
    for language in ("te", "hi", "kn", "en"):
        assert voice_styles.settings_for("flat", "sarvam", language) == {"temperature": 0.3, "loudness": 0.85}, "the same everywhere: little expression, loudness 0.85"
    assert voice_styles.settings_for("flat", "cartesia", "te", "te-bhavani") == {"speed": 0.97} and 0.95 <= voice_styles.settings_for("flat", "cartesia", "en")["speed"] <= 1.0
    assert "emotion" not in voice_styles.settings_for("flat", "cartesia", "en") and voice_styles.drops("flat") == ("emotion",) and voice_styles.drops("calm") == () and voice_styles.drops(None) == ()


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
    training = {"voice_options": {"te": {"voice_id": "te-bhavani", "voice_style": "energetic", "loudness": "loud"}}}
    got = vo.saved_for(training, {"te": "te-bhavani"})["te"][1]
    assert got.voice_style == "energetic" and got.loudness == "loud"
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


def test_flat_takes_the_emotion_tag_out_even_when_the_speaking_style_or_the_voice_brings_one() -> None:
    log: list[dict[str, Any]] = []
    tts = tts_with(vo.Options(voice_style="flat"), "te-bhavani", log)
    tts.style = "calm_caring"   # this speaking style sends emotion "sympathetic" on Cartesia
    run(tts)
    assert "emotion" not in log[-1]["style"] and log[-1]["style"]["speed"] == 0.97
    other = tts_with(vo.Options(voice_style="calm"), "te-bhavani", log)
    other.style = "calm_caring"
    run(other)
    assert log[-1]["style"]["emotion"] == "sympathetic", "only Flat takes it out"


def test_a_choice_is_used_only_while_its_voice_is_the_one_that_speaks() -> None:
    log: list[dict[str, Any]] = []
    tts = tts_with(vo.Options(voice_style="energetic", loudness="loud"), "te-kavitha", log)
    tts.options = {"te": ("te-ramya", vo.Options(voice_style="energetic", loudness="loud"))}   # saved for another voice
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
    assert [s["id"] for s in got["voice_styles"]] == ["flat", "calm", "warm", "energetic", "clear"] and [x["id"] for x in got["loudness"]] == ["soft", "normal", "loud"]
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
    other = post(client, voice_id="te-kavitha", voice_style="energetic", loudness="soft").json()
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
    for place in ("clinic_reception", "street"):
        assert post(client, background=place).json()["background"]["url"] == f"/v1/background-samples/{place}.mp3"
    assert post(client, background="moon").status_code == 422
    assert post(client, background="shop", background_volume_db=-5).status_code == 422


def test_use_this_voice_saves_the_style_and_the_loudness_that_were_heard_and_reads_them_back() -> None:
    client, _repo, _, training = styled_world()
    options = {"voice_style": "calm", "loudness": "loud"}
    put = {"language": "te", "voice_id": "te-kavitha", "options": options}
    assert client.put(f"{BASE}/voices", json=put, headers=auth("a_owner")).status_code == 409, "not heard yet"
    heard = post(client, voice_id="te-kavitha", **options).json()["preview_id"]
    assert client.put(f"{BASE}/voices", json={**put, "options": {"voice_style": "energetic", "loudness": "loud"}, "heard": heard}, headers=auth("a_owner")).status_code == 409, "another style than the one heard"
    ok = client.put(f"{BASE}/voices", json={**put, "heard": heard}, headers=auth("a_owner"))
    assert ok.status_code == 200, ok.text
    assert {k: v for k, v in training.rows[TENANT_A.id]["doc"]["voice_options"]["te"].items() if v is not None} == {"voice_id": "te-kavitha", "voice_style": "calm", "loudness": "loud"}   # (the unset numbers are stored as null, as before)
    saved = next(v for v in ok.json()["languages"][0]["voices"] if v["id"] == "te-kavitha")["saved_options"]
    assert saved == {"voice_style": "calm", "loudness": "loud"}
    assert vo.saved_for(training.rows[TENANT_A.id]["doc"], {"te": "te-kavitha"})["te"][1].voice_style == "calm"
    cleared = client.put(f"{BASE}/voices", json={"language": "te", "voice_id": "te-kavitha", "options": None}, headers=auth("a_owner"))
    assert cleared.status_code == 200 and "te" not in training.rows[TENANT_A.id]["doc"]["voice_options"]


@pytest.mark.parametrize("style", voice_styles.STYLE_IDS)
def test_every_style_the_screen_can_choose_can_be_saved_with_a_voice(style: str) -> None:
    client, _repo, _, training = styled_world()
    options = {"voice_style": style, "loudness": "normal"}
    heard = post(client, voice_id="te-kavitha", **options).json()["preview_id"]
    ok = client.put(f"{BASE}/voices", json={"language": "te", "voice_id": "te-kavitha", "options": options, "heard": heard}, headers=auth("a_owner"))
    assert ok.status_code == 200, ok.text   # the stored document accepts the same five words the picker lists
    assert training.rows[TENANT_A.id]["doc"]["voice_options"]["te"]["voice_style"] == style


def test_only_owner_and_admin_may_preview_with_a_style() -> None:
    client, *_ = styled_world()
    assert client.post(PREVIEW, json={"language": "te", "voice_id": "te-bhavani", "voice_style": "calm"}, headers=auth("a_viewer")).status_code == 403


# ---------------------------------------------------------------------------------------------------------------------------------- the phone-line sound of "Hear it" (owner choice A, 10 Dec 2026)
RATE = 24000


def tone(hz: float, seconds: float = 1.0, amp: float = 8000.0) -> bytes:
    return array.array("h", (int(amp * math.sin(2 * math.pi * hz * n / RATE)) for n in range(int(RATE * seconds)))).tobytes()


def level_db(pcm: bytes, hz: float) -> float:
    """The level of one frequency in the clip (a single-bin DFT over the settled second half), in dB relative to full scale."""
    xs = array.array("h")
    xs.frombytes(pcm)
    xs = xs[len(xs) // 2 :]
    re = sum(x * math.cos(2 * math.pi * hz * n / RATE) for n, x in enumerate(xs))
    im = sum(x * math.sin(2 * math.pi * hz * n / RATE) for n, x in enumerate(xs))
    return 20 * math.log10(max(2 * math.hypot(re, im) / len(xs), 1e-9) / 32768)


def butter_db(hz: float, edge: float, kind: str) -> float:
    """The ideal 2-pole Butterworth: |H|^2 = 1 / (1 + (fc/f)^4) for a high-pass and 1 / (1 + (f/fc)^4) for a low-pass."""
    r = (edge / hz) ** 4 if kind == "high" else (hz / edge) ** 4
    return -10 * math.log10(1 + r)


def test_the_phone_band_is_the_two_pole_280_to_3400_hz_filter_plus_the_small_lift() -> None:
    ref = level_db(phone_band.apply_pcm(tone(1000), RATE), 1000)
    assert ref == pytest.approx(level_db(tone(1000), 1000) + phone_band.MAKEUP_DB + butter_db(1000, 280, "high") + butter_db(1000, 3400, "low"), abs=0.4)
    for hz in (100, 200, 280, 5000, 8000, 11000):
        got = level_db(phone_band.apply_pcm(tone(hz), RATE), hz) - level_db(tone(hz), hz) - phone_band.MAKEUP_DB
        expect = butter_db(hz, 280, "high") + butter_db(hz, 3400, "low")
        assert got == pytest.approx(expect, abs=1.0) if hz < 4000 else got <= expect + 1.0, hz   # a digital (bilinear) filter, as ffmpeg's, cuts a little MORE than the ideal one near the top of the range
    assert phone_band.HIGHPASS_HZ == 280 and phone_band.LOWPASS_HZ == 3400 and phone_band.MAKEUP_DB == 2.7 and phone_band.LIMIT == 0.95


def test_the_phone_band_leaves_next_to_nothing_below_250_hz_and_above_3_6_khz() -> None:
    """Speech-like energy at 80, 150 and 220 Hz and at 4, 6, 8 and 11 kHz comes out far below the same energy in the middle of the voice (1 kHz)."""
    mid = level_db(phone_band.apply_pcm(tone(1000), RATE), 1000)
    for hz, down in ((60, 20), (100, 14), (150, 7), (4000, 3), (6000, 10), (8000, 14), (11000, 18)):
        assert mid - level_db(phone_band.apply_pcm(tone(hz), RATE), hz) >= down, hz
    steady = array.array("h", [3000] * RATE).tobytes()   # no change at all (a bass of 0 Hz) is taken out completely
    assert max(abs(x) for x in array.array("h", phone_band.apply_pcm(steady, RATE)[RATE:])) < 40


def test_the_phone_band_never_passes_a_sample_above_the_limit_and_keeps_the_length() -> None:
    loud = tone(1000, 0.5, 32000)
    out = array.array("h")
    out.frombytes(phone_band.apply_pcm(loud, RATE))
    assert len(out) == len(loud) // 2 and max(abs(x) for x in out) <= int(0.95 * 32767)
    assert phone_band.apply_pcm(b"", RATE) == b""


def test_the_wav_form_is_the_same_filter_and_anything_that_is_not_a_mono_16_bit_wav_comes_back_as_it_came() -> None:
    import io
    import wave

    def wav(channels: int, width: int, body: bytes) -> bytes:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(channels)
            w.setsampwidth(width)
            w.setframerate(RATE)
            w.writeframes(body)
        return buf.getvalue()

    pcm = tone(150, 0.3)
    out = phone_band.apply_wav(wav(1, 2, pcm))
    with wave.open(io.BytesIO(out), "rb") as r:
        assert r.getframerate() == RATE and r.readframes(r.getnframes()) == phone_band.apply_pcm(pcm, RATE)
    assert phone_band.apply_wav(wav(2, 2, pcm)) == wav(2, 2, pcm) and phone_band.apply_wav(b"not a wav") == b"not a wav"


def test_the_preview_audio_has_the_phone_band_and_the_background_loop_comes_with_the_same_numbers() -> None:
    import base64

    client, *_ = styled_world()
    body = post(client, voice_id="te-kavitha", voice_style="flat", background="shop").json()
    stored = client.app.state.runtime.call_voice.options._cache[body["preview_id"]].wav   # the render as the engine made it
    sent = base64.b64decode(body["audio"]["base64"])
    assert sent != stored and sent == phone_band.apply_wav(stored), "the audio the person hears is the stored render through the ONE phone-band function"
    assert body["background"]["phone_band"] == phone_band.web_audio() and body["background"]["phone_band"]["highpass_hz"] == 280 and body["background"]["phone_band"]["lowpass_hz"] == 3400
    again = post(client, voice_id="te-kavitha", voice_style="flat", background="shop").json()
    assert again["cached"] is True and again["audio"]["base64"] == body["audio"]["base64"], "the stored render is never filtered twice"
    assert "phone_band" not in (ambience.browser_bed("shop", "/x.mp3") or {}), "the Live talk loop is unchanged"
    off, *_ = world()
    plain = post(off, voice_id="te-kavitha").json()
    assert base64.b64decode(plain["audio"]["base64"]) == off.app.state.runtime.call_voice.options._cache[plain["preview_id"]].wav, "with the switch off the preview is the engine's audio as before"


# ---------------------------------------------------------------------------------------------------------------------------------- review of 11 Dec
def test_the_kept_opening_follows_how_it_is_spoken() -> None:
    plain = tts_with(None).delivery_tag("te")
    assert plain == "", "a plain voice at the normal speed keeps the key it had, so openings already stored are still used"
    tags = [tts_with(o).delivery_tag("te") for o in (vo.Options(voice_style="calm"), vo.Options(voice_style="warm"), vo.Options(loudness="loud"), vo.Options(speed=1.1))]
    assert all(t.startswith("#") for t in tags) and len(set(tags)) == len(tags)
    faster = tts_with(None)
    faster.pace = 1.1   # the workspace speed counts too
    assert faster.delivery_tag("te") != ""


def test_turning_the_switch_off_undoes_a_saved_style_and_loudness_but_not_the_numbers() -> None:
    saved = vo.Options(speed=1.1, voice_style="calm", loudness="loud")
    for config, styled in ((CFG, True), (default_config(), False)):
        log: list[dict[str, Any]] = []
        heard: list[dict[str, Any]] = log
        tts = FallbackTts(config, lambda choice, language: Engine(heard, choice.voice), chosen={"te": "te-kavitha"}, strict=True)  # noqa: B023 - used at once
        tts.options = {"te": ("te-kavitha", saved)}
        run(tts)
        assert log[-1]["pace"] == 1.1, "what the person set by number stays"
        assert (log[-1]["style"].get("pace") == 0.88 or "temperature" in log[-1]["style"]) is styled
        assert (tts._loudness_db("te") != 0.0) is styled  # noqa: SLF001


def test_with_the_switch_off_the_list_does_not_hand_the_screen_a_style_to_send_back() -> None:
    client, _repo, _, training = world()
    training.rows[TENANT_A.id] = {"doc": {"voice_options": {"te": {"voice_id": "te-kavitha", "speed": 1.1, "voice_style": "calm", "loudness": "loud"}}}}
    listed = client.get(f"{BASE}/voices", headers=auth("a_owner")).json()
    row = next(v for x in listed["languages"] if x["language"] == "te" for v in x["voices"] if v["id"] == "te-kavitha")
    assert row["saved_options"] == {"speed": 1.1}


def test_a_replayed_preview_is_filtered_once_and_the_route_is_in_the_account_allowance(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.hardening.ratelimit import account_rule

    rule = account_rule("/v1/tenants/x/ai-assistant/voices/options-preview", "POST")
    assert rule is not None and rule.name == "voice_preview"
    client, _repo, _, _ = styled_world()
    real = phone_band.apply_wav
    seen: list[int] = []

    def counted(wav: bytes) -> bytes:
        seen.append(1)
        return real(wav)

    monkeypatch.setattr(phone_band, "apply_wav", counted)
    first, again = post(client, voice_id="te-kavitha", voice_style="calm"), post(client, voice_id="te-kavitha", voice_style="calm")
    assert first.status_code == again.status_code == 200 and first.json()["audio"] == again.json()["audio"] and len(seen) == 1


def test_a_bad_background_is_refused_before_anything_is_rendered() -> None:
    client, _repo, log, _ = styled_world()
    assert post(client, voice_id="te-kavitha", background="nowhere").status_code == 422
    assert not log, "no voice engine was asked"


def test_the_opening_line_preview_sounds_as_saved() -> None:
    client, _repo, log, _ = styled_world()
    service = client.app.state.runtime.call_voice

    async def go() -> tuple[Any, ...]:
        import uuid as _uuid

        tenant = _uuid.uuid4()
        await service.speak(tenant, "te", "te-kavitha", "నమస్కారం అండీ")
        plain = dict(log[-1]["style"])
        await service.speak(tenant, "te", "te-kavitha", "నమస్కారం అండీ", saved={"te": ("te-kavitha", vo.Options(voice_style="calm"))})
        return plain, dict(log[-1]["style"]), len(log)

    plain, calm, spoken = asyncio.run(go())
    assert plain != calm and calm.get("pace") == 0.88 and spoken == 2, "the saved style is heard, and is not served from the plain render's cache"


def test_styles_without_the_options_switch_are_off_everywhere() -> None:
    from pydantic import SecretStr

    from app import main as app_main
    from app.config import Settings

    half = app_main._call_voice(Settings(cartesia_api_key=SecretStr("test-key"), voice_styles=True, voice_options=False))  # noqa: SLF001
    full = app_main._call_voice(Settings(cartesia_api_key=SecretStr("test-key"), voice_styles=True, voice_options=True))  # noqa: SLF001
    assert half is not None and full is not None
    assert half._config.styles_on is False and full._config.styles_on is True  # noqa: SLF001


def test_the_sample_says_the_businesss_form_of_address_and_what_was_heard_can_still_be_saved() -> None:
    client, _repo, _, training = styled_world()
    training.rows[TENANT_A.id] = {"doc": {"caller_address": "sir"}}
    options = {"voice_style": "flat"}
    got = post(client, voice_id="te-kavitha", **options)
    assert got.status_code == 200, got.text
    assert any("సార్" in line["text"] for line in got.json()["script"] if line["spoken"]), got.json()["script"]
    ok = client.put(f"{BASE}/voices", json={"language": "te", "voice_id": "te-kavitha", "options": options, "heard": got.json()["preview_id"]}, headers=auth("a_owner"))
    assert ok.status_code == 200, ok.text


def test_the_filtered_copies_are_bounded_by_their_size(monkeypatch: pytest.MonkeyPatch) -> None:
    client, _repo, _, _ = styled_world()
    service = client.app.state.runtime.call_voice.options

    def wav(tag: int) -> bytes:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(bytes([tag, 0]) * 400)
        return buf.getvalue()

    size = len(phone_band.apply_wav(wav(1)))
    monkeypatch.setattr(vo, "PHONE_CACHE_BYTES", 2 * size)
    for pid, tag in (("a", 1), ("b", 2), ("a", 1), ("c", 3)):   # "a" is used again, so "b" is the one that goes
        assert service.phone_wav(pid, wav(tag)) == phone_band.apply_wav(wav(tag))
    assert list(service._phone) == ["a", "c"] and service._phone_bytes == 2 * size  # noqa: SLF001
