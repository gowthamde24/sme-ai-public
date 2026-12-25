"""The language every incoming call on this system starts in (24 Dec 2026): TELEPHONY_INBOUND_LANGUAGE, as the phone service holds it. A practice call starts there too, and the app shows it."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any, Literal, cast

LineLanguage = Literal["en", "te", "hi", "kn"]
LINE_LANGUAGES = ("en", "te", "hi", "kn")


def line_language(runtime: Any) -> LineLanguage | None:
    """None: this system has no phone side (or its language is not one the app offers)."""
    service = getattr(runtime, "phone_inbound", None)
    language = getattr(service, "language", None)
    return cast(LineLanguage, language) if language in LINE_LANGUAGES else None
