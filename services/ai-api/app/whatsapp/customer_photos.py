"""The photos customers send on WhatsApp, fetched by the worker (29 Dec 2026, docs/contracts/customer-photos.md; migration 20261231998890).

The webhook noted only Meta's id of the picture. Each tick the worker
  1. takes files out of storage that are to go (an erased person or workspace, 90 days old, an attempt that failed). ALWAYS, also with CUSTOMER_PHOTOS off: what is stored must still be deleted on time;
  2. with CUSTOMER_PHOTOS on, fetches the photos that are due: Meta is asked for the picture's address (it works for five minutes), the picture is read from there with the shop's token, checked by its
     bytes, made into two new JPEGs without any hidden details (no place, no camera, no time) and put into the private bucket. At most six attempts; then the chat keeps its line.

The address Meta gives is followed only to Meta's own media host, over https, never to another place a redirect names. The picture is untrusted: its name and declared type
are never read, it is decoded in a process of its own that ends after five seconds of work or at 400 MB (app/catalogue/photo_child.py), and nobody but a person looks at it (the assistant does not). Only counts and closed words are logged."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import re
import time
import uuid
from collections.abc import Callable
from typing import Any, Protocol

import httpx

from app.catalogue import images
from app.catalogue.errors import PhotoRejectedError
from app.catalogue.photo_child import PhotoNotNowError, process_in_child
from app.catalogue.storage import SIGNED_URL_SECONDS, HttpStorageClient, StorageClient
from app.config import Settings
from app.tenancy.repository import TokenRejected, UpstreamError

logger = logging.getLogger("app.whatsapp.customer_photos")

BUCKET = "customer-photos"
MEDIA_HOSTS = frozenset({"lookaside.fbsbx.com"})   # where Meta's Cloud API hands out a received picture. Another host is refused (and said in the log), so the shop's token goes nowhere else
PER_PASS = 10
PASS_SECONDS = 15.0   # the tick has more to do; what is left is taken by the next one
DOWNLOAD_SECONDS = 10.0
REMOVE_SECONDS = 10.0
REMOVALS_PER_PASS = 50


class Rpc(Protocol):
    def call(self, token: str, function: str, args: dict[str, Any]) -> Any: ...


class Tokens(Protocol):
    def get(self, ref: str) -> str | None: ...


class NotNowError(Exception):
    """This attempt did not work; the text is a closed word for the log."""


def paths(workspace_id: str, file_id: str) -> tuple[str, str]:
    base = f"{uuid.UUID(workspace_id)}/{uuid.UUID(file_id)}"
    return f"{base}.jpg", f"{base}_t.jpg"


def checked_url(raw: Any) -> httpx.URL:
    """The address of the picture, only if it is https on Meta's media host."""
    try:
        url = httpx.URL(raw if isinstance(raw, str) else "")
    except httpx.InvalidURL:
        raise NotNowError("no_address") from None
    if url.scheme != "https" or url.userinfo or url.port not in (None, 443):
        raise NotNowError("address_refused")
    if url.host not in MEDIA_HOSTS:
        logger.error("customer photos: Meta named a media host that is not on the list: %s", re.sub(r"[^a-z0-9.-]", "?", url.host)[:80])
        raise NotNowError("host_refused")
    return url


class MediaSource:
    """Meta's two steps: the id gives an address, the address gives the bytes."""

    def __init__(self, base_url: str, version: str, *, client: httpx.Client | None = None, monotonic: Callable[[], float] = time.monotonic) -> None:
        self._base = f"{base_url.rstrip('/')}/{version.strip('/')}"
        self._client = client or httpx.Client(timeout=httpx.Timeout(8.0, connect=3.0), follow_redirects=False)
        self._monotonic = monotonic

    def fetch(self, media_id: str, phone_number_id: str, token: str) -> bytes:
        if not re.fullmatch(r"[0-9]{5,40}", media_id):
            raise NotNowError("bad_id")
        headers = {"Authorization": f"Bearer {token}"}
        try:
            answer = self._client.get(f"{self._base}/{media_id}", params={"phone_number_id": phone_number_id}, headers=headers, follow_redirects=False)
            if answer.status_code != 200:
                raise NotNowError(f"address_{answer.status_code}")
            try:
                body = answer.json()
            except ValueError:
                raise NotNowError("no_address") from None
            url = checked_url(body.get("url") if isinstance(body, dict) else None)
            return self._read(url, headers)
        except httpx.HTTPError as exc:
            raise NotNowError(exc.__class__.__name__) from None

    def _read(self, url: httpx.URL, headers: dict[str, str]) -> bytes:
        until = self._monotonic() + DOWNLOAD_SECONDS
        data = bytearray()
        with self._client.stream("GET", url, headers=headers, follow_redirects=False) as response:
            if response.status_code != 200:   # also a redirect
                raise NotNowError(f"picture_{response.status_code}")
            for chunk in response.iter_bytes(65_536):
                data += chunk
                if len(data) > images.MAX_UPLOAD_BYTES:
                    raise PhotoRejectedError("too_large")
                if self._monotonic() > until:
                    raise NotNowError("slow")
        return bytes(data)


class CustomerPhotos:
    def __init__(self, rpc: Rpc, storage: StorageClient, source: MediaSource | None, tokens: Tokens | None, *, monotonic: Callable[[], float] = time.monotonic) -> None:
        self._rpc, self._storage, self._source, self._tokens = rpc, storage, source, tokens   # no source: CUSTOMER_PHOTOS is off, files are only removed
        self._monotonic = monotonic

    def run(self, token: str) -> None:
        try:
            well = self._remove(token)
        except TokenRejected:
            raise
        except Exception as exc:   # the photos of today do not wait for it
            logger.error("customer photos: removing files failed (%s)", exc.__class__.__name__)
            well = True
        if not well:   # storage does not answer: nothing can be put there either
            return
        if self._source is not None and self._tokens is not None:
            self._fetch_due(token, self._source, self._tokens)

    def _remove(self, token: str) -> bool:
        """False: storage failed (the pass ends there; that pair is tried again in 15 minutes, the others with the next pass)."""
        until = self._monotonic() + REMOVE_SECONDS
        due = self._rpc.call(token, "scheduler_customer_photo_removals", {"p_limit": REMOVALS_PER_PASS})
        removed, done = 0, True
        for item in due if isinstance(due, list) else []:
            try:
                done = self._storage.remove_checked(token, BUCKET, list(paths(str(item["workspace_id"]), str(item["file_id"]))))
            except UpstreamError:
                done = False
            self._rpc.call(token, "scheduler_customer_photo_removed", {"p_file_id": item["file_id"], "p_done": done})
            removed += done
            if not done or self._monotonic() > until:
                break
        if removed or not done:
            logger.info("customer photos: removed=%d storage_failed=%d", removed, not done)
        return done

    def _fetch_due(self, token: str, source: MediaSource, tokens: Tokens) -> None:
        until = self._monotonic() + PASS_SECONDS
        said: dict[str, int] = {}
        for _ in range(PER_PASS):   # one at a time: a photo is only claimed when there is time for it
            claimed = self._rpc.call(token, "scheduler_customer_photos_claim", {"p_limit": 1})
            if not isinstance(claimed, list) or not claimed:
                break
            word = self._one(token, claimed[0], source, tokens)
            said[word] = said.get(word, 0) + 1
            if word == "storage_failed" or self._monotonic() > until:
                break
        if said:
            logger.info("customer photos: %s", " ".join(f"{k}={v}" for k, v in sorted(said.items())))

    def _one(self, token: str, item: dict[str, Any], source: MediaSource, tokens: Tokens) -> str:
        final = uploading = False
        try:
            access = tokens.get(str(item.get("token_ref") or ""))
            if access is None:
                raise NotNowError("no_token")
            photo = process_in_child(source.fetch(str(item["media_id"]), str(item["phone_number_id"]), access))
            large, small = paths(str(item["workspace_id"]), str(item["file_id"]))
            uploading = True
            self._storage.upload(token, BUCKET, large, photo.photo, "image/jpeg")
            self._storage.upload(token, BUCKET, small, photo.thumb, "image/jpeg")
            uploading = False
            if self._rpc.call(token, "scheduler_customer_photo_stored", {"p_photo_id": item["photo_id"], "p_file_id": item["file_id"], "p_width": photo.width, "p_height": photo.height}) is True:
                return "stored"
            word = "not_wanted"   # the person was erased while it was fetched
        except TokenRejected:
            raise
        except PhotoRejectedError as exc:
            word, final = f"refused_{exc.code}", True   # the bytes will not change
        except (NotNowError, PhotoNotNowError) as exc:
            word = str(exc)
        except Exception as exc:   # noqa: BLE001 - one photo never stops the others
            word = "storage_failed" if uploading else exc.__class__.__name__
        # an upload that gave up may still finish at storage: those files keep their date, an hour after the claim, and are taken out then
        self._rpc.call(token, "scheduler_customer_photo_failed", {"p_photo_id": item["photo_id"], "p_file_id": item["file_id"], "p_final": final, "p_uploading": uploading})
        return word


def photo_storage(storage_url: str, anon_key: str) -> HttpStorageClient:
    """Its own door to storage: it waits less than the others (the tick has two minutes for everything), and a browser keeps a photo no longer than its link works."""
    return HttpStorageClient(storage_url, anon_key, client=httpx.Client(timeout=httpx.Timeout(8.0, connect=3.0)), max_age=SIGNED_URL_SECONDS)


def build_customer_photos(settings: Settings, rest_url: str, anon_key: str, storage: StorageClient, *, rpc: Rpc | None = None) -> CustomerPhotos:
    """Always built: with CUSTOMER_PHOTOS off it only removes files."""
    from app.rpc_base import RpcClient
    from app.whatsapp.factory import token_resolver

    on = settings.customer_photos
    return CustomerPhotos(rpc or RpcClient(rest_url, anon_key, {}), storage, MediaSource(settings.whatsapp_api_base, settings.whatsapp_graph_version) if on else None, token_resolver(settings) if on else None)
