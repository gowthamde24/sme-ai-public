"""Google Contacts, read once (connectors v2, 5 Dec 2026; the owner's "build it if it needs only sensitive scopes"). The People API, ONE read-only permission: `contacts.readonly`.

What is asked of Google: the signed-in person's own contacts, and only three fields of each (name, phone numbers, e-mail addresses): `personFields=names,phoneNumbers,emailAddresses`. No photos, addresses,
birthdays, notes or groups. The permission is requested ONLINE (no refresh token exists), used once, and revoked at Google the moment the contacts are read: nothing of the connection lasts.

The contacts leave here as a vCard text, so the existing Files import (POST lead-imports, kind `vcard`) reads, previews, de-duplicates and takes the consent decision exactly as it does for a phone's own
export; this module never writes a lead. Built and tested with a fake Google; NEVER run against the real one (PROVIDER-WAITING for the OAuth client and, for strangers, Google's verification)."""

# ruff: noqa: E501

from __future__ import annotations

import re
import secrets
import time
import urllib.parse
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

SCOPE = "https://www.googleapis.com/auth/contacts.readonly"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 - an address, not a password
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
PEOPLE = "https://people.googleapis.com/v1/people/me/connections"
PERSON_FIELDS = "names,phoneNumbers,emailAddresses"
PAGE = 1000
MAX_CONTACTS = 5000        # the Files import reads at most 5,000 rows
MAX_TEXT = 550_000         # the Files import takes at most 600,000 characters of text


class ContactsError(Exception):
    """A closed code: revoked (Google no longer accepts it), missing_scope, forbidden, unavailable, bad_response, unreachable."""

    def __init__(self, code: str, status: int = 0) -> None:
        super().__init__(code)
        self.code, self.status = code, status


@dataclass(frozen=True)
class Contact:
    name: str
    phones: tuple[str, ...]
    emails: tuple[str, ...]


@dataclass(frozen=True)
class Grant:
    access_token: str
    scopes: frozenset[str]

    def __repr__(self) -> str:
        return "Grant(<redacted>)"


class ContactsApi(Protocol):
    def authorize_url(self, *, state: str, code_challenge: str, redirect_uri: str) -> str: ...
    def exchange_code(self, code: str, code_verifier: str, redirect_uri: str) -> Grant: ...
    def list_contacts(self, access: str, limit: int = MAX_CONTACTS) -> tuple[list[Contact], bool]:
        """(the contacts, whether there were more than `limit`)."""
        ...
    def revoke(self, token: str) -> None: ...


_ESCAPE = re.compile(r"([\;,])")


def _text(value: str) -> str:
    """One vCard text value: control characters and line breaks dropped, the three special characters escaped."""
    return _ESCAPE.sub(r"\\\1", re.sub(r"[\x00-\x1f\x7f]+", " ", value)).strip()


def to_vcard(contacts: list[Contact]) -> tuple[str, int, bool]:
    """(the vCard text, how many cards it holds, whether it was cut at the size the import reads). A contact with no phone number and no e-mail address is left out: there is nobody to reach."""
    parts: list[str] = []
    size, kept = 0, 0
    for c in contacts:
        if not c.phones and not c.emails:
            continue
        card = ["BEGIN:VCARD", "VERSION:3.0", f"FN:{_text(c.name) or 'No name'}"]
        card += [f"TEL;TYPE=CELL:{_text(p)}" for p in c.phones[:3]]
        card += [f"EMAIL:{_text(e)}" for e in c.emails[:2]]
        card.append("END:VCARD")
        block = "\r\n".join(card) + "\r\n"
        if size + len(block) > MAX_TEXT:
            return "".join(parts), kept, True
        parts.append(block)
        size += len(block)
        kept += 1
    return "".join(parts), kept, False


class HttpContacts:
    def __init__(self, client_id: str, client_secret: str, *, client: httpx.Client | None = None) -> None:
        self._id, self._secret = client_id, client_secret
        self._client = client or httpx.Client(timeout=httpx.Timeout(20.0, connect=5.0), follow_redirects=False)

    def __repr__(self) -> str:
        return "HttpContacts(<redacted>)"

    def authorize_url(self, *, state: str, code_challenge: str, redirect_uri: str) -> str:
        return AUTH_URL + "?" + urllib.parse.urlencode({
            "client_id": self._id, "redirect_uri": redirect_uri, "response_type": "code", "scope": SCOPE, "access_type": "online",
            "state": state, "code_challenge": code_challenge, "code_challenge_method": "S256", "include_granted_scopes": "false",
        })

    def _send(self, method: str, url: str, **kw: Any) -> httpx.Response:
        try:
            r = self._client.request(method, url, **kw)
        except httpx.HTTPError:
            raise ContactsError("unreachable") from None
        if r.status_code in (401,):
            raise ContactsError("revoked", r.status_code)
        if r.status_code == 403:
            raise ContactsError("forbidden", r.status_code)
        if r.status_code == 429 or r.status_code >= 500:
            raise ContactsError("unavailable", r.status_code)
        if r.status_code >= 400:
            raise ContactsError("bad_response", r.status_code)
        return r

    @staticmethod
    def _json(r: httpx.Response) -> dict[str, Any]:
        try:
            body = r.json()
        except ValueError:
            raise ContactsError("bad_response", r.status_code) from None
        if not isinstance(body, dict):
            raise ContactsError("bad_response", r.status_code)
        return body

    def exchange_code(self, code: str, code_verifier: str, redirect_uri: str) -> Grant:
        r = self._send("POST", TOKEN_URL, data={"grant_type": "authorization_code", "code": code, "code_verifier": code_verifier, "redirect_uri": redirect_uri, "client_id": self._id, "client_secret": self._secret})
        body = self._json(r)
        access = body.get("access_token")
        if not isinstance(access, str) or not access:
            raise ContactsError("bad_response", r.status_code)
        return Grant(access, frozenset(str(body.get("scope") or "").split()))

    def list_contacts(self, access: str, limit: int = MAX_CONTACTS) -> tuple[list[Contact], bool]:
        out: list[Contact] = []
        token: str | None = None
        for _ in range(10):
            params = {"personFields": PERSON_FIELDS, "pageSize": str(PAGE), "sortOrder": "LAST_MODIFIED_DESCENDING"}
            if token:
                params["pageToken"] = token
            body = self._json(self._send("GET", PEOPLE, headers={"Authorization": f"Bearer {access}"}, params=params))
            for person in body.get("connections") or []:
                if not isinstance(person, dict):
                    continue
                names = [n.get("displayName") for n in person.get("names") or [] if isinstance(n, dict) and isinstance(n.get("displayName"), str)]
                phones = tuple(str(p.get("value")) for p in person.get("phoneNumbers") or [] if isinstance(p, dict) and p.get("value"))
                emails = tuple(str(e.get("value")) for e in person.get("emailAddresses") or [] if isinstance(e, dict) and e.get("value"))
                if len(out) >= limit:
                    return out, True
                out.append(Contact(str(names[0]) if names else "", phones, emails))
            nxt = body.get("nextPageToken")
            if not isinstance(nxt, str) or not nxt:
                return out, False
            token = nxt
        return out, True

    def revoke(self, token: str) -> None:
        try:
            self._send("POST", REVOKE_URL, data={"token": token})
        except ContactsError as exc:
            if exc.code not in ("bad_response", "revoked"):   # already revoked or unknown: the same result
                raise


class FakeContacts:
    """An in-memory Google for the tests: `contacts` is what the person has; every call is counted; a code that starts with `fake-code-` is accepted."""

    def __init__(self, contacts: list[Contact] | None = None) -> None:
        self.contacts = contacts or []
        self.granted_scopes: frozenset[str] = frozenset({SCOPE})
        self.issued: list[str] = []
        self.revoked: list[str] = []
        self.calls: list[str] = []
        self.fail: dict[str, ContactsError] = {}
        self.clock = time.time

    def __repr__(self) -> str:
        return "FakeContacts()"

    def _call(self, name: str) -> None:
        self.calls.append(name)
        if name in self.fail:
            raise self.fail.pop(name)

    def authorize_url(self, *, state: str, code_challenge: str, redirect_uri: str) -> str:
        self._call("authorize_url")
        return AUTH_URL + "?" + urllib.parse.urlencode({"redirect_uri": redirect_uri, "scope": SCOPE, "access_type": "online", "state": state, "code_challenge": code_challenge})

    def exchange_code(self, code: str, code_verifier: str, redirect_uri: str) -> Grant:
        self._call("exchange_code")
        if not code.startswith("fake-code-") or not code_verifier:
            raise ContactsError("bad_response", 400)
        token = "ya29.fake-" + secrets.token_hex(6)
        self.issued.append(token)
        return Grant(token, self.granted_scopes)

    def list_contacts(self, access: str, limit: int = MAX_CONTACTS) -> tuple[list[Contact], bool]:
        self._call("list_contacts")
        if access not in self.issued or access in self.revoked:
            raise ContactsError("revoked", 401)
        return self.contacts[:limit], len(self.contacts) > limit

    def revoke(self, token: str) -> None:
        self._call("revoke")
        self.revoked.append(token)
