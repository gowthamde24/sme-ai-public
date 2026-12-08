"""Access tokens for the tools a business can connect by signing in (HubSpot, Pipedrive): an access token is asked for from the stored refresh token when needed and kept in memory for its life, never logged.
A refresh answer that carries a NEW refresh token replaces the one in the keys the caller gave (the caller writes the keys back: service.save_rotated); `invalid_grant` is the closed reason `auth` (the business connects again).
Pure: the HTTP client is given."""

# ruff: noqa: E501

from __future__ import annotations

import base64
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

from app.crm_push.adapters.base import Outcome, dig, failed, host_ok
from app.crm_push.adapters.oauth import _cached, _remember
from app.crm_push.transport import Http

HUBSPOT_TOKEN = "https://api.hubspot.com/oauth/v3/token"  # noqa: S105 - an address, not a secret
PIPEDRIVE_TOKEN = "https://oauth.pipedrive.com/oauth/token"  # noqa: S105 - an address, not a secret
PIPEDRIVE_API_SUFFIX = (".pipedrive.com",)


def pipedrive_base(creds: dict[str, str]) -> str | None:
    """The company's API address Pipedrive named at the sign-in (https only, a pipedrive.com host), or None."""
    parts = urlsplit(creds.get("api_domain", ""))
    host = parts.hostname or ""
    return f"https://{host}/api" if parts.scheme == "https" and host_ok(host, PIPEDRIVE_API_SUFFIX) and not parts.port else None


def _dead(answer: Any) -> bool:
    return answer.status in (400, 401) and dig(answer.body, "error") in ("invalid_grant", "invalid_token", "unauthorized_client") or answer.status == 401


def hubspot_access(http: Http, client_id: str | None, client_secret: str | None, creds: dict[str, str], clock: Callable[[], float]) -> str | Outcome:
    if not client_id or not client_secret or not creds.get("refresh_token"):
        return Outcome(False, "config")
    now = clock()
    key = f"hs:{creds['refresh_token']}"
    got = _cached(key, now)
    if got:
        return got
    a = http.request("POST", HUBSPOT_TOKEN, form={"grant_type": "refresh_token", "client_id": client_id, "client_secret": client_secret, "refresh_token": creds["refresh_token"]})
    if _dead(a):
        return Outcome(False, "auth", a.status)   # revoked (the app was uninstalled in HubSpot) or the token is not ours any more
    token = dig(a.body, "access_token")
    if not a.ok or not isinstance(token, str) or not token:
        return failed(a) if not a.ok else Outcome(False, "auth", a.status)
    rotated = dig(a.body, "refresh_token")
    if isinstance(rotated, str) and rotated and rotated != creds["refresh_token"]:
        creds["refresh_token"] = rotated
        key = f"hs:{rotated}"
    ttl = dig(a.body, "expires_in")
    _remember(key, token, float(ttl) if isinstance(ttl, int | float) else 1800.0, now)
    return token


def pipedrive_access(http: Http, client_id: str | None, client_secret: str | None, creds: dict[str, str], clock: Callable[[], float]) -> str | Outcome:
    if not client_id or not client_secret or not creds.get("refresh_token") or pipedrive_base(creds) is None:
        return Outcome(False, "config")
    now = clock()
    key = f"pd:{creds['refresh_token']}"
    got = _cached(key, now)
    if got:
        return got
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    a = http.request("POST", PIPEDRIVE_TOKEN, headers={"Authorization": f"Basic {basic}"}, form={"grant_type": "refresh_token", "refresh_token": creds["refresh_token"]})
    if _dead(a):
        return Outcome(False, "auth", a.status)   # not used for 60 days, or the app was removed in Pipedrive
    token = dig(a.body, "access_token")
    if not a.ok or not isinstance(token, str) or not token:
        return failed(a) if not a.ok else Outcome(False, "auth", a.status)
    rotated = dig(a.body, "refresh_token")
    if isinstance(rotated, str) and rotated and rotated != creds["refresh_token"]:
        creds["refresh_token"] = rotated   # Pipedrive sends the same one back with a longer life; a new one would be saved like Salesforce's
        key = f"pd:{rotated}"
    domain = dig(a.body, "api_domain")
    if isinstance(domain, str) and domain != creds.get("api_domain") and pipedrive_base({"api_domain": domain}) is not None:
        creds["api_domain"] = domain
    ttl = dig(a.body, "expires_in")
    _remember(key, token, float(ttl) if isinstance(ttl, int | float) else 3600.0, now)
    return token
