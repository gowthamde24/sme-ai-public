"""The catalogue's door to Supabase Storage (the LOCAL service; no new account). Every call carries the CALLER's JWT and the public key, so the storage rules decide (a member of the business reads its
private bucket; Owner and Admin add and remove files there): there is no service key. Failures are classified by status only; the service's text is never returned or logged.

A file is reached only through a SIGNED URL that expires in minutes (SIGNED_URL_SECONDS); the bucket itself is private."""

from __future__ import annotations

import logging
import re
import urllib.parse
from typing import Protocol

import httpx

from app.tenancy.repository import UpstreamError

logger = logging.getLogger("app.catalogue.storage")

_BUCKET = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")
# one part of an object's name: ours are ids and fixed file names. It starts with a letter, a digit or "_" (so never "." or "..") and holds nothing that means anything in a URL
_SEGMENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,199}")


def _checked_bucket(bucket: str) -> str:
    """The bucket's name, only if it is one. An address is built from what this RETURNS, never from the argument."""
    if _BUCKET.fullmatch(bucket):
        return bucket
    raise ValueError("storage path refused")


def _checked(bucket: str, path: str) -> tuple[str, str]:
    """A bucket name and an object path become parts of a URL on the storage service: refuse anything that could leave that place (a dot segment, a backslash, a scheme, a query).
    Answers both, the path put together again from the parts that passed: an address is built from these, never from the arguments."""
    safe_bucket = _checked_bucket(bucket)
    parts: list[str] = []
    for part in path.split("/"):
        if _SEGMENT.fullmatch(part):
            parts.append(part)
        else:
            raise ValueError("storage path refused")
    return safe_bucket, "/".join(parts)

SIGNED_URL_SECONDS = 600
# the URLs handed to a channel for the photos of a message it is about to send (job BB): long enough to fetch four images, short enough to be useless afterwards
CHANNEL_URL_SECONDS = 300


class StorageClient(Protocol):
    def upload(
        self, token: str, bucket: str, path: str, data: bytes, content_type: str
    ) -> None: ...
    def sign(
        self, token: str, bucket: str, paths: list[str], expires: int = SIGNED_URL_SECONDS
    ) -> dict[str, str]: ...
    def remove(self, token: str, bucket: str, paths: list[str]) -> None: ...
    def remove_checked(self, token: str, bucket: str, paths: list[str]) -> bool: ...


class HttpStorageClient:
    def __init__(
        self,
        storage_url: str,
        anon_key: str,
        *,
        public_url: str | None = None,
        client: httpx.Client | None = None,
        max_age: int = 3600,
    ) -> None:
        # max_age: how long a browser may keep a file it was given (seconds)
        self._max_age = max_age
        # storage_url: the service's own address (…/storage/v1); public_url: the address a BROWSER reaches it at, put in front of a signed path (defaults to the same)
        self._base = storage_url.rstrip("/")
        self._public = (public_url or storage_url).rstrip("/")
        self._anon_key = anon_key
        self._client = client or httpx.Client(timeout=httpx.Timeout(20.0, connect=5.0))

    def close(self) -> None:
        self._client.close()

    def _headers(self, token: str, **extra: str) -> dict[str, str]:
        return {"apikey": self._anon_key, "Authorization": f"Bearer {token}", **extra}

    @staticmethod
    def _quote(path: str) -> str:
        return urllib.parse.quote(path, safe="/")

    def upload(self, token: str, bucket: str, path: str, data: bytes, content_type: str) -> None:
        bucket, path = _checked(bucket, path)
        try:
            response = self._client.post(
                f"{self._base}/object/{bucket}/{self._quote(path)}",
                content=data,
                headers=self._headers(
                    token,
                    **{
                        "Content-Type": content_type,
                        "x-upsert": "false",
                        "Cache-Control": f"max-age={self._max_age}",
                    },
                ),
            )
        except httpx.HTTPError as exc:
            logger.error("storage unreachable: %s", exc.__class__.__name__)
            raise UpstreamError("storage unreachable") from None
        if response.is_success:
            return
        if response.status_code == 409 or _duplicate(response):
            return  # the same file again (a retry): the database check that follows decides
        logger.error("storage refused an upload: http=%s", response.status_code)
        raise UpstreamError("storage refused the upload")

    def sign(
        self, token: str, bucket: str, paths: list[str], expires: int = SIGNED_URL_SECONDS
    ) -> dict[str, str]:
        """path -> an absolute signed URL that works for `expires` seconds (SIGNED_URL_SECONDS by default). A path storage could not sign is left out."""
        if not paths:
            return {}
        bucket = _checked_bucket(bucket)   # the paths go in the request's body; the bucket is part of the address
        try:
            response = self._client.post(
                f"{self._base}/object/sign/{bucket}",
                json={"expiresIn": expires, "paths": paths},
                headers=self._headers(token),
            )
        except httpx.HTTPError as exc:
            logger.error("storage unreachable: %s", exc.__class__.__name__)
            raise UpstreamError("storage unreachable") from None
        if not response.is_success:
            logger.error("storage refused to sign: http=%s", response.status_code)
            raise UpstreamError("storage refused to sign")
        try:
            rows = response.json()
        except ValueError:
            raise UpstreamError("storage returned a non-JSON body") from None
        out: dict[str, str] = {}
        for row in rows if isinstance(rows, list) else []:
            if (
                isinstance(row, dict)
                and row.get("signedURL")
                and isinstance(row.get("path"), str)
                and not row.get("error")
            ):
                out[row["path"]] = f"{self._public}{row['signedURL']}"
        return out

    def remove(self, token: str, bucket: str, paths: list[str]) -> None:
        """Best effort: used to clean up files of an upload that did not complete."""
        if not paths:
            return
        bucket = _checked_bucket(bucket)
        try:
            self._client.request(
                "DELETE",
                f"{self._base}/object/{bucket}",
                json={"prefixes": paths},
                headers=self._headers(token),
            )
        except httpx.HTTPError as exc:
            logger.warning("storage cleanup failed: %s", exc.__class__.__name__)

    def remove_checked(self, token: str, bucket: str, paths: list[str]) -> bool:
        """Like `remove`, but says whether the files are really gone (job BN: an expired export is marked removed only when it is). Storage answers 200 with the list of what it deleted, and an
        empty list both for a file that is not there and for one the caller's rights hide, so a path missing from the answer is looked up before it is called gone."""
        if not paths:
            return True
        bucket = _checked_bucket(bucket)
        try:
            response = self._client.request(
                "DELETE",
                f"{self._base}/object/{bucket}",
                json={"prefixes": paths},
                headers=self._headers(token),
            )
            if not response.is_success:
                logger.warning("storage refused a delete: http=%s", response.status_code)
                return False
            try:
                body = response.json()
            except ValueError:
                body = []
            deleted = {str(r.get("name")) for r in body if isinstance(r, dict)} if isinstance(body, list) else set()
            return all(p in deleted or not self._exists(token, bucket, p) for p in paths)
        except httpx.HTTPError as exc:
            logger.warning("storage delete failed: %s", exc.__class__.__name__)
            return False

    def _exists(self, token: str, bucket: str, path: str) -> bool:
        bucket, path = _checked(bucket, path)
        """True unless storage says the object is not there (an error is treated as 'still there': the delete is tried again)."""
        response = self._client.get(f"{self._base}/object/info/{bucket}/{self._quote(path)}", headers=self._headers(token))
        return response.status_code not in (400, 404)


def _duplicate(response: httpx.Response) -> bool:
    try:
        body = response.json()
    except ValueError:
        return False
    return isinstance(body, dict) and str(body.get("statusCode")) == "409"
