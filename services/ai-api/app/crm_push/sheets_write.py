"""Results into a Google Sheet WITHOUT a script (connectors v2, docs/contracts/connectors-v2.md; the planner's order of 5 Dec 2026).

The shop shares its sheet as EDITOR with the address of a Google SERVICE ACCOUNT of ours; we add one row per event through the Sheets API with that account's own token. No Apps Script, no Google
sign-in screen, no app review. The key file of the service account is a SECRET the owner makes in our Google Cloud project (reports/connectors-v2-owner-steps.md): it comes from the settings, is never
logged, shown or stored by us, and without it nothing here exists: `SheetWriter.from_key(None)` is None and the card for this way stays hidden (`describe` shows it only when the writer exists).

Everything goes through the same guarded client as every other connector (https, public addresses only, no redirect, small bodies). Only googleapis.com is ever contacted.
Cells are written as RAW text (valueInputOption=RAW): a lead's name that starts with "=" is stored as the text it is, never run as a formula.
Built and tested with a fake Google; NEVER run against the real one (PROVIDER-WAITING for the key). Open points to verify with a real account are listed in `VERIFY`."""

# ruff: noqa: E501

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

import jwt

from app.crm_push.adapters.base import Outcome, dig, done, failed
from app.crm_push.transport import Answer, Http
from app.lead_sources.sheets import SheetError, SheetRef, parse_sheet_url

OAUTH_ENDPOINT = "https://oauth2.googleapis.com/token"
SHEETS_API = "https://sheets.googleapis.com/v4/spreadsheets"
SCOPE = "https://www.googleapis.com/auth/spreadsheets"   # write; the READER of private sheets keeps the read-only scope
_EMAIL = re.compile(r"[A-Za-z0-9._-]{1,100}@[A-Za-z0-9.-]{1,100}\.iam\.gserviceaccount\.com")
MAX_COLUMNS = 60          # a results sheet is a few columns; more is a sheet that is not ours to fill
REF_WINDOW = 5000         # the Ref column is read down to this row to see whether the event is already there
TOKEN_S = 3000

VERIFY = (
    "that a sheet shared only as Viewer is noticed: the test reads the sheet, only the first row written tells Editor from Viewer (403 reads as 'auth')",
    "that values:append with RAW and INSERT_ROWS lands under the last row of a table that has empty grid rows below it",
    "the duplicate check reads the Ref column down to row 5000; a longer sheet is appended to without that check",
    "the Sheets write limit per minute (documented per project and per user; a 429 reads as rate_limited and is retried by the usual schedule)",
)


def column_letters(n: int) -> str:
    """1 -> A, 27 -> AA."""
    out = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def quoted(title: str, cells: str = "") -> str:
    """A tab name (and optionally the cells in it) as it goes into an A1 range inside an address: 'My tab'!A1:C1."""
    return quote("'" + title.replace("'", "''") + "'" + (("!" + cells) if cells else ""), safe="")


class SheetWriter:
    """Adds rows to a sheet that was shared with the service account as Editor. `address` is what the shop is told to share with."""

    def __init__(self, email: str, private_key: str, *, clock: Callable[[], float] = time.time) -> None:
        if not _EMAIL.fullmatch(email):
            raise ValueError("not a service account address")
        self.address = email
        self._key, self._clock = private_key, clock
        self._access: tuple[str, float] | None = None

    def __repr__(self) -> str:
        return "SheetWriter(<redacted>)"

    @classmethod
    def from_key(cls, key_json: str | None, *, clock: Callable[[], float] = time.time) -> SheetWriter | None:
        """From the key file's text (the secret). Anything that does not look like a service account key is None: the feature stays off."""
        if not key_json:
            return None
        try:
            data = json.loads(key_json)
            email, key = str(data["client_email"]), str(data["private_key"])
            return cls(email, key, clock=clock) if data.get("type") == "service_account" else None
        except (ValueError, KeyError, TypeError):
            return None

    @staticmethod
    def check_link(link: str) -> str | None:
        """None when the address is a Google Sheets address with a file id (a 'published to the web' link has none to share), else 'config'. No network."""
        try:
            ref = parse_sheet_url(link)
        except SheetError:
            return "config"
        return "config" if ref.published else None

    # ---- the token ------------------------------------------------------------------------------------------------------------------------------------
    def _token(self, http: Http) -> str | Outcome:
        now = self._clock()
        if self._access is not None and self._access[1] > now + 60:
            return self._access[0]
        claims = {"iss": self.address, "scope": SCOPE, "aud": OAUTH_ENDPOINT, "iat": int(now), "exp": int(now) + TOKEN_S}
        try:
            assertion = jwt.encode(claims, self._key, algorithm="RS256")
        except (jwt.PyJWTError, ValueError):
            return Outcome(False, "no_secret")   # the key file is not a usable key
        a = http.request("POST", OAUTH_ENDPOINT, form={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion})
        token = dig(a.body, "access_token") if a.ok else None
        if not isinstance(token, str) or not token:
            if a.status == 400:
                return Outcome(False, "auth", 400)   # invalid_grant: the key was deleted or the account is switched off
            return failed(a) if not a.ok else Outcome(False, "bad_answer", a.status)
        self._access = (token, now + TOKEN_S)
        return token

    def _call(self, http: Http, token: str, method: str, url: str, *, query: dict[str, str] | None = None, body: Any = None) -> Answer:
        return http.request(method, url, headers={"Authorization": f"Bearer {token}"}, query=query, json_body=body)

    # ---- the tab ----------------------------------------------------------------------------------------------------------------------------------------
    def _tab(self, http: Http, token: str, ref: SheetRef) -> str | Outcome:
        a = self._call(http, token, "GET", f"{SHEETS_API}/{ref.sheet_id}", query={"fields": "sheets.properties(sheetId,title)"})
        if not a.ok:
            return failed(a)
        tabs = [p for s in (dig(a.body, "sheets") or []) if isinstance(s, dict) and isinstance(p := s.get("properties"), dict) and isinstance(p.get("title"), str)]
        chosen = next((p for p in tabs if str(p.get("sheetId")) == ref.gid), None) if ref.gid is not None else (tabs[0] if tabs else None)
        if chosen is None:
            return Outcome(False, "not_found", a.status)
        return str(chosen["title"])

    # ---- what the adapter calls ------------------------------------------------------------------------------------------------------------------------
    def test(self, http: Http, link: str) -> Outcome:
        """Reads the sheet (a harmless GET). Shared at all, and the key works, is proven here; Editor rights are only seen by the first row (see VERIFY)."""
        try:
            ref = parse_sheet_url(link)
        except SheetError:
            return Outcome(False, "config")
        token = self._token(http)
        if isinstance(token, Outcome):
            return token
        tab = self._tab(http, token, ref)
        return tab if isinstance(tab, Outcome) else done("skipped", 200)

    def append(self, http: Http, link: str, values: dict[str, str], ref_column: str, ref_value: str) -> Outcome:
        """One row for one event: the columns the mapping names (added to the header row when missing), nothing written twice (the Ref column is checked first)."""
        try:
            ref = parse_sheet_url(link)
        except SheetError:
            return Outcome(False, "config")
        if ref.published or not values or len(values) > MAX_COLUMNS:
            return Outcome(False, "config")
        token = self._token(http)
        if isinstance(token, Outcome):
            return token
        tab = self._tab(http, token, ref)
        if isinstance(tab, Outcome):
            return tab
        values_url = f"{SHEETS_API}/{ref.sheet_id}/values/"
        head = self._call(http, token, "GET", values_url + quoted(tab, "1:1"))
        if not head.ok:
            return failed(head)
        rows = dig(head.body, "values")
        header = [str(c) for c in rows[0]] if isinstance(rows, list) and rows and isinstance(rows[0], list) else []
        added = [name for name in values if name not in header]
        if added:
            header = header + added
            if len(header) > MAX_COLUMNS:
                return Outcome(False, "config")
            put = self._call(http, token, "PUT", values_url + quoted(tab, "A1:" + column_letters(len(header)) + "1") + "?valueInputOption=RAW", body={"values": [header]})
            if not put.ok:
                return failed(put)
        if ref_value and ref_column in header:
            col = column_letters(header.index(ref_column) + 1)
            seen = self._call(http, token, "GET", values_url + quoted(tab, f"{col}2:{col}{REF_WINDOW + 1}"), query={"majorDimension": "COLUMNS"})
            if seen.ok:
                column = dig(seen.body, "values", 0)
                if isinstance(column, list) and ref_value in (str(c) for c in column):
                    return done("skipped", seen.status)
            elif seen.status in (401, 403, 404):
                return failed(seen)
            # any other answer (too big to read, a hiccup): the row is appended without the check; losing a lead is worse than a rare second row
        row = [values.get(name, "") for name in header]
        out = self._call(http, token, "POST", values_url + quoted(tab) + ":append?valueInputOption=RAW&insertDataOption=INSERT_ROWS", body={"majorDimension": "ROWS", "values": [row]})
        return Outcome(True, "appended", out.status) if out.ok else failed(out)
