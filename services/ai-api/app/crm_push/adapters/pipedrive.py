"""Pipedrive (API token). The person: search (v2), make or change (v2); the note: v1 (notes exist only in v1). Docs: docs/contracts/crm-push.md."""

# ruff: noqa: E501

from __future__ import annotations

import html
import re
import time
from collections.abc import Callable

from app.crm_push.adapters.base import (
    Adapter,
    Outcome,
    Setting,
    Spec,
    default_note_mapping,
    dig,
    done,
    failed,
    first_num,
)
from app.crm_push.fields import Record, has_note, mapped_fields, note_text
from app.crm_push.oauth_tokens import pipedrive_access, pipedrive_base
from app.crm_push.pasted import first_label_under
from app.crm_push.transport import Http

_DOMAIN = re.compile(r"[a-z0-9][a-z0-9-]{0,60}")
_PLAIN = frozenset({"name", "phone", "email"})   # the person's own fields; anything else a business maps is a custom field (its key from Pipedrive)


class Pipedrive(Adapter):
    oauth_variants: tuple[str, ...] = ()
    spec = Spec(
        key="pipedrive", label="Pipedrive", kind="key",
        credentials=(Setting("api_token", "API token", secret=True, help="Pipedrive: your name, Personal preferences, API."),),
        settings=(Setting("domain", "Company domain", help="Paste the address of your Pipedrive (or just the first word of it).", example="mycompany.pipedrive.com"),),
        targets=(("name", "Name"), ("phone", "Phone"), ("email", "Email")),
        default_mapping=default_note_mapping({"name": "name", "phone": "phone", "email": "email", "source": ""}),
        docs=("https://pipedrive.readme.io/docs/core-api-concepts-authentication", "https://developers.pipedrive.com/docs/api/v1/Persons", "https://developers.pipedrive.com/docs/api/v1/Notes", "https://developers.pipedrive.com/docs/api/v1/Users"),
        verify=("where the person's id is in the v2 search answer (data.items[].item.id)", "how a phone number is matched by search (the stored text)", "the key of a custom field for the lead source"),
        setup_steps=("In Pipedrive open your name, Personal preferences, API, and copy your personal API token.", "Your company domain is the first part of your Pipedrive address, before .pipedrive.com."),
    )

    def __init__(self, client_id: str | None = None, client_secret: str | None = None, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._id, self._secret, self._clock = client_id, client_secret, clock

    @property
    def oauth_ready(self) -> bool:
        """The sign-in way exists only once Stack19's own Pipedrive app is registered and its client is configured; the token way stays whatever happens."""
        return bool(self._id and self._secret)

    def _headers_base(self, http: Http, creds: dict[str, str], config: dict[str, str]) -> tuple[dict[str, str], str] | Outcome:
        """The token way: the stored token and the company's own address. The sign-in way (a refresh token is stored): an access token asked for when needed and the address Pipedrive named."""
        if creds.get("refresh_token"):
            token = pipedrive_access(http, self._id, self._secret, creds, self._clock)
            base = pipedrive_base(creds)
            if isinstance(token, Outcome) or base is None:
                return token if isinstance(token, Outcome) else Outcome(False, "config")
            return {"Authorization": f"Bearer {token}"}, base
        return self._h(creds), self._base(config)

    def tidy_settings(self, config: dict[str, str]) -> dict[str, str]:
        label = first_label_under(config.get("domain", ""), "pipedrive.com")   # a pasted Pipedrive address gives the company name
        return {**config, "domain": label.lower()} if label else config

    def check(self, creds: dict[str, str], config: dict[str, str]) -> str | None:
        if creds.get("refresh_token"):   # the sign-in way names the company's address itself: no domain setting
            return None if pipedrive_base(creds) is not None else "config"
        return None if _DOMAIN.fullmatch(config.get("domain", "")) else "config"

    @staticmethod
    def _h(creds: dict[str, str]) -> dict[str, str]:
        return {"x-api-token": creds["api_token"]}

    @staticmethod
    def _base(config: dict[str, str]) -> str:
        return f"https://{config['domain']}.pipedrive.com/api"

    def test(self, http: Http, creds: dict[str, str], config: dict[str, str], mapping: dict[str, str]) -> Outcome:
        hb = self._headers_base(http, creds, config)
        if isinstance(hb, Outcome):
            return hb
        a = http.request("GET", f"{hb[1]}/v1/users/me", headers=hb[0])
        return done("skipped", a.status) if a.ok else failed(a)

    def push(self, http: Http, creds: dict[str, str], config: dict[str, str], mapping: dict[str, str], rec: Record) -> Outcome:
        if not rec.phone and not rec.email:
            return done("skipped")
        hb = self._headers_base(http, creds, config)
        if isinstance(hb, Outcome):
            return hb
        h, base = hb
        fields = mapped_fields(rec, mapping)
        body: dict[str, object] = {}
        if "name" in fields:
            body["name"] = fields.pop("name")
        if "email" in fields:
            body["emails"] = [{"value": fields.pop("email"), "primary": True, "label": "work"}]
        if "phone" in fields:
            body["phones"] = [{"value": fields.pop("phone"), "primary": True, "label": "mobile"}]
        if fields:
            body["custom_fields"] = fields
        term = rec.email or rec.phone
        s = http.request("GET", f"{base}/v2/persons/search", headers=h, query={"term": term, "fields": "email" if rec.email else "phone", "exact_match": "true", "limit": "1"})
        if not s.ok:
            return failed(s)
        person = first_num(dig(s.body, "data", "items", 0, "item", "id"))
        if person:
            a = http.request("PATCH", f"{base}/v2/persons/{person}", headers=h, json_body=body)
            word = "updated"
        else:
            body.setdefault("name", rec.name or rec.phone or rec.email)
            a = http.request("POST", f"{base}/v2/persons", headers=h, json_body=body)
            word = "created"
            person = first_num(dig(a.body, "data", "id")) if a.ok else None
        if not a.ok:
            return failed(a)
        if not person:
            return Outcome(False, "bad_answer", a.status)
        if has_note(rec, mapping):
            content = "<br>".join(html.escape(line) for line in note_text(rec, mapping).split("\n"))
            n = http.request("POST", f"{base}/v1/notes", headers=h, json_body={"content": content, "person_id": int(person)})
            if not n.ok:
                return failed(n)
            word = "noted"
        return done(word, a.status)
