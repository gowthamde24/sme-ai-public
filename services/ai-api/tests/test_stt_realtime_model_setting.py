"""STT_REALTIME_MODEL (2 Dec 2026): live calls and owner talk name the realtime recogniser from one setting; the default is what the code always used."""

# ruff: noqa: E501
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.browser_voice.runtime import BrowserVoice
from app.config import Settings


def test_the_default_is_the_model_the_code_always_used() -> None:
    assert Settings.model_fields["stt_realtime_model"].default == "saaras:v3-realtime"
    assert BrowserVoice.__dataclass_fields__["stt_model"].default == "saaras:v3-realtime"


def test_only_the_two_known_models_are_accepted() -> None:
    for ok in ("saaras:v3-realtime", "saaras:v4"):
        assert Settings(stt_realtime_model=ok).stt_realtime_model == ok
    for bad in ("saaras:v3", "saarika:v2.5", "", "v4"):
        with pytest.raises(ValidationError):
            Settings(stt_realtime_model=bad)  # type: ignore[arg-type]


def test_the_two_call_sites_pass_the_setting_on() -> None:
    from pathlib import Path

    app = Path(__file__).resolve().parents[1] / "app"
    for rel in ("telephony/inbound_routes.py", "browser_voice/routes.py"):
        text = (app / rel).read_text()
        assert "model=bv.stt_model" in text, rel
    assert "stt_model=settings.stt_realtime_model" in (app / "main.py").read_text()
