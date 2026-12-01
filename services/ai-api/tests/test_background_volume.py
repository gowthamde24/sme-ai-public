"""A business's own background volume (owner, 1 Dec 2026), and the ten background sounds that must all be savable. Default = the level every call had before; the loudest choice can never bury speech."""

# ruff: noqa: E501
from __future__ import annotations

import array
import math
import typing

import pytest

from app.talk_training.models import TalkTraining
from app.telephony import ambience
from app.voice import loudness
from tests.fakes import auth
from tests.test_hs_how_assistant_speaks import URL, world


def voice_db_over(bed: ambience.Bed, speaking: bool) -> float:
    """How far under the voice's level the mixed-in bed sits, in dB, once the duck has settled."""
    n = 8000
    chunk = array.array("h", (int(loudness.TARGET_RMS * math.sqrt(2) * math.sin(2 * math.pi * 300 * i / 8000)) for i in range(n))).tobytes() if speaking else bytes(n * 2)
    for _ in range(12):
        mixed = bed.mix_into(chunk)
    added = array.array("h", (a - b for a, b in zip(array.array("h", mixed), array.array("h", chunk), strict=True))).tobytes()
    return 20 * math.log10(loudness.rms_of(added) / loudness.TARGET_RMS)


def test_every_background_the_screen_offers_can_be_saved() -> None:
    allowed = typing.get_args(typing.get_args(TalkTraining.model_fields["background"].annotation)[0])
    assert tuple(allowed) == ambience.BACKGROUNDS
    client, _, _ = world("textiles")
    for word in ambience.BACKGROUNDS:
        got = client.put(URL, json={"background": word}, headers=auth("a_owner"))
        assert got.status_code == 200 and got.json()["background"]["value"] == word and got.json()["background"]["saved"] is True, word


def test_unchosen_is_the_default_level_exactly_in_the_call_and_in_the_browser() -> None:
    plain, chosen_default = ambience.load_bed("shop", 8000), ambience.load_bed("shop", 8000, volume_db=ambience.VOLUME_DEFAULT_DB)
    assert plain is not None and chosen_default is not None and plain.level == chosen_default.level == pytest.approx(10 ** (7 / 20)), "7 dB over the level the audio is calibrated at"
    assert plain.mix_into(bytes(1600)) == chosen_default.mix_into(bytes(1600))
    before = ambience.browser_bed("shop", "/x.mp3")
    assert before is not None and before["gain_db"] == -17.3 and before == ambience.browser_bed("shop", "/x.mp3", ambience.VOLUME_DEFAULT_DB)


@pytest.mark.parametrize("saved", [-36, -30, -18, -14])
def test_a_saved_volume_moves_calls_and_rehearsals_by_the_same_amount_in_pauses_and_under_speech(saved: int) -> None:
    change = saved - ambience.VOLUME_DEFAULT_DB
    for speaking in (False, True):
        base, mine = ambience.load_bed("call_centre", 8000), ambience.load_bed("call_centre", 8000, volume_db=saved)
        assert base is not None and mine is not None
        assert voice_db_over(mine, speaking) - voice_db_over(base, speaking) == pytest.approx(change, abs=0.6), speaking
    web = ambience.browser_bed("call_centre", "/x.mp3", saved)
    assert web is not None and web["gain_db"] == pytest.approx(-17.3 + change) and web["speaking_gain_db"] == pytest.approx(-21.3 + change)


def test_even_the_loudest_choice_stays_far_under_the_voice() -> None:
    for sound in ambience.BACKGROUNDS[1:]:
        quiet_part, under_words = (ambience.load_bed(sound, 8000, volume_db=ambience.VOLUME_MAX_DB) for _ in range(2))
        assert quiet_part is not None and under_words is not None
        assert voice_db_over(quiet_part, False) <= -13.5 and voice_db_over(under_words, True) <= -17.5, sound   # any one second, with the loop's own swell
        loop = quiet_part._loop   # noqa: SLF001 - the whole loop, as it plays at this volume
        assert 20 * math.log10(loudness.rms_of(loop) * quiet_part.level / loudness.TARGET_RMS) == pytest.approx(-16.0, abs=0.1), sound


@pytest.mark.parametrize("bad", [-13, -37, 0, 5, -24.5, "-24", True])
def test_a_volume_out_of_range_or_not_a_whole_number_is_refused_and_nothing_changes(bad: object) -> None:
    client, _, _ = world("textiles")
    assert client.put(URL, json={"background_volume_db": -20}, headers=auth("a_owner")).status_code == 200
    got = client.put(URL, json={"background_volume_db": bad}, headers=auth("a_owner"))
    assert got.status_code == 422, bad
    assert client.get(URL, headers=auth("a_owner")).json()["background"]["volume"]["value_db"] == -20


def test_get_put_reset_and_the_other_choices_are_kept() -> None:
    client, _, _ = world("textiles")
    first = client.get(URL, headers=auth("a_owner")).json()["background"]["volume"]
    assert first == {"value_db": -17, "min_db": -36, "max_db": -14, "default_db": -17, "saved": False}
    client.put(URL, json={"background": "street", "tone": "cheerful"}, headers=auth("a_owner"))
    saved = client.put(URL, json={"background_volume_db": -30}, headers=auth("a_owner")).json()
    assert saved["background"]["volume"]["value_db"] == -30 and saved["background"]["volume"]["saved"] is True and saved["background"]["value"] == "street" and saved["tone"]["value"] == "cheerful"
    other = client.put(URL, json={"tone": "quick"}, headers=auth("a_owner")).json()
    assert other["background"]["volume"]["value_db"] == -30 and other["background"]["value"] == "street", "a change of something else keeps the volume"
    reset = client.put(URL, json={"background_volume_db": None}, headers=auth("a_owner")).json()["background"]
    assert reset["volume"] == first and reset["value"] == "street"


def test_the_stored_word_is_trusted_only_when_it_is_a_whole_number_in_range() -> None:
    assert ambience.volume(-30) == -30 and all(ambience.volume(x) is None for x in (None, True, -30.0, "-30", -99, 0))


def test_a_saved_level_sounds_as_it_did_before_the_default_moved_and_only_an_unset_one_is_louder() -> None:
    """1 Dec 2026: the default went from -24 to -17. A business that had saved -24 (or any other level) hears exactly what it heard before; the bed's own calibration did not move."""
    assert ambience.VOLUME_DEFAULT_DB == -17 and ambience.VOLUME_REFERENCE_DB == -24
    assert ambience.volume_change_db(-24) == 0 and ambience.volume_change_db(-30) == -6 and ambience.volume_change_db(None) == 7
    saved, unset = ambience.load_bed("shop", 8000, volume_db=-24), ambience.load_bed("shop", 8000)
    assert saved is not None and unset is not None and saved.level == 1.0 and unset.level == pytest.approx(10 ** (7 / 20))
    assert ambience.DEFAULT_BACKGROUND == "off", "a business that has chosen no sound still hears none"
