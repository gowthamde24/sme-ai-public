"""One small client for the SECURITY DEFINER functions of Supabase PostgREST (job BY). Every call carries the CALLER's JWT and the public key, so the database decides who may do what. Failures are classified
by SQLSTATE only (`errors` maps a code to an exception class); data-layer text is never returned or logged."""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from typing import Any

import httpx

from app.crm.repository import NotFoundError, classify_error
from app.tenancy.repository import MfaRequired, RepositoryError, UpstreamError

logger = logging.getLogger("app.rpc")

# How long an idle connection for READS stays open (httpx's own default is 5 s, so a call after a pause opened every connection anew). Supabase's edge closes an idle one after 400 s.
READ_IDLE_S = 120.0
# the other side closed the connection under a request: only a read may be asked again
_CLOSED = (httpx.RemoteProtocolError, httpx.ReadError, httpx.WriteError)


class RpcClient:
    def __init__(self, rest_url: str, anon_key: str, errors: Mapping[str, type[RepositoryError]] | None = None, *, client: httpx.Client | None = None, timeout: float = 20.0,
                 reads: frozenset[str] = frozenset(), read_idle_s: float = READ_IDLE_S) -> None:
        """`reads`: functions that only read (STABLE in the database). They have connections of their own, kept open between calls, and are asked once more when the other side closed the connection.
        Everything else goes the old way: short-lived connections, never repeated."""
        self._anon_key = anon_key
        self._errors = dict(errors or {})
        self._client = client or httpx.Client(base_url=rest_url, timeout=httpx.Timeout(timeout, connect=5.0))
        self._reads = reads
        self._read_client = self._client
        if reads and client is None:
            self._read_client = httpx.Client(base_url=rest_url, timeout=httpx.Timeout(timeout, connect=5.0), limits=httpx.Limits(max_connections=100, max_keepalive_connections=20, keepalive_expiry=read_idle_s))

    def close(self) -> None:
        self._client.close()
        self._read_client.close()

    def _post(self, function: str, args: dict[str, Any], headers: dict[str, str]) -> httpx.Response:
        if function not in self._reads:
            return self._client.post(f"/rpc/{function}", json=args, headers=headers)
        try:
            return self._read_client.post(f"/rpc/{function}", json=args, headers=headers)
        except _CLOSED as exc:
            logger.info("read_asked_again function=%s %s", function, exc.__class__.__name__)
            return self._client.post(f"/rpc/{function}", json=args, headers=headers)   # not from the kept connections: the next one may be closed too

    def _classify(self, status: int, body: Any) -> Exception:
        code = str(body.get("code", "")) if isinstance(body, dict) else ""
        if code in self._errors:
            exc = self._errors[code](code)
            if getattr(exc, "carries_detail", False):
                # the database's DETAIL is a CLOSED code the function chose itself ("price", "DISTANCE_MISSING"): kept only when it has exactly that shape, never any other text
                raw = str(body.get("details") or "") if isinstance(body, dict) else ""
                exc.detail = raw if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,39}", raw) else None  # type: ignore[attr-defined]
            return exc
        if code == "SM306":
            return MfaRequired(code)
        if code == "23503":
            return NotFoundError(code)
        return classify_error(status, body)

    def call(self, token: str, function: str, args: dict[str, Any]) -> Any:
        headers = {"apikey": self._anon_key, "Accept": "application/json", "Authorization": f"Bearer {token}"}
        try:
            response = self._post(function, args, headers)
        except httpx.HTTPError as exc:
            logger.error("data layer unreachable: %s", exc.__class__.__name__)
            raise UpstreamError("data layer unreachable") from None
        if response.is_success:
            if response.status_code == 204 or not response.content:
                return None
            try:
                return response.json()
            except ValueError:
                raise UpstreamError("data layer returned a non-JSON body") from None
        try:
            body = response.json()
        except ValueError:
            body = None
        raise self._classify(response.status_code, body)

    def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        result = self.call(token, function, args)
        if not isinstance(result, dict):
            raise UpstreamError("unexpected function result")
        return result

    def array(self, token: str, function: str, args: dict[str, Any]) -> list[dict[str, Any]]:
        result = self.call(token, function, args)
        if not isinstance(result, list):
            raise UpstreamError("unexpected function result")
        return [r for r in result if isinstance(r, dict)]
