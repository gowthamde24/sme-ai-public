"""The door to Meta for "Connect with Facebook" (docs/contracts/meta-lead-ads.md piece 3): Facebook Login for Business, the person's Pages, a Page's webhook subscription, one lead and one lead form.
Written from Meta's public documentation; NOT run against Meta. The app here is the SEPARATE Meta app of META_LEADS_APP_ID / _SECRET / _CONFIG_ID, never the WhatsApp app.

A token travels in the Authorization header (the exceptions are Meta's own parameters: the code exchange and `input_token` of debug_token), and every call made with a person's or a Page's token carries
`appsecret_proof`. Nothing here logs an address, a token, a code, a Page's name or a lead: a refusal is a closed word with the HTTP status and Meta's own error numbers (`MetaError`)."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
import time
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from app.lead_sources.meta import LEAD_FIELDS, MetaError

logger = logging.getLogger("app.lead_sources.meta_graph")
logging.getLogger("httpx").setLevel(logging.WARNING)   # its INFO line carries the address, and the address of the code exchange carries the app secret

GRAPH_BASE = "https://graph.facebook.com"
DIALOG_BASE = "https://www.facebook.com"
GRAPH_VERSION = "v25.0"   # the version the WhatsApp client already uses (config.whatsapp_graph_version); check Meta's changelog before the first real call
# Meta's lead retrieval guide, plus pages_manage_metadata for the webhook subscription. Every one is required: a connection missing one is not kept.
REQUIRED_PERMISSIONS = ("leads_retrieval", "pages_show_list", "pages_read_engagement", "pages_manage_ads", "ads_management", "pages_manage_metadata")
ADVERTISE_TASK = "ADVERTISE"
LEADGEN_FIELD = "leadgen"
MESSAGES_FIELD = "messages"   # Instagram messages (instagram_connect.py): one app subscription per Page carries both fields
_ID = re.compile(r"[0-9]{1,32}")
_PAGE_ROUNDS = 5   # at most 500 Pages are listed


@dataclass(frozen=True)
class TokenInfo:
    valid: bool
    app_id: str
    user_id: str = field(repr=False)
    scopes: frozenset[str] = frozenset()
    expires_at: int | None = None   # unix seconds; 0: does not expire; None: Meta did not say
    page_ids: frozenset[str] = field(default=frozenset(), repr=False)   # the Pages this token was granted (granted_page_ids of debug_token `granular_scopes`); empty when Meta names none
    kind: str = ""   # debug_token `type` as a closed word (USER, SYSTEM_USER ...), for the log only


@dataclass(frozen=True)
class MetaPageAccess:
    id: str
    name: str
    token: str = field(repr=False)
    tasks: frozenset[str] = frozenset()

    @property
    def can_advertise(self) -> bool:
        """Lead ads can be read only by a person who may advertise on the Page. When Meta lists no tasks at all it is not guessed: Meta itself then refuses the reads."""
        return not self.tasks or ADVERTISE_TASK in self.tasks


class MetaLeadsApi(Protocol):
    def authorize_url(self, *, state: str, redirect_uri: str) -> str: ...
    def exchange_code(self, code: str, redirect_uri: str) -> str: ...
    def long_lived_token(self, user_token: str) -> str: ...
    def inspect_token(self, token: str) -> TokenInfo: ...
    def pages(self, user_token: str) -> list[MetaPageAccess]: ...
    def page_by_id(self, page_id: str, user_token: str) -> MetaPageAccess | None: ...
    def lead_forms_readable(self, page_id: str, page_token: str) -> bool: ...
    def form_ids(self, page_id: str, page_token: str, limit: int) -> list[str]: ...
    def form_list(self, page_id: str, page_token: str, limit: int) -> list[tuple[str, str]]: ...
    def form_lead_refs(self, form_id: str, page_token: str, since: int, limit: int) -> list[tuple[str, str]]: ...
    def subscribe(self, page_id: str, page_token: str, fields: tuple[str, ...] = (LEADGEN_FIELD,)) -> None: ...
    def is_subscribed(self, page_id: str, page_token: str, field: str = LEADGEN_FIELD) -> bool: ...
    def unsubscribe(self, page_id: str, page_token: str) -> None: ...
    def lead(self, leadgen_id: str, page_token: str) -> dict[str, Any]: ...
    def form(self, form_id: str, page_token: str) -> dict[str, Any]: ...


def reason_of(status: int, error: dict[str, Any]) -> str:
    """The closed word of a refusal: token (the token no longer works), permission, rate (try later), unreachable (Meta's trouble: try again), refused (anything else)."""
    code = error.get("code")
    code = code if isinstance(code, int) and not isinstance(code, bool) else None
    if code in (102, 190):
        return "token"
    if code is not None and (code in (3, 10) or 200 <= code <= 299):
        return "permission"
    if status == 429 or (code is not None and (code in (4, 17, 32, 341, 613) or 80000 <= code <= 80014)):
        return "rate"
    if status >= 500 or code in (1, 2) or error.get("is_transient") is True:
        return "unreachable"
    return "refused"


# the permissions whose targets are Pages (ads_management names ad accounts, so its targets say nothing about a Page)
_PAGE_SCOPES = ("pages_read_engagement", "pages_manage_metadata", "pages_manage_ads", "leads_retrieval")   # Connect with Facebook, exactly as tested on staging (573ba966)
INSTAGRAM_PAGE_SCOPES = (*_PAGE_SCOPES, "pages_messaging")   # only the Instagram connection's token is also held to this one (InstagramGraph.page_scopes)


def _targets(granular: Any, scope: str) -> frozenset[str] | None:
    """The ids debug_token names for one permission, digits only; None when it names none for it."""
    found: set[str] | None = None
    for item in granular if isinstance(granular, list) else []:
        if isinstance(item, dict) and item.get("scope") == scope and isinstance(item.get("target_ids"), list):
            found = (found or set()) | {str(t) for t in item["target_ids"] if isinstance(t, (int, str)) and not isinstance(t, bool) and _ID.fullmatch(str(t))}
    return None if found is None else frozenset(found)


def granted_page_ids(granular: Any, scopes: tuple[str, ...] = _PAGE_SCOPES) -> frozenset[str]:
    """The Pages named under pages_show_list. Naming none there means NO Page (never "any Page"). A Page left out of the targets another Page permission does name is dropped too: one permission's
    targets are never taken to cover another's. A permission listed without targets applies to all, as Meta documents it."""
    listed = _targets(granular, "pages_show_list")
    if listed is None:
        return frozenset()
    for scope in scopes:
        named = _targets(granular, scope)
        if named is not None:
            listed &= named
    return listed


def appsecret_proof(token: str, app_secret: str) -> str:
    return hmac.new(app_secret.encode("utf-8"), token.encode("utf-8"), hashlib.sha256).hexdigest()


def _id(value: str) -> str:
    """An id of Meta's is digits. Anything else never becomes part of an address."""
    if not _ID.fullmatch(value or ""):
        raise MetaError("refused", "bad_id")
    return value


class MetaLeadsGraph:
    page_scopes: tuple[str, ...] = _PAGE_SCOPES   # the permissions whose Page targets must all name a Page for it to count as granted

    def __init__(self, app_id: str, app_secret: str, config_id: str, *, client: httpx.Client | None = None, base_url: str = GRAPH_BASE, version: str = GRAPH_VERSION) -> None:
        self.app_id = app_id
        self._secret = app_secret
        self._config_id = config_id
        self._version = version.strip("/")
        self._base = f"{base_url.rstrip('/')}/{self._version}"
        self._client = client or httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0))

    def __repr__(self) -> str:
        return "MetaLeadsGraph(<app>)"

    def _call(self, step: str, method: str, path: str, *, token: str | None = None, params: dict[str, str] | None = None, proof: bool = True, body_json: dict[str, Any] | None = None) -> dict[str, Any]:
        query = dict(params or {})
        headers = {}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
            if proof:
                query["appsecret_proof"] = appsecret_proof(token, self._secret)
        try:
            response = self._client.request(method, f"{self._base}/{path}", params=query, headers=headers, json=body_json)
        except httpx.HTTPError as exc:
            logger.warning("meta unreachable: step=%s %s", step, exc.__class__.__name__)
            raise MetaError("unreachable") from None
        try:
            body = response.json()
        except ValueError:
            body = None
        if response.is_success and isinstance(body, dict):
            return body
        error: dict[str, Any] = body["error"] if isinstance(body, dict) and isinstance(body.get("error"), dict) else {}
        numbers = " ".join(f"{k}={error[k]}" for k in ("code", "error_subcode") if isinstance(error.get(k), int))
        reason = "unreachable" if response.is_success else reason_of(response.status_code, error)
        logger.warning("meta refused: step=%s reason=%s http=%s %s", step, reason, response.status_code, numbers)
        raise MetaError(reason, f"http={response.status_code} {numbers}".strip())

    @staticmethod
    def _token_of(body: dict[str, Any]) -> str:
        token = body.get("access_token")
        if not isinstance(token, str) or not token:
            raise MetaError("refused", "no_token")
        return token

    def authorize_url(self, *, state: str, redirect_uri: str) -> str:
        """Facebook Login for Business: the configuration (config_id) names the token type, the permissions and the assets, so no scope list is sent."""
        query = {"client_id": self.app_id, "redirect_uri": redirect_uri, "state": state, "config_id": self._config_id, "response_type": "code", "override_default_response_type": "true"}
        return f"{DIALOG_BASE}/{self._version}/dialog/oauth?{urllib.parse.urlencode(query)}"

    def exchange_code(self, code: str, redirect_uri: str) -> str:
        return self._token_of(self._call("exchange", "GET", "oauth/access_token", params={"client_id": self.app_id, "client_secret": self._secret, "redirect_uri": redirect_uri, "code": code}))

    def long_lived_token(self, user_token: str) -> str:
        """The person's token, long-lived. A token that already lasts more than a day (or does not expire) is kept as it is. Page tokens read with a long-lived token do not expire by the hour."""
        info = self.inspect_token(user_token)
        if info.expires_at is not None and (info.expires_at == 0 or info.expires_at > time.time() + 86400):
            return user_token
        return self._token_of(self._call("long_lived", "GET", "oauth/access_token", params={"grant_type": "fb_exchange_token", "client_id": self.app_id, "client_secret": self._secret, "fb_exchange_token": user_token}))

    def inspect_token(self, token: str) -> TokenInfo:
        data = self._call("inspect", "GET", "debug_token", token=f"{self.app_id}|{self._secret}", params={"input_token": token}, proof=False).get("data")
        if not isinstance(data, dict):
            raise MetaError("refused", "no_data")
        scopes = data.get("scopes")
        expires = data.get("expires_at")
        return TokenInfo(valid=data.get("is_valid") is True, app_id=str(data.get("app_id") or ""), user_id=str(data.get("user_id") or ""),
                         scopes=frozenset(str(s) for s in scopes) if isinstance(scopes, list) else frozenset(),
                         expires_at=expires if isinstance(expires, int) and not isinstance(expires, bool) else None, page_ids=granted_page_ids(data.get("granular_scopes"), self.page_scopes),
                         kind=re.sub(r"[^A-Z_]", "", str(data.get("type") or ""))[:20])

    def pages(self, user_token: str) -> list[MetaPageAccess]:
        """The Pages the person shared with this app, each with its own Page token. Paged by cursor (Meta's `next` address would carry the token, so it is not followed)."""
        found: list[MetaPageAccess] = []
        after: str | None = None
        for _ in range(_PAGE_ROUNDS):
            params = {"fields": "id,name,access_token,tasks", "limit": "100"}
            if after:
                params["after"] = after
            body = self._call("pages", "GET", "me/accounts", token=user_token, params=params)
            for item in body.get("data") or []:
                if isinstance(item, dict) and _ID.fullmatch(str(item.get("id") or "")) and isinstance(item.get("access_token"), str) and item["access_token"]:
                    tasks = item.get("tasks")
                    found.append(MetaPageAccess(str(item["id"]), " ".join(str(item.get("name") or "").split())[:200] or str(item["id"]), item["access_token"],
                                                frozenset(str(t) for t in tasks) if isinstance(tasks, list) else frozenset()))
            paging = body.get("paging")
            cursors = paging.get("cursors") if isinstance(paging, dict) and paging.get("next") else None
            after = cursors.get("after") if isinstance(cursors, dict) and isinstance(cursors.get("after"), str) else None
            if not after:
                break
        return found

    def page_by_id(self, page_id: str, user_token: str) -> MetaPageAccess | None:
        """One Page read by its id with the person's token, with that Page's token; None when Meta gives none. The id must come from debug_token of the same token (meta_connect.py), never from a browser.
        The person's tasks on the Page are not read here: Meta itself refuses what they may not do."""
        body = self._call("page", "GET", _id(page_id), token=user_token, params={"fields": "id,name,access_token"})
        token = body.get("access_token")
        if str(body.get("id") or "") != page_id or not isinstance(token, str) or not token:
            return None
        return MetaPageAccess(page_id, " ".join(str(body.get("name") or "").split())[:200] or page_id, token)

    def lead_forms_readable(self, page_id: str, page_token: str) -> bool:
        """Does Meta let this Page token read the Page's lead forms? False for a refusal; anything else that goes wrong is raised."""
        try:
            self._call("lead_access", "GET", f"{_id(page_id)}/leadgen_forms", token=page_token, params={"fields": "id", "limit": "1"})
        except MetaError as exc:
            if exc.reason in ("permission", "refused"):
                return False
            raise
        return True

    def subscribe(self, page_id: str, page_token: str, fields: tuple[str, ...] = (LEADGEN_FIELD,)) -> None:
        """Meta REPLACES the app's field list of a Page: `fields` is everything this business still uses on it."""
        body = self._call("subscribe", "POST", f"{_id(page_id)}/subscribed_apps", token=page_token, params={"subscribed_fields": ",".join(fields)})
        if body.get("success") is not True:
            raise MetaError("refused", "not_subscribed")

    def is_subscribed(self, page_id: str, page_token: str, field: str = LEADGEN_FIELD) -> bool:
        """Is OUR app still sent this Page's leads (or, with `field`, its messages)?"""
        body = self._call("subscriptions", "GET", f"{_id(page_id)}/subscribed_apps", token=page_token)
        return any(isinstance(a, dict) and str(a.get("id") or "") == self.app_id and field in (a.get("subscribed_fields") or []) for a in body.get("data") or [])

    def unsubscribe(self, page_id: str, page_token: str) -> None:
        self._call("unsubscribe", "DELETE", f"{_id(page_id)}/subscribed_apps", token=page_token)

    def form_ids(self, page_id: str, page_token: str, limit: int) -> list[str]:
        """The ids of a Page's lead forms, one page of at most `limit`."""
        body = self._call("forms", "GET", f"{_id(page_id)}/leadgen_forms", token=page_token, params={"fields": "id", "limit": str(limit)})
        return [str(f["id"]) for f in body.get("data") or [] if isinstance(f, dict) and _ID.fullmatch(str(f.get("id") or ""))][:limit]

    def form_list(self, page_id: str, page_token: str, limit: int) -> list[tuple[str, str]]:
        """(id, name) of a Page's lead forms, one page of at most `limit`: the form's name is what the person gave it, shown to the owner, never a lead's answer."""
        body = self._call("forms", "GET", f"{_id(page_id)}/leadgen_forms", token=page_token, params={"fields": "id,name", "limit": str(limit)})
        return [(str(f["id"]), str(f.get("name") or "")[:120]) for f in body.get("data") or [] if isinstance(f, dict) and _ID.fullmatch(str(f.get("id") or ""))][:limit]

    def form_lead_refs(self, form_id: str, page_token: str, since: int, limit: int) -> list[tuple[str, str]]:
        """(lead id, creation time as Meta writes it) of a form's leads made after `since` (unix seconds). ONLY these two fields are asked for: no answer, name or number comes back."""
        filtering = json.dumps([{"field": "time_created", "operator": "GREATER_THAN", "value": since}], separators=(",", ":"))
        body = self._call("form_leads", "GET", f"{_id(form_id)}/leads", token=page_token, params={"fields": "id,created_time", "filtering": filtering, "limit": str(limit)})
        return [(str(r["id"]), str(r.get("created_time") or "")) for r in body.get("data") or [] if isinstance(r, dict) and re.fullmatch(r"[0-9]{1,30}", str(r.get("id") or ""))][:limit]

    def lead(self, leadgen_id: str, page_token: str) -> dict[str, Any]:
        return self._call("lead", "GET", _id(leadgen_id), token=page_token, params={"fields": LEAD_FIELDS})

    def form(self, form_id: str, page_token: str) -> dict[str, Any]:
        return self._call("form", "GET", _id(form_id), token=page_token, params={"fields": "legal_content"})
