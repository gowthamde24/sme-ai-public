"""Verify a Svix-signed webhook (the scheme Resend uses: resend.com/docs/webhooks/verify-webhooks-requests, headers `svix-id`, `svix-timestamp`, `svix-signature`). The signed text is `<id>.<timestamp>.<raw body>`;
the key is the base64 part of the secret `whsec_<base64>`; the header holds one or more `v1,<base64 HMAC-SHA256>` separated by spaces. A timestamp more than five minutes off is refused (replay)."""

# ruff: noqa: E501

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import time
from collections.abc import Callable, Mapping

TOLERANCE_S = 300


class SignatureRejected(Exception):
    """The request is not from the provider (or is too old). Carries no detail on purpose."""


def verify(headers: Mapping[str, str], raw: bytes, secret: str, *, clock: Callable[[], float] = time.time) -> str:
    """The event id (`svix-id`) of a request whose signature holds; raises SignatureRejected otherwise."""
    msg_id, stamp, sigs = headers.get("svix-id", ""), headers.get("svix-timestamp", ""), headers.get("svix-signature", "")
    secret = secret.strip()   # a secret read from a secret manager often ends in a newline
    # every refusal is SignatureRejected (a 401): a malformed header must never be a 500 or a 400
    if not msg_id or not (stamp.isascii() and stamp.isdigit() and len(stamp) <= 12) or not sigs or not secret.startswith("whsec_"):
        raise SignatureRejected
    if abs(clock() - int(stamp)) > TOLERANCE_S:
        raise SignatureRejected
    body = secret[len("whsec_"):]
    try:
        key = base64.b64decode(body + "=" * (-len(body) % 4), validate=True)   # unpadded base64 is accepted, as the vendor libraries do
    except (binascii.Error, ValueError):
        raise SignatureRejected from None
    if not key:
        raise SignatureRejected
    expected = base64.b64encode(hmac.new(key, f"{msg_id}.{stamp}.".encode() + raw, hashlib.sha256).digest())
    for part in sigs.split(" "):
        version, _, value = part.partition(",")
        if version == "v1" and value.isascii() and hmac.compare_digest(value.encode("ascii"), expected):   # bytes: a non-ASCII value must not raise
            return msg_id
    raise SignatureRejected
