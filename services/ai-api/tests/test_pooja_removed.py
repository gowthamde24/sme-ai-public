"""The Telugu voice "Pooja" is gone (owner, 1 Dec 2026): from the catalogue, every list made from it and the preview files. A workspace or an AI employee that had saved it speaks the Telugu default,
never nothing. Voices of that name in other languages, had there been any, were not to be touched."""

# ruff: noqa: E501
from __future__ import annotations

import json
from pathlib import Path

from app.conversation.voices import default_config

GONE = "te-pooja_conversation"


def test_it_is_in_no_list_no_fallback_and_no_preview() -> None:
    config = default_config()
    assert GONE not in config.catalogue
    for voice in config.catalogue.values():
        for choice in (voice.voices.primary, voice.voices.fallback):
            assert choice is None or "pooja_te" not in choice.voice, voice.id
    assert GONE not in [v.id for gender in (None, "female", "male") for v in config.voices_of("te", gender)]
    data = Path(__file__).resolve().parents[1] / "app" / "conversation" / "data"
    for path in data.rglob("*.json"):
        text = path.read_text()
        assert GONE not in text and "pooja_te" not in text, path.name
        json.loads(text)
    assert not list(data.rglob("*pooja*"))


def test_a_saved_choice_of_it_speaks_the_telugu_default_of_the_workspaces_gender() -> None:
    config = default_config()
    assert config.resolve("te", GONE).id == config.default_for("te", "female").id == "te-bhavani"
    assert config.resolve("te", GONE, "male").id == config.default_for("te", "male").id
    spoken = config.for_language("te", GONE)
    assert spoken.primary.voice and spoken.fallback is not None and spoken.fallback.voice
