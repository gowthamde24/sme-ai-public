"""Connect with Zoho (and, in the same shape, Salesforce): the browser flow that ends with a refresh token in the workspace's secret store (connectors v2, docs/contracts/crm-push.md; the planner's order of 5 Dec 2026).

The steps, and why each is safe:
  1. START (signed-in Owner or Admin): `OAuthConnect.start` signs a `state` (tenant, member, one-time id, 10 minutes, the connector's name) and returns the vendor's consent address. Nothing is stored.
  2. The vendor sends the BROWSER back to a public callback with `code` (and, for Zoho, `accounts-server`) and our `state`. There is no signed-in user at that moment, so the callback cannot save a connection
     (that needs the user's own token). It exchanges the code for the refresh token and parks the grant as a PENDING secret named after the state's one-time id, bound to the tenant and the member, valid
     10 minutes, then sends the browser to the web page with a closed result word and the id as a TICKET.
  3. The page, signed in as the same person, saves the connection with `{credentials: {ticket}}`: `take_ticket` reads and DELETES the pending secret, checks it is for this workspace, this member and this
     connector and not too old, and the normal save path stores the grant exactly like a pasted key.
A replayed callback finds the pending secret there and answers `expired`; a state made for another workspace or member, or by anyone but this API (HMAC-SHA256), is `invalid`. The refresh token never travels in a
URL, a log or the database. An abandoned ticket leaves one pending secret that is useless after 10 minutes (a sweep of those is on the release-8 list: reports/connectors-status-5dec.md).
Built and tested with a fake vendor; NEVER run against the real Zoho (PROVIDER-WAITING: our client is not registered, docs/contracts/crm-push.md "Owner steps")."""

# ruff: noqa: E501

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlencode, urlsplit

from app.crm_push.adapters.base import dig, host_ok
from app.crm_push.adapters.oauth import _SF_HOST, ZOHO_ACCOUNTS, ZOHO_API_SUFFIXES
from app.crm_push.oauth_tokens import HUBSPOT_TOKEN, PIPEDRIVE_TOKEN, pipedrive_base
from app.crm_push.transport import Http
from app.errors import ApiError
from app.integrations.ratelimit import SlidingWindow
from app.workspace_secrets import SecretStore, SecretStoreError

logger = logging.getLogger("app.crm_push.oauth")
PARKED_TTL_S = 3600   # a parked grant that nobody takes is removed by Secret Manager itself after an hour (the sign-in's own window is shorter)
TTL_S = 600
RESULTS = ("ready", "denied", "expired", "error", "invalid")   # the closed words the page is sent back with


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


@dataclass(frozen=True)
class State:
    tenant_id: uuid.UUID
    member_id: uuid.UUID
    nonce: uuid.UUID
    kind: str
    expires: int


class Signer:
    """The `state`: {tenant, member, id, connector, expiry} signed with HMAC-SHA256 under a key of its own (the Google Calendar state cannot be passed off as this one, nor the other way round)."""

    def __init__(self, key: bytes, *, clock: Callable[[], float] = time.time) -> None:
        if len(key) < 16:
            raise ValueError("the state key is too short")
        self._key = hashlib.sha256(b"stack19-crm-oauth-state-v1|" + key).digest()
        self._clock = clock

    def __repr__(self) -> str:
        return "Signer(<key>)"

    def sign(self, tenant_id: uuid.UUID, member_id: uuid.UUID, nonce: uuid.UUID, kind: str) -> str:
        body = _b64(json.dumps({"t": str(tenant_id), "m": str(member_id), "n": str(nonce), "k": kind, "e": int(self._clock()) + TTL_S}, separators=(",", ":")).encode())
        return f"{body}.{_b64(hmac.new(self._key, body.encode('ascii'), hashlib.sha256).digest())}"

    def verify(self, state: str) -> State | None:
        if not isinstance(state, str) or len(state) > 500 or state.count(".") != 1:
            return None
        body, mac = state.split(".")
        if not hmac.compare_digest(_b64(hmac.new(self._key, body.encode("ascii", "replace"), hashlib.sha256).digest()), mac):
            return None
        try:
            raw = json.loads(_unb64(body))
            parsed = State(uuid.UUID(raw["t"]), uuid.UUID(raw["m"]), uuid.UUID(raw["n"]), str(raw["k"]), int(raw["e"]))
        except (ValueError, KeyError, TypeError):
            return None
        return parsed if parsed.expires > self._clock() else None


    def code_verifier(self, nonce: uuid.UUID) -> str:
        """The PKCE verifier (RFC 7636) of one sign-in: an HMAC of the nonce under this key, so nobody stores it and only this API can make it again at the callback."""
        return _b64(hmac.new(self._key, b"pkce|" + str(nonce).encode(), hashlib.sha256).digest())


_MY_DOMAIN = re.compile(r"[a-z0-9][a-z0-9-]*(\.[a-z0-9][a-z0-9-]*)*\.my\.salesforce\.com")


class Provider(Protocol):
    """One vendor's side of the flow. `variant` is a closed word the start chose and the state carries back ("" or, for Salesforce, "sandbox")."""

    key: str
    variants: tuple[str, ...]

    def authorize_url(self, state: str, redirect_uri: str, variant: str = "", code_challenge: str = "") -> str: ...

    def exchange(self, http: Http, code: str, params: dict[str, str], redirect_uri: str, variant: str = "", code_verifier: str = "") -> dict[str, str] | None:
        """The credentials the adapter expects in the secret (see adapters/oauth.py), or None: the vendor did not give a usable grant."""
        ...


class ZohoProvider:
    key = "zoho_crm"
    variants: tuple[str, ...] = ()
    # least permission: read leads (the test), create and change them (the upsert), add a note. Zoho's page names the pattern `ZohoCRM.modules.<module>.<operation>`; the exact operation words are in VERIFY.
    SCOPES = "ZohoCRM.modules.leads.READ,ZohoCRM.modules.leads.CREATE,ZohoCRM.modules.leads.UPDATE,ZohoCRM.modules.notes.CREATE"
    START = "https://accounts.zoho.com/oauth/v2/auth"   # Zoho detects the person's data centre from the login and answers with `location` and `accounts-server`

    def __init__(self, client_id: str, client_secret: str) -> None:
        self._id, self._secret = client_id, client_secret

    def __repr__(self) -> str:
        return "ZohoProvider(<redacted>)"

    def authorize_url(self, state: str, redirect_uri: str, variant: str = "", code_challenge: str = "") -> str:
        return self.START + "?" + urlencode({"scope": self.SCOPES, "client_id": self._id, "response_type": "code", "access_type": "offline", "prompt": "consent", "redirect_uri": redirect_uri, "state": state})

    def exchange(self, http: Http, code: str, params: dict[str, str], redirect_uri: str, variant: str = "", code_verifier: str = "") -> dict[str, str] | None:
        server = urlsplit(params.get("accounts-server", "")).hostname or ""
        if server not in ZOHO_ACCOUNTS:
            return None   # only Zoho's own account servers are ever asked for a token
        a = http.request("POST", f"https://{server}/oauth/v2/token", form={"grant_type": "authorization_code", "client_id": self._id, "client_secret": self._secret, "redirect_uri": redirect_uri, "code": code})
        refresh, api = dig(a.body, "refresh_token"), dig(a.body, "api_domain")   # Zoho answers 200 with {"error": ...} for a bad code: no refresh token is a failure whatever the status
        if not a.ok or not isinstance(refresh, str) or not refresh or not isinstance(api, str) or not host_ok(urlsplit(api).hostname or "", ZOHO_API_SUFFIXES):
            return None
        return {"refresh_token": refresh, "accounts_server": server, "api_domain": api}


class SalesforceProvider:
    key = "salesforce"
    variants: tuple[str, ...] = ("sandbox", "my_domain")
    SCOPES = "api refresh_token"   # api: the REST API (find, create and change a lead, add a task); refresh_token: stay connected without asking again. Nothing else.
    HOSTS = {"": "login.salesforce.com", "sandbox": "test.salesforce.com"}

    def __init__(self, client_id: str, client_secret: str) -> None:
        self._id, self._secret = client_id, client_secret

    def __repr__(self) -> str:
        return "SalesforceProvider(<redacted>)"

    @classmethod
    def host_of(cls, variant: str) -> str | None:
        """The login host a choice means: the two shared ones, or the org's OWN domain (`my_domain:<host>`, a host that passes our pattern; it comes from the signed state, never from the callback's parameters)."""
        base, _, host = variant.partition(":")
        if base == "my_domain":
            return host if _MY_DOMAIN.fullmatch(host) else None
        return cls.HOSTS.get(variant)

    def authorize_url(self, state: str, redirect_uri: str, variant: str = "", code_challenge: str = "") -> str:
        query = {"response_type": "code", "client_id": self._id, "redirect_uri": redirect_uri, "scope": self.SCOPES, "state": state, "prompt": "consent"}
        if code_challenge:
            query.update(code_challenge=code_challenge, code_challenge_method="S256")   # PKCE: Salesforce's newer apps ask for it
        return f"https://{self.host_of(variant)}/services/oauth2/authorize?" + urlencode(query)

    def exchange(self, http: Http, code: str, params: dict[str, str], redirect_uri: str, variant: str = "", code_verifier: str = "") -> dict[str, str] | None:
        host = self.host_of(variant)   # the login host comes from the signed state, never from the callback's own parameters
        if host is None:
            return None
        form = {"grant_type": "authorization_code", "code": code, "client_id": self._id, "client_secret": self._secret, "redirect_uri": redirect_uri}
        if code_verifier:
            form["code_verifier"] = code_verifier
        a = http.request("POST", f"https://{host}/services/oauth2/token", form=form)
        refresh, instance = dig(a.body, "refresh_token"), dig(a.body, "instance_url")
        instance_host = urlsplit(instance).hostname or "" if isinstance(instance, str) else ""
        if not a.ok or not isinstance(refresh, str) or not refresh or not _SF_HOST.fullmatch(instance_host):
            return None
        return {"refresh_token": refresh, "login_host": host, "instance_url": "https://" + instance_host}


def my_domain_variant(pasted: str) -> str | None:
    """`my_domain:<host>` from what the shop pasted (an address or just the host), or None when it is not an org's own Salesforce domain (*.my.salesforce.com)."""
    text = pasted.strip().lower()
    host = (urlsplit(text if "//" in text else "//" + text).hostname or "") if text else ""
    return f"my_domain:{host}" if _MY_DOMAIN.fullmatch(host) else None


class HubSpotProvider:
    key = "hubspot"
    variants: tuple[str, ...] = ("eu",)
    SCOPES = "oauth crm.objects.contacts.read crm.objects.contacts.write"   # contacts only (a note needs no scope of its own); `oauth` is the scope HubSpot adds to every app and lists as required, so the request names it too
    HOSTS = {"": "app.hubspot.com", "eu": "app-eu1.hubspot.com"}   # an account in Europe signs in on the EU host

    def __init__(self, client_id: str, client_secret: str) -> None:
        self._id, self._secret = client_id, client_secret

    def __repr__(self) -> str:
        return "HubSpotProvider(<redacted>)"

    def authorize_url(self, state: str, redirect_uri: str, variant: str = "", code_challenge: str = "") -> str:
        return f"https://{self.HOSTS[variant]}/oauth/authorize?" + urlencode({"client_id": self._id, "redirect_uri": redirect_uri, "scope": self.SCOPES, "state": state})

    def exchange(self, http: Http, code: str, params: dict[str, str], redirect_uri: str, variant: str = "", code_verifier: str = "") -> dict[str, str] | None:
        a = http.request("POST", HUBSPOT_TOKEN, form={"grant_type": "authorization_code", "client_id": self._id, "client_secret": self._secret, "redirect_uri": redirect_uri, "code": code})
        refresh, hub = dig(a.body, "refresh_token"), dig(a.body, "hub_id")
        granted = dig(a.body, "scopes")
        if not a.ok or not isinstance(refresh, str) or not refresh or not isinstance(granted, list) or "crm.objects.contacts.write" not in granted or "crm.objects.contacts.read" not in granted:
            return None   # a grant without both contact permissions cannot be used
        return {"refresh_token": refresh, **({"hub_id": str(hub)} if isinstance(hub, int | str) and str(hub).isdigit() else {})}


class PipedriveProvider:
    key = "pipedrive"
    variants: tuple[str, ...] = ()
    START = "https://oauth.pipedrive.com/oauth/authorize"   # the scopes are set on the app in Developer Hub (Contacts: Full access), not on this address

    def __init__(self, client_id: str, client_secret: str) -> None:
        self._id, self._secret = client_id, client_secret

    def __repr__(self) -> str:
        return "PipedriveProvider(<redacted>)"

    def authorize_url(self, state: str, redirect_uri: str, variant: str = "", code_challenge: str = "") -> str:
        return self.START + "?" + urlencode({"client_id": self._id, "redirect_uri": redirect_uri, "state": state})

    def exchange(self, http: Http, code: str, params: dict[str, str], redirect_uri: str, variant: str = "", code_verifier: str = "") -> dict[str, str] | None:
        basic = base64.b64encode(f"{self._id}:{self._secret}".encode()).decode()   # Pipedrive wants the client id and secret as HTTP Basic, not in the body
        a = http.request("POST", PIPEDRIVE_TOKEN, headers={"Authorization": f"Basic {basic}"}, form={"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri})
        refresh, domain = dig(a.body, "refresh_token"), dig(a.body, "api_domain")
        scope = dig(a.body, "scope")
        if not a.ok or not isinstance(refresh, str) or not refresh or not isinstance(domain, str) or pipedrive_base({"api_domain": domain}) is None:
            return None
        if isinstance(scope, str) and "contacts:full" not in scope.split():
            return None   # the app was registered without the Contacts permission: it cannot write a person
        return {"refresh_token": refresh, "api_domain": domain.rstrip("/")}


class OAuthConnect:
    def __init__(self, store: SecretStore, signer: Signer, providers: dict[str, Provider], http: Http, *, redirect_base: str, web_base: str, clock: Callable[[], float] = time.time) -> None:
        self.store, self.signer, self.providers, self.http = store, signer, providers, http
        self._redirect_base, self._web, self._clock = redirect_base.rstrip("/"), web_base.rstrip("/"), clock
        self._start_window = SlidingWindow(6, 60.0)   # 6 starts a minute for a workspace

    def __repr__(self) -> str:
        return "OAuthConnect(<store>)"

    def redirect_uri(self, kind: str) -> str:
        """The address the owner registers with the vendor, per connector."""
        return f"{self._redirect_base}/v1/integrations/crm/{kind}/callback"

    @staticmethod
    def pending_name(tenant_id: uuid.UUID, nonce: uuid.UUID) -> str:
        return f"sme-ws-{tenant_id}-crmoauth-{nonce}"

    def start(self, tenant_id: uuid.UUID, member_id: uuid.UUID, kind: str, variant: str = "") -> dict[str, Any]:
        provider = self.providers.get(kind)
        if provider is None:
            raise ApiError(409, "needs_setup_by_us", "We still need to register Stack19 with this tool (one time, by us). Until then it cannot be connected.")
        if not self._start_window.allow(str(tenant_id)):
            raise ApiError(429, "rate_limited", "Too many connection attempts just now. Please wait a minute and try again.", retry_after=60)
        if variant and variant.partition(":")[0] not in provider.variants:
            raise ApiError(422, "validation_error", "That choice is not offered for this tool.")
        nonce = uuid.uuid4()
        state = self.signer.sign(tenant_id, member_id, nonce, f"{kind}:{variant}" if variant else kind)
        challenge = _b64(hashlib.sha256(self.signer.code_verifier(nonce).encode("ascii")).digest())
        return {"authorize_url": provider.authorize_url(state, self.redirect_uri(kind), variant, challenge), "expires_at": int(self._clock()) + TTL_S}

    def back(self, tenant_id: uuid.UUID | None, kind: str, result: str, ticket: uuid.UUID | None = None) -> str:
        """Where the browser goes afterwards: the Connectors page with a closed result word (and the ticket for `ready`)."""
        page = f"/app/tenants/{tenant_id}/connectors" if tenant_id else "/app"
        query = {"crm": kind, "result": result if result in RESULTS else "error"}
        if ticket is not None and result == "ready":
            query["ticket"] = str(ticket)
        return self._web + page + "?" + urlencode(query)

    def callback(self, kind: str, params: dict[str, str]) -> str:
        """The address the browser is sent to. Never answers with data, never says why beyond a closed word."""
        parsed = self.signer.verify(params.get("state", ""))
        base, _, variant = (parsed.kind if parsed is not None else "").partition(":")
        if parsed is None or base != kind or kind not in self.providers or (variant and variant.partition(":")[0] not in self.providers[kind].variants):
            return self.back(None, kind, "invalid")
        used = f"{self.pending_name(parsed.tenant_id, parsed.nonce)}-used"
        try:
            if self.store.access(used) is not None:
                return self.back(parsed.tenant_id, kind, "expired")   # this state was used already
        except SecretStoreError:
            return self.back(parsed.tenant_id, kind, "error")
        code = params.get("code", "")
        if params.get("error") or not code or len(code) > 600:
            return self.back(parsed.tenant_id, kind, "denied")
        creds = self.providers[kind].exchange(self.http, code, params, self.redirect_uri(kind), variant, self.signer.code_verifier(parsed.nonce))
        if creds is None:
            logger.info("crm oauth: the code was not exchanged (%s)", kind)
            return self.back(parsed.tenant_id, kind, "error")
        record = {"t": str(parsed.tenant_id), "m": str(parsed.member_id), "k": kind, "e": int(self._clock()) + TTL_S, "c": creds}
        ticket = uuid.uuid4()   # made now, known only to the browser that comes back from the consent screen
        try:
            self.store.put(used, "used", ttl_s=PARKED_TTL_S)
            self.store.put(self.pending_name(parsed.tenant_id, ticket), json.dumps(record, separators=(",", ":")), ttl_s=PARKED_TTL_S)
        except SecretStoreError:
            return self.back(parsed.tenant_id, kind, "error")
        logger.info("crm oauth: grant parked (%s)", kind)
        return self.back(parsed.tenant_id, kind, "ready", ticket)

    def take_ticket(self, tenant_id: uuid.UUID, member_id: uuid.UUID, kind: str, ticket: str) -> dict[str, str] | None:
        """The credentials of a parked grant, once: it is read and deleted. None for anything that is not exactly this workspace's, this member's and this connector's, unexpired grant."""
        try:
            parked = uuid.UUID(ticket)
        except ValueError:
            return None
        name = self.pending_name(tenant_id, parked)
        try:
            raw = self.store.access(name)
        except SecretStoreError:
            return None
        if not raw:
            return None
        try:
            self.store.delete(name)   # used up, whatever happens next
        except SecretStoreError:
            logger.warning("a parked grant was not removed")
        try:
            record = json.loads(raw)
            creds = {str(k): str(v) for k, v in record["c"].items()}
            ok = (record["t"] == str(tenant_id) and record["m"] == str(member_id) and record["k"] == kind and int(record["e"]) > self._clock())
        except (ValueError, KeyError, TypeError, AttributeError):
            return None
        return creds if ok else None
