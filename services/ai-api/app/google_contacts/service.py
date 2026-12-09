"""Google Contacts, one read (docs/contracts/google-contacts.md). The steps, the same shape as Connect with Zoho (app/crm_push/oauth_connect.py):

  1. START (signed-in Owner or Admin): a signed state (workspace, person, one-time id, 10 minutes, `google_contacts`) and the address of Google's consent screen (`contacts.readonly`, online, PKCE).
  2. Google sends the BROWSER to the public callback with `code` and `state`. No signed-in user is there, so the callback only exchanges the code and PARKS the one-hour access token (never a refresh
     token: none exists) as a pending secret bound to the workspace and the person, 10 minutes; the browser goes to the web with a closed result word and a TICKET.
  3. PULL (the same person, signed in): the pending token is read and deleted once, the contacts are read (names, phones, e-mails only), the token is REVOKED at Google, and the contacts come back as a
     vCard text for the Files import (`POST lead-imports` kind `vcard`), where the preview, the duplicate check and the consent choice happen as for any list.
Nothing about the connection remains: no refresh token, no stored contact, no database row. Built with a fake Google; never run against the real one."""

# ruff: noqa: E501

from __future__ import annotations

import json
import logging
import time
import uuid
from collections.abc import Callable
from typing import Any
from urllib.parse import urlencode

from app.crm_push.oauth_connect import Signer
from app.errors import ApiError
from app.google_calendar.state import code_challenge
from app.google_contacts.google import ContactsApi, ContactsError, to_vcard
from app.integrations.ratelimit import SlidingWindow
from app.workspace_secrets import SecretStore, SecretStoreError

logger = logging.getLogger("app.google_contacts")
TTL_S = 600
KIND = "google_contacts"
RESULTS = ("ready", "denied", "expired", "missing_scope", "error", "invalid")


class GoogleContactsService:
    def __init__(self, google: ContactsApi, store: SecretStore, signer: Signer, *, public_base_url: str, web_base_url: str, clock: Callable[[], float] = time.time) -> None:
        self.google, self.store, self.signer = google, store, signer
        self._public, self._web, self._clock = public_base_url.rstrip("/"), web_base_url.rstrip("/"), clock
        self._start_window = SlidingWindow(6, 60.0)   # 6 starts a minute for a workspace

    def __repr__(self) -> str:
        return "GoogleContactsService(<store>)"

    @property
    def redirect_uri(self) -> str:
        return f"{self._public}/v1/integrations/google-contacts/callback"

    @staticmethod
    def pending_name(tenant_id: uuid.UUID, nonce: uuid.UUID) -> str:
        return f"sme-ws-{tenant_id}-gcontacts-{nonce}"

    def start(self, tenant_id: uuid.UUID, member_id: uuid.UUID) -> dict[str, Any]:
        if not self._start_window.allow(str(tenant_id)):
            raise ApiError(429, "rate_limited", "Too many attempts just now. Please wait a minute and try again.", retry_after=60)
        nonce = uuid.uuid4()
        state = self.signer.sign(tenant_id, member_id, nonce, KIND)
        url = self.google.authorize_url(state=state, code_challenge=code_challenge(self.signer.code_verifier(nonce)), redirect_uri=self.redirect_uri)
        return {"authorize_url": url, "expires_at": int(self._clock()) + TTL_S}

    def back(self, tenant_id: uuid.UUID | None, result: str, ticket: uuid.UUID | None = None) -> str:
        page = f"/app/tenants/{tenant_id}/lead-sources" if tenant_id else "/app"
        query = {"google_contacts": result if result in RESULTS else "error"}
        if ticket is not None and result == "ready":
            query["ticket"] = str(ticket)
        return self._web + page + "?" + urlencode(query)

    def callback(self, params: dict[str, str]) -> str:
        """The address the browser is sent to. Never data; a closed result word."""
        parsed = self.signer.verify(params.get("state", ""))
        if parsed is None or parsed.kind != KIND:
            return self.back(None, "invalid")
        used = f"{self.pending_name(parsed.tenant_id, parsed.nonce)}-used"
        try:
            if self.store.access(used) is not None:
                return self.back(parsed.tenant_id, "expired")   # this state was used already
        except SecretStoreError:
            return self.back(parsed.tenant_id, "error")
        code = params.get("code", "")
        if params.get("error") or not code or len(code) > 600:
            return self.back(parsed.tenant_id, "denied")
        try:
            grant = self.google.exchange_code(code, self.signer.code_verifier(parsed.nonce), self.redirect_uri)
        except ContactsError as exc:
            logger.info("google contacts: code not exchanged: %s", exc.code)
            return self.back(parsed.tenant_id, "error")
        from app.google_contacts.google import SCOPE

        if SCOPE not in grant.scopes:   # the person unticked the permission on Google's screen: nothing is kept
            self._revoke(grant.access_token)
            return self.back(parsed.tenant_id, "missing_scope")
        record = {"t": str(parsed.tenant_id), "m": str(parsed.member_id), "e": int(self._clock()) + TTL_S, "a": grant.access_token}
        ticket = uuid.uuid4()   # made now, known only to the browser that comes back from Google
        try:
            self.store.put(used, "used", ttl_s=3600)
            self.store.put(self.pending_name(parsed.tenant_id, ticket), json.dumps(record, separators=(",", ":")), ttl_s=3600)   # a grant nobody takes is removed by Secret Manager itself after an hour
        except SecretStoreError:
            self._revoke(grant.access_token)
            return self.back(parsed.tenant_id, "error")
        return self.back(parsed.tenant_id, "ready", ticket)

    def _revoke(self, token: str) -> None:
        try:
            self.google.revoke(token)
        except ContactsError as exc:
            logger.info("google contacts: token not revoked: %s", exc.code)

    def _take(self, tenant_id: uuid.UUID, member_id: uuid.UUID, ticket: str) -> str | None:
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
            logger.warning("a parked contacts grant was not removed")
        try:
            record = json.loads(raw)
            ok = record["t"] == str(tenant_id) and record["m"] == str(member_id) and int(record["e"]) > self._clock()
            return str(record["a"]) if ok else None
        except (ValueError, KeyError, TypeError):
            return None

    def pull(self, tenant_id: uuid.UUID, member_id: uuid.UUID, ticket: str) -> dict[str, Any]:
        """Read the contacts once and hand them back as a vCard text for the Files import. The permission is revoked at Google as the last step, whatever happened."""
        access = self._take(tenant_id, member_id, ticket)
        if access is None:
            raise ApiError(422, "ticket_invalid", "This connection has run out of time or is not yours. Press Import from Google Contacts again.")
        try:
            contacts, more = self.google.list_contacts(access)
        except ContactsError as exc:
            if exc.code in ("revoked", "forbidden"):
                raise ApiError(409, "google_contacts_refused", "Google did not let us read your contacts. Check that you allowed it, and try again.") from None
            raise ApiError(503, "google_contacts_try_later", "Google did not answer. Try again in a moment.", retry_after=30) from None
        finally:
            self._revoke(access)
        text, kept, cut = to_vcard(contacts)
        return {"kind": "vcard", "text": text, "contacts_read": len(contacts), "contacts_kept": kept, "left_out_no_number_or_email": len(contacts) - kept if not cut else None,
                "truncated": bool(more or cut)}
