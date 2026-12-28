"""Catalogue data access behind an interface (Supabase PostgREST today). Every call carries the CALLER's JWT and the public key, so the database decides who may do what (every member reads; Owner and Admin
edit; the exact price is the Owner's, with a second factor) and every write is a SECURITY DEFINER function. Failures are classified by SQLSTATE only; data-layer text is never returned or logged."""

from __future__ import annotations

import logging
import uuid
from typing import Any, Protocol

import httpx

from app.catalogue.errors import (
    NeedsPhotoError,
    NothingToUndoError,
    PhotoFilesMissingError,
    TooManyPhotosError,
)
from app.crm.repository import classify_error
from app.tenancy.repository import MfaRequired, RepositoryError, UpstreamError

logger = logging.getLogger("app.catalogue.repository")

_ERRORS: dict[str, type[RepositoryError]] = {
    "SM521": NeedsPhotoError,
    "SM522": TooManyPhotosError,
    "SM523": PhotoFilesMissingError,
    "SM851": NothingToUndoError,
}


class CatalogueRepository(Protocol):
    def ensure_bucket(self, token: str, tenant_id: uuid.UUID) -> str: ...
    def save_item(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def save_product(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def add_photo(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def remove_photo(
        self, token: str, tenant_id: uuid.UUID, photo_id: uuid.UUID
    ) -> dict[str, Any]: ...
    def reorder(
        self, token: str, tenant_id: uuid.UUID, item_id: uuid.UUID, photo_ids: list[uuid.UUID]
    ) -> dict[str, Any]: ...
    def get_item(self, token: str, tenant_id: uuid.UUID, item_id: uuid.UUID) -> dict[str, Any]: ...

    def undo_price(self, token: str, tenant_id: uuid.UUID, item_id: uuid.UUID) -> dict[str, Any]: ...
    def prices_set(self, token: str, tenant_id: uuid.UUID, request_id: uuid.UUID, items: list[dict[str, Any]]) -> dict[str, Any]: ...
    def price_quote_fields_set(self, token: str, tenant_id: uuid.UUID, request_id: uuid.UUID, items: list[dict[str, Any]]) -> dict[str, Any]: ...
    def prices_gst_shop(self, token: str, tenant_id: uuid.UUID, preview: bool, gst_included: bool | None, gst_bps: int | None, replace_answered: bool = False) -> dict[str, Any]: ...
    def prices_gst_summary(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def set_quantity(
        self, token: str, tenant_id: uuid.UUID, item_id: uuid.UUID, quantity: int | None
    ) -> dict[str, Any]: ...
    def search(
        self, token: str, tenant_id: uuid.UUID, args: dict[str, Any], kind: str = "saree"
    ) -> list[dict[str, Any]]: ...


class PostgrestCatalogueRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: httpx.Client | None = None) -> None:
        self._anon_key = anon_key
        self._client = client or httpx.Client(
            base_url=rest_url, timeout=httpx.Timeout(10.0, connect=5.0)
        )

    def close(self) -> None:
        self._client.close()

    def _rpc(self, token: str, function: str, args: dict[str, Any]) -> Any:
        headers = {
            "apikey": self._anon_key,
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
        try:
            response = self._client.post(f"/rpc/{function}", json=args, headers=headers)
        except httpx.HTTPError as exc:
            logger.error("catalogue data layer unreachable: %s", exc.__class__.__name__)
            raise UpstreamError("data layer unreachable") from None
        if response.is_success:
            try:
                return response.json()
            except ValueError:
                raise UpstreamError("data layer returned a non-JSON body") from None
        try:
            body = response.json()
        except ValueError:
            body = None
        raise self._classify(response.status_code, body)

    @staticmethod
    def _classify(status: int, body: Any) -> Exception:
        code = str(body.get("code", "")) if isinstance(body, dict) else ""
        if code in _ERRORS:
            return _ERRORS[code](code)
        if code == "SM306":
            return MfaRequired(code)
        return classify_error(status, body)

    def rows(self, token: str, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
        """A plain read of a table with the caller's own token (998870: the GST answers of items for the price page)."""
        headers = {"apikey": self._anon_key, "Authorization": f"Bearer {token}", "Accept": "application/json"}
        try:
            response = self._client.get(path, params=params, headers=headers)
        except httpx.HTTPError as exc:
            logger.error("catalogue data layer unreachable: %s", exc.__class__.__name__)
            raise UpstreamError("data layer unreachable") from None
        if not response.is_success:
            try:
                body = response.json()
            except ValueError:
                body = None
            raise self._classify(response.status_code, body)
        try:
            result = response.json()
        except ValueError:
            raise UpstreamError("data layer returned a non-JSON body") from None
        if not isinstance(result, list):
            raise UpstreamError("unexpected rows")
        return [r for r in result if isinstance(r, dict)]

    def _object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        result = self._rpc(token, function, args)
        if not isinstance(result, dict):
            raise UpstreamError("unexpected function result")
        return result

    def ensure_bucket(self, token: str, tenant_id: uuid.UUID) -> str:
        result = self._rpc(token, "catalogue_ensure_bucket", {"p_tenant_id": str(tenant_id)})
        if not isinstance(result, str):
            raise UpstreamError("unexpected function result")
        return result

    def save_item(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        return self._object(token, "catalogue_item_save", args)

    def save_product(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        return self._object(token, "catalogue_product_save", args)

    def add_photo(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        return self._object(token, "catalogue_photo_add", args)

    def remove_photo(self, token: str, tenant_id: uuid.UUID, photo_id: uuid.UUID) -> dict[str, Any]:
        return self._object(
            token,
            "catalogue_photo_remove",
            {"p_tenant_id": str(tenant_id), "p_photo_id": str(photo_id)},
        )

    def reorder(
        self, token: str, tenant_id: uuid.UUID, item_id: uuid.UUID, photo_ids: list[uuid.UUID]
    ) -> dict[str, Any]:
        return self._object(
            token,
            "catalogue_photos_reorder",
            {
                "p_tenant_id": str(tenant_id),
                "p_item_id": str(item_id),
                "p_photo_ids": [str(p) for p in photo_ids],
            },
        )

    def undo_price(self, token: str, tenant_id: uuid.UUID, item_id: uuid.UUID) -> dict[str, Any]:
        return self._object(token, "catalogue_price_undo", {"p_tenant_id": str(tenant_id), "p_item_id": str(item_id)})

    def prices_set(self, token: str, tenant_id: uuid.UUID, request_id: uuid.UUID, items: list[dict[str, Any]]) -> dict[str, Any]:
        """One save for prices (migration 998865): all or nothing, repeatable by request_id."""
        return self._object(token, "prices_set", {"p_tenant_id": str(tenant_id), "p_request_id": str(request_id), "p_items": items})

    def price_quote_fields_set(self, token: str, tenant_id: uuid.UUID, request_id: uuid.UUID, items: list[dict[str, Any]]) -> dict[str, Any]:
        """GST rate, GST included and minimum quantity of items, entries and lists (migration 998869): all or nothing, repeatable by request_id."""
        return self._object(token, "price_quote_fields_set", {"p_tenant_id": str(tenant_id), "p_request_id": str(request_id), "p_items": items})

    def prices_gst_shop(self, token: str, tenant_id: uuid.UUID, preview: bool, gst_included: bool | None, gst_bps: int | None, replace_answered: bool = False) -> dict[str, Any]:
        """The shop's one GST question (migration 998869): the unanswered prices only unless replace_answered; never a minimum quantity; preview: only the counts."""
        return self._object(token, "prices_gst_shop", {"p_tenant_id": str(tenant_id), "p_preview": preview, "p_gst_included": gst_included, "p_gst_bps": gst_bps, "p_replace_answered": replace_answered})

    def prices_gst_summary(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """The shop's GST answers, read (migration 998870): counts per answer and the one answer every answered row agrees on (else null)."""
        return self._object(token, "prices_gst_summary", {"p_tenant_id": str(tenant_id)})

    def get_item(self, token: str, tenant_id: uuid.UUID, item_id: uuid.UUID) -> dict[str, Any]:
        return self._object(
            token, "catalogue_get", {"p_tenant_id": str(tenant_id), "p_item_id": str(item_id)}
        )

    def set_quantity(
        self, token: str, tenant_id: uuid.UUID, item_id: uuid.UUID, quantity: int | None
    ) -> dict[str, Any]:
        return self._object(
            token,
            "catalogue_quantity_set",
            {"p_tenant_id": str(tenant_id), "p_item_id": str(item_id), "p_quantity": quantity},
        )

    def search(
        self, token: str, tenant_id: uuid.UUID, args: dict[str, Any], kind: str = "saree"
    ) -> list[dict[str, Any]]:
        # job CN: the photo catalogue and the assistant's tool ask for "saree" (which also finds the products of a business type with photo_items), the materials screens for "material"
        result = self._rpc(
            token, "catalogue_search", {"p_tenant_id": str(tenant_id), "p_item_kind": kind, **args}
        )
        if not isinstance(result, list) or any(not isinstance(r, dict) for r in result):
            raise UpstreamError("unexpected search shape")
        return result
