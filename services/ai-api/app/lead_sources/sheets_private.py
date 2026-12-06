"""A PRIVATE Google Sheet, read by sharing it with OUR address (connectors v2, docs/contracts/connectors-v2.md; the planner's decision of 5 Dec 2026).

The shop shares its sheet (Viewer is enough) with the address of a Google SERVICE ACCOUNT of ours; we read it with that account's own token. No Google sign-in screen, no app review. The key of the service
account is a SECRET the owner makes in our Google Cloud project (docs: reports/connectors-v2-owner-steps.md): it comes from the settings as a secret value, is never logged, shown or stored by us. Without it
nothing here is built: `from_key(None)` is None and the card stays hidden.

NOTHING from a sheet is trusted: the rows become CSV bytes and go through the same strict reader as an uploaded file. Only googleapis.com is ever contacted, over https. Built and tested with a fake Google; never run
against the real one (PROVIDER-WAITING for the key)."""

# ruff: noqa: E501

from __future__ import annotations

import csv
import io
import json
import re
import time
from typing import Any
from urllib.parse import quote

import httpx
import jwt

from app.lead_sources.sheets import MAX_BYTES, SheetError, SheetFetcher, SheetRef

OAUTH_ENDPOINT = "https://oauth2.googleapis.com/token"
SHEETS_API = "https://sheets.googleapis.com/v4/spreadsheets"
SCOPE = "https://www.googleapis.com/auth/spreadsheets.readonly"
_EMAIL = re.compile(r"[A-Za-z0-9._-]{1,100}@[A-Za-z0-9.-]{1,100}\.iam\.gserviceaccount\.com")
MAX_ROWS = 20_000


class ServiceAccountSheets:
    """Reads a sheet that was shared with the service account. `address` is what the shop is told to share with."""

    def __init__(self, email: str, private_key: str, *, client: httpx.Client | None = None, clock: Any = time.time) -> None:
        if not _EMAIL.fullmatch(email):
            raise ValueError("not a service account address")
        self.address = email
        self._key, self._clock = private_key, clock
        self._client = client or httpx.Client(timeout=httpx.Timeout(20.0, connect=5.0), follow_redirects=False)
        self._access: tuple[str, float] | None = None

    def __repr__(self) -> str:
        return "ServiceAccountSheets(<redacted>)"

    @classmethod
    def from_key(cls, key_json: str | None, *, client: httpx.Client | None = None) -> ServiceAccountSheets | None:
        """From the key file's text (the secret). Anything that does not look like a service account key is None: the feature stays off."""
        if not key_json:
            return None
        try:
            data = json.loads(key_json)
            email, key = str(data["client_email"]), str(data["private_key"])
            return cls(email, key, client=client) if data.get("type") == "service_account" else None
        except (ValueError, KeyError, TypeError):
            return None

    def _token(self) -> str:
        now = self._clock()
        if self._access is not None and self._access[1] > now + 60:
            return self._access[0]
        claims = {"iss": self.address, "scope": SCOPE, "aud": OAUTH_ENDPOINT, "iat": int(now), "exp": int(now) + 3000}
        try:
            assertion = jwt.encode(claims, self._key, algorithm="RS256")
            r = self._client.post(OAUTH_ENDPOINT, data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion})
        except (httpx.HTTPError, jwt.PyJWTError, ValueError):
            raise SheetError("unreachable") from None
        token = r.json().get("access_token") if r.status_code == 200 else None
        if not isinstance(token, str) or not token:
            raise SheetError("unreachable")
        self._access = (token, now + 3000)
        return token

    def _get(self, url: str) -> dict[str, Any]:
        if not url.startswith(SHEETS_API + "/"):
            raise SheetError("unreachable")
        try:
            r = self._client.get(url, headers={"Authorization": f"Bearer {self._token()}"})
        except httpx.HTTPError:
            raise SheetError("unreachable") from None
        if r.status_code in (401, 403):
            raise SheetError("sheet_not_public")   # not shared with our address
        if r.status_code == 404:
            raise SheetError("sheet_not_found")
        if r.status_code == 400 and "not supported for this document" in r.text:
            raise SheetError("not_a_sheet")        # an Excel file in Drive, not a Google Sheet
        if r.status_code != 200:
            raise SheetError("unreachable")
        try:
            body = r.json()
        except ValueError:
            raise SheetError("unreachable") from None
        if not isinstance(body, dict):
            raise SheetError("unreachable")
        return body

    def fetch(self, ref: SheetRef) -> bytes:
        if ref.published:
            raise SheetError("sheet_not_public")   # a "publish to the web" link has no file id to share
        meta = self._get(f"{SHEETS_API}/{ref.sheet_id}?fields=sheets.properties(sheetId,title)")
        sheets: list[dict[str, Any]] = [s["properties"] for s in meta.get("sheets") or [] if isinstance(s, dict) and isinstance(s.get("properties"), dict)]
        chosen = next((p for p in sheets if str(p.get("sheetId")) == ref.gid), None) if ref.gid is not None else (sheets[0] if sheets else None)
        if chosen is None or not isinstance(chosen.get("title"), str):
            raise SheetError("sheet_not_found")
        title = quote("'" + chosen["title"].replace("'", "''") + "'", safe="")
        values = self._get(f"{SHEETS_API}/{ref.sheet_id}/values/{title}?majorDimension=ROWS&valueRenderOption=FORMATTED_VALUE")
        out = io.StringIO()
        writer = csv.writer(out)
        for n, row in enumerate(values.get("values") or []):
            if n >= MAX_ROWS:
                raise SheetError("too_large")
            writer.writerow([str(cell) for cell in row] if isinstance(row, list) else [])
        data = out.getvalue().encode("utf-8")
        if len(data) > MAX_BYTES:
            raise SheetError("too_large")
        return data


class PublicThenPrivate:
    """Tries the open way first (anyone with the link, or published); only a sheet that is NOT open is tried with the service account. An open sheet never costs a key use."""

    def __init__(self, public: SheetFetcher, private: SheetFetcher | None) -> None:
        self._public, self._private = public, private

    def fetch(self, ref: SheetRef) -> bytes:
        try:
            return self._public.fetch(ref)
        except SheetError as exc:
            if exc.code != "sheet_not_public" or self._private is None:
                raise
        return self._private.fetch(ref)
