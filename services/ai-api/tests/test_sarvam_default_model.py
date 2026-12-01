"""The one-shot voice path (spoken answers, voice notes, samples) defaults to Bulbul v4 Flash (1 Dec 2026: Sarvam's pricing page, Rs 2 against Rs 3 per 1,000 characters). Calls do not use it."""

# ruff: noqa: E501
from __future__ import annotations

from app.config import Settings
from app.voice.sarvam import SarvamTts


def test_the_default_is_v4_flash_in_the_setting_and_in_the_class_with_its_price() -> None:
    assert Settings.model_fields["sarvam_tts_model"].default == "bulbul:v4-flash"
    new = SarvamTts("k")
    assert repr(new) == "SarvamTts(model=bulbul:v4-flash)" and new.price.inr_per_1000_chars == 2.0
    old = SarvamTts("k", "bulbul:v3")
    assert old.price.inr_per_1000_chars == 3.0 and SarvamTts("k").price.inr_per_1000_chars == 2.0, "one voice's price never changes another's"


def test_with_nothing_set_each_of_the_products_old_speaker_names_goes_to_a_v4_voice_where_v4_has_one() -> None:
    tts = SarvamTts("k")
    for speaker in (None, "ritu", "priya", "aditya", "rahul"):
        for language in ("te", "hi", "kn", "en", "ta"):
            model, chosen = tts._model_and_speaker(language, speaker)  # noqa: SLF001
            if language == "ta" and speaker in (None, "ritu", "priya"):
                assert model == "bulbul:v3" and chosen == speaker, "v4 has no Tamil woman's voice: v3 speaks it"
                continue
            assert model == "bulbul:v4-flash" and chosen and "_" in chosen and "pooja" not in chosen, (speaker, language, model, chosen)
    assert tts._model_and_speaker("ml", None)[0] == "bulbul:v3"  # noqa: SLF001
