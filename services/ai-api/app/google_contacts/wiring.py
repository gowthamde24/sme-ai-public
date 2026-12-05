"""Builds the Google Contacts service from the settings. None unless GOOGLE_CONTACTS_IMPORT=on AND everything it needs is there: the OAuth client (the same one as Google Calendar), the workspace secret
store, a key for the state, our public https address and the web's address. Anything missing: None, and every route answers 404; the rest of the app is unaffected."""

# ruff: noqa: E501

from __future__ import annotations

import logging
from typing import Any

from app.config import Settings
from app.crm_push.oauth_connect import Signer
from app.google_calendar.wiring import _store, _web_base
from app.google_contacts.google import HttpContacts
from app.google_contacts.service import GoogleContactsService

logger = logging.getLogger("app.google_contacts.wiring")


def build_google_contacts(settings: Settings, workspace_secrets: Any = None) -> GoogleContactsService | None:
    if settings.google_contacts_import != "on":
        return None
    cid = settings.google_oauth_client_id.get_secret_value().strip() if settings.google_oauth_client_id else ""
    secret = settings.google_oauth_client_secret.get_secret_value().strip() if settings.google_oauth_client_secret else ""
    store = _store(settings, workspace_secrets)
    base = (settings.public_base_url or "").strip().rstrip("/")
    web = _web_base(settings)
    key = store[1] if store is not None else b""
    if not (cid and secret) or store is None or not base.startswith("https://") or not web or len(key) < 16:
        logger.warning("GOOGLE_CONTACTS_IMPORT is on but something it needs is missing (the OAuth client, the secret store, PUBLIC_BASE_URL, the state key): the routes answer 404")
        return None
    return GoogleContactsService(HttpContacts(cid, secret), store[0], Signer(key), public_base_url=base, web_base_url=web)
