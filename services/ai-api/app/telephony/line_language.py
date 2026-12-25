"""The language an incoming call starts in (25 Dec 2026): the one the shop chose in its assistant settings (`main_language`), else TELEPHONY_INBOUND_LANGUAGE, as the phone service holds it (24 Dec 2026).
The choice travels in the call's sound row (`call_sound_for_call`, migration 20261231998818), which every call reads anyway: no extra read, no later greeting. A row without it (an older database, nothing saved), or with a
language a call cannot be held in, is the fallback. A practice call starts there too, and the app shows it."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from typing import Any, Literal, cast

log = logging.getLogger("app.telephony.line_language")
LineLanguage = Literal["en", "te", "hi", "kn"]
LINE_LANGUAGES = ("en", "te", "hi", "kn")


def shop_language(sound_row: Any, fallback: str) -> str:
    """The shop's own choice from its sound row, or `fallback`."""
    chosen = sound_row.get("main_language") if isinstance(sound_row, dict) else None
    return chosen if isinstance(chosen, str) and chosen in LINE_LANGUAGES else fallback


def read_shop_language(store: Any, tenant_id: uuid.UUID, fallback: str) -> str:
    """The same, read now, for what is not a call being prepared (a call missed because the lines were busy, practice, the app). Blocking; never raises."""
    read = getattr(store, "call_sound", None)
    if read is None:
        return fallback
    try:
        return shop_language(read(tenant_id), fallback)
    except Exception as exc:  # noqa: BLE001 - only the class is logged
        log.warning("shop_language unreadable %s", exc.__class__.__name__)
        return fallback


def line_language(runtime: Any, tenant_id: uuid.UUID | None = None) -> LineLanguage | None:
    """Where this workspace's calls start. None: this system has no phone side (or its language is not one the app offers). Blocking when a workspace is named."""
    service = getattr(runtime, "phone_inbound", None)
    if service is None:
        return None
    language = getattr(service, "language", None)
    if tenant_id is not None:
        language = read_shop_language(getattr(service, "store", None), tenant_id, cast(str, language))
    return cast(LineLanguage, language) if language in LINE_LANGUAGES else None
