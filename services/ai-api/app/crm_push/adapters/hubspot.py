"""HubSpot (private app access token), CRM API v3. Docs: docs/contracts/crm-push.md (section HubSpot). Find the contact (email, then phone), make or change it, add a note linked to it."""

# ruff: noqa: E501

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, datetime

from app.crm_push.adapters.base import (
    Adapter,
    Outcome,
    PullPage,
    PullRow,
    Setting,
    Spec,
    default_note_mapping,
    dig,
    done,
    failed,
    first_num,
)
from app.crm_push.fields import Record, has_note, mapped_fields, note_text, phone_ten, split_name
from app.crm_push.oauth_tokens import hubspot_access
from app.crm_push.transport import Http

BASE = "https://api.hubapi.com"
NOTE_TO_CONTACT = 202   # HubSpot-defined association type: note to contact


PULL_PAGE = 100   # HubSpot's search page; two pages (200 contacts) are read at most in one go
_PULL_PROPS = ["firstname", "lastname", "phone", "mobilephone", "email", "createdate"]


def _hubspot_row(item: object) -> PullRow | None:
    ext, props = dig(item, "id"), dig(item, "properties")
    created = dig(props, "createdate")
    if not isinstance(ext, str | int) or not isinstance(created, str):
        return None
    try:
        datetime.fromisoformat(created)
    except ValueError:
        return None
    first, last = dig(props, "firstname"), dig(props, "lastname")
    email = dig(props, "email")
    email = email.strip() if isinstance(email, str) and email.strip() else None
    name = " ".join(str(x).strip() for x in (first, last) if isinstance(x, str) and x.strip()) or (email or "Contact")
    phone = next((str(v).strip() for v in (dig(props, "phone"), dig(props, "mobilephone")) if isinstance(v, str) and v.strip()), None)
    return PullRow(str(ext), name[:200], phone, email, created)


class HubSpot(Adapter):
    can_pull = True   # new contacts can be brought in FROM HubSpot (docs/contracts/crm-push.md, lead pull). HubSpot has no 'lead' type: the contacts CREATED after the switch-on (or the shop's own back-days)

    oauth_variants: tuple[str, ...] = ("eu",)   # 'My HubSpot is in Europe': the sign-in starts on app-eu1.hubspot.com
    spec = Spec(
        key="hubspot", label="HubSpot", kind="key",
        credentials=(Setting("token", "HubSpot access token", secret=True, help="From a HubSpot private app you already have, or from a service key. Give it the contacts and notes permissions."),),
        targets=(("firstname", "First name"), ("lastname", "Last name"), ("email", "Email"), ("phone", "Phone"), ("mobilephone", "Mobile phone"), ("hs_lead_status", "Lead status"), ("company", "Company")),
        default_mapping=default_note_mapping({"name": "firstname", "phone": "phone", "email": "email", "source": ""}),
        docs=("https://developers.hubspot.com/docs/apps/developer-platform/build-apps/authentication/account-service-keys", "https://developers.hubspot.com/changelog/legacy-private-app-creation-sunset", "https://developers.hubspot.com/docs/apps/legacy-apps/private-apps/overview", "https://developers.hubspot.com/docs/api-reference/crm-contacts-v3/search/post-crm-v3-objects-contacts-search",
              "https://developers.hubspot.com/docs/api-reference/crm-contacts-v3/basic/post-crm-v3-objects-contacts", "https://developers.hubspot.com/docs/api/crm/notes"),
        verify=("that a SERVICE KEY works with this adapter on a free account (a public beta; a third-party tool reports it works as a Bearer token in a private-app field, which is not proof for us)", "the exact scope names for notes", "the phone search property (hs_searchable_calculated_phone_number)", "where to keep the lead source (a custom contact property)"),
        setup_steps=(
            "If your HubSpot already has a private app (Settings, Integrations, Legacy apps: it used to be called Private Apps), open it and copy its access token. HubSpot stopped letting anyone make new ones (new accounts since 28 September 2026, older accounts since 26 October 2026), but the ones that exist still work.",
            # internal (audit 22 Dec, item 23: never on the card): a service key is a public beta and we have NOT tried one with Stack19 on a real HubSpot account yet; Test tells at once whether it works
            "With none, make a service key, HubSpot's newer way (it is still a public beta). In HubSpot's settings look for Service keys, make one and give it the permissions to read and write contacts and to write notes. Press Test: it tells you at once whether it works.",
            "Copy the token (or the key) and paste it here. Keep it secret: anyone who has it can read your contacts.",
        ),
    )

    # the card's steps while the sign-in way exists (registry.describe): only "press Connect, sign in, say yes"; the key steps above stay for "use a key instead" and for a server without the sign-in
    oauth_steps: tuple[str, ...] = ("Press Connect with HubSpot, sign in to your HubSpot account and say yes when it asks.",)

    def __init__(self, client_id: str | None = None, client_secret: str | None = None, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._id, self._secret, self._clock = client_id, client_secret, clock

    @property
    def oauth_ready(self) -> bool:
        """The sign-in way exists only once Stack19's own HubSpot app is registered and its client is configured; the key way stays whatever happens."""
        return bool(self._id and self._secret)

    def _headers(self, http: Http, creds: dict[str, str]) -> dict[str, str] | Outcome:
        """The key way: the stored token. The sign-in way (a refresh token is stored): a short-lived access token asked for when needed."""
        if creds.get("refresh_token"):
            token = hubspot_access(http, self._id, self._secret, creds, self._clock)
            return token if isinstance(token, Outcome) else {"Authorization": f"Bearer {token}"}
        return self._h(creds)

    @staticmethod
    def _h(creds: dict[str, str]) -> dict[str, str]:
        return {"Authorization": f"Bearer {creds['token']}"}

    def test(self, http: Http, creds: dict[str, str], config: dict[str, str], mapping: dict[str, str]) -> Outcome:
        h = self._headers(http, creds)
        if isinstance(h, Outcome):
            return h
        a = http.request("GET", f"{BASE}/crm/v3/objects/contacts", headers=h, query={"limit": "1"})
        return done("skipped", a.status) if a.ok else failed(a)

    def pull(self, http: Http, creds: dict[str, str], config: dict[str, str], since: datetime) -> PullPage | Outcome:
        """The contacts CREATED in HubSpot at or after `since` (the boundary moment is read again on purpose: the database never imports a remote id twice and a person already here is skipped), oldest first, at
        most 200 (two pages of 100). Needs only the contacts READ scope the Test already uses. The search is eventually consistent by a few seconds; a contact that shows up late behind a newer one would be missed:
        accepted and written down in the contract."""
        h = self._headers(http, creds)
        if isinstance(h, Outcome):
            return h
        found: list[PullRow] = []
        after: str | None = None
        for _ in range(2):
            body: dict[str, object] = {
                "filterGroups": [{"filters": [{"propertyName": "createdate", "operator": "GTE", "value": str(int(since.timestamp() * 1000))}]}],
                "sorts": [{"propertyName": "createdate", "direction": "ASCENDING"}],
                "properties": _PULL_PROPS, "limit": PULL_PAGE,
            }
            if after:
                body["after"] = after
            a = http.request("POST", f"{BASE}/crm/v3/objects/contacts/search", headers=h, json_body=body)
            if not a.ok:
                return failed(a)
            results = dig(a.body, "results")
            if not isinstance(results, list) or not results:
                break
            found.extend(r for r in (_hubspot_row(item) for item in results) if r is not None)
            nxt = dig(a.body, "paging", "next", "after")
            if not isinstance(nxt, str | int) or len(results) < PULL_PAGE:
                break
            after = str(nxt)
        found.sort(key=lambda r: (datetime.fromisoformat(r.created_at), r.ext_id))
        return PullPage(tuple(found[:200]), more=len(found) >= 200)

    def _find(self, http: Http, h: dict[str, str], rec: Record) -> tuple[str | None, Outcome | None]:
        groups = []
        if rec.email:
            groups.append({"filters": [{"propertyName": "email", "operator": "EQ", "value": rec.email}]})
        if rec.phone:
            groups.append({"filters": [{"propertyName": "hs_searchable_calculated_phone_number", "operator": "EQ", "value": phone_ten(rec.phone)}]})
        a = http.request("POST", f"{BASE}/crm/v3/objects/contacts/search", headers=h, json_body={"filterGroups": groups, "properties": ["email"], "limit": 1})
        if not a.ok:
            return None, failed(a)
        return first_num(dig(a.body, "results", 0, "id")), None

    def push(self, http: Http, creds: dict[str, str], config: dict[str, str], mapping: dict[str, str], rec: Record) -> Outcome:
        if not rec.phone and not rec.email:
            return done("skipped")
        props = mapped_fields(rec, mapping)
        if mapping.get("name") == "firstname" and rec.name:
            first, last = split_name(rec.name)
            props["firstname"] = first
            if last:
                props["lastname"] = last
        h = self._headers(http, creds)
        if isinstance(h, Outcome):
            return h
        contact_id, bad = self._find(http, h, rec)
        if bad:
            return bad
        if contact_id:
            a = http.request("PATCH", f"{BASE}/crm/v3/objects/contacts/{contact_id}", headers=h, json_body={"properties": props})
            word = "updated"
        else:
            a = http.request("POST", f"{BASE}/crm/v3/objects/contacts", headers=h, json_body={"properties": props, "associations": []})
            word = "created"
            contact_id = first_num(dig(a.body, "id")) if a.ok else None
        if not a.ok:
            return failed(a)
        if not contact_id:
            return Outcome(False, "bad_answer", a.status)
        if has_note(rec, mapping):
            n = http.request("POST", f"{BASE}/crm/v3/objects/notes", headers=h, json_body={
                "properties": {"hs_timestamp": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "hs_note_body": note_text(rec, mapping)},
                "associations": [{"to": {"id": int(contact_id)}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": NOTE_TO_CONTACT}]}]})
            if not n.ok:
                return failed(n)
            word = "noted"
        return done(word, a.status)
