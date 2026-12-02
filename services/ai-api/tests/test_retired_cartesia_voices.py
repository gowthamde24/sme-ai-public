"""A Cartesia voice id that the provider no longer knows (3 Dec 2026: `GET /voices/d2870b91-...` for ta-arun answered 404, found by checking all 45 distinct Cartesia ids of the catalogue) must not be offered or used: it is
unlisted, an old stored choice of it resolves to the language's default voice of the same gender, and it never reaches a call. Add a voice here when the same check (scripts/tools: GET /voices/{id}, no credits) finds another."""

# ruff: noqa: E501
from __future__ import annotations

import pytest

from app.conversation.voices import default_config

RETIRED = {"ta-arun": "3 Dec 2026"}   # catalogue id -> the day the provider answered 404 for its voice id


@pytest.mark.parametrize("voice_id", sorted(RETIRED))
def test_a_retired_voice_is_not_listed_and_an_old_choice_resolves_to_a_working_one(voice_id: str) -> None:
    cfg = default_config()
    retired = cfg.catalogue[voice_id]
    assert not retired.listed, f"{voice_id} is retired at the provider since {RETIRED[voice_id]} but is still offered"
    assert voice_id not in {v.id for v in cfg.voices_of(retired.language, listed_only=True)}
    picked = cfg.resolve(retired.language, voice_id, retired.gender)
    assert picked.id != voice_id and picked.listed and picked.language == retired.language and picked.gender == retired.gender
    assert picked.voices.primary.voice != retired.voices.primary.voice


def test_no_other_catalogue_row_points_at_a_retired_provider_voice() -> None:
    cfg = default_config()
    retired_ids = {cfg.catalogue[i].voices.primary.voice for i in RETIRED}
    for v in cfg.catalogue.values():
        if v.id in RETIRED:
            continue
        assert v.voices.primary.voice not in retired_ids and (v.voices.fallback is None or v.voices.fallback.voice not in retired_ids), v.id
