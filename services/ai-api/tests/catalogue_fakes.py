"""In-memory CatalogueRepository and StorageClient for the HTTP tests (job AY). They record every call with the caller's token and answer from what the test planted; they decide NOTHING (the photo limit,
the roles, the exact price and the search are the database's, tested in pgTAP 80 and tests/integration/test_catalogue_api.py)."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

T1 = "2026-10-10T10:00:00+00:00"
BUCKET_PREFIX = "cat-"


def photo_row(item_id: str, photo_id: str, position: int = 1, tenant: str = "t") -> dict[str, Any]:
    return {
        "id": photo_id,
        "position": position,
        "bucket": f"{BUCKET_PREFIX}{tenant}",
        "path": f"{item_id}/{photo_id}.jpg",
        "thumb_path": f"{item_id}/{photo_id}_t.jpg",
        "width": 640,
        "height": 800,
        "bytes": 120_000,
    }


def item_row(
    item_id: str, photos: list[dict[str, Any]] | None = None, **over: Any
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": item_id,
        "name": "Maroon Kanchi pattu",
        "fabric": "kanchi_pattu",
        "colours": ["maroon"],
        "zari": "rich",
        "border": "Contrast border",
        "occasions": ["wedding"],
        "price_band": "25k_50k",
        "price_paise": None,
        "stock_status": "in_stock",
        "active": True,
        "created_at": T1,
        "updated_at": T1,
        "photos": photos if photos is not None else [],
        "rank": 0,
    }
    row.update(over)
    return row


class FakeCatalogue:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, Any]]] = []
        self.items: dict[str, dict[str, Any]] = {}
        self.raise_next: Exception | None = None
        self.nothing_to_undo = False
        self.undo_to: int | None = None
        # 998870: what the database answers about the quote store after a successful price or GST save
        self.quotes_updated = False
        self.quotes_missing: list[dict[str, Any]] = []

    def _log(self, name: str, token: str, args: dict[str, Any]) -> None:
        self.calls.append((name, token, args))
        if self.raise_next is not None:
            error, self.raise_next = self.raise_next, None
            raise error

    def names(self) -> list[str]:
        return [c[0] for c in self.calls]

    def last(self, name: str) -> dict[str, Any]:
        return [c for c in self.calls if c[0] == name][-1][2]

    def ensure_bucket(self, token: str, tenant_id: uuid.UUID) -> str:
        self._log("catalogue_ensure_bucket", token, {"p_tenant_id": str(tenant_id)})
        return f"{BUCKET_PREFIX}{tenant_id}"

    def save_item(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._log("catalogue_item_save", token, args)
        created = args["p_item_id"] not in self.items
        old = self.items.get(args["p_item_id"], {})
        self.items[args["p_item_id"]] = item_row(
            args["p_item_id"],
            old.get("photos", []),
            name=args["p_name"],
            fabric=args["p_fabric"],
            colours=args["p_colours"],
            zari=args["p_zari"],
            border=args["p_border"],
            occasions=args["p_occasions"],
            price_band=args["p_price_band"],
            stock_status=args["p_stock_status"],
            active=args["p_active"],
            assistant_may_tell=args.get("p_assistant_may_tell", old.get("assistant_may_tell", True)),
            price_paise=args["p_price_paise"] if args["p_change_price"] else old.get("price_paise"),
        )
        return {"id": args["p_item_id"], "active": args["p_active"], "created": created}

    def save_product(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._log("catalogue_product_save", token, args)
        old = self.items.get(args["p_item_id"], {})
        self.items[args["p_item_id"]] = item_row(
            args["p_item_id"], old.get("photos", []), item_kind="product", name=args["p_name"], description=args["p_description"], fabric=None, colours=args["p_colours"], zari="none", border=None, occasions=[],
            price_band=args["p_price_band"], stock_status=args["p_stock_status"], active=args["p_active"], assistant_may_tell=args["p_assistant_may_tell"] is not False,
            price_paise=args["p_price_paise"] if args["p_change_price"] else old.get("price_paise"),
        )
        return {"id": args["p_item_id"], "active": args["p_active"], "created": not old}

    def add_photo(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._log("catalogue_photo_add", token, args)
        if args["p_item_id"] not in self.items:
            from app.crm.repository import InvalidReferenceError

            raise InvalidReferenceError("23503")
        item = self.items[args["p_item_id"]]
        existing = next((p for p in item["photos"] if p["id"] == args["p_photo_id"]), None)
        if existing is not None:
            return {"id": existing["id"], "position": existing["position"], "replayed": True}
        photo = photo_row(
            args["p_item_id"], args["p_photo_id"], len(item["photos"]) + 1, str(args["p_tenant_id"])
        )
        photo.update(width=args["p_width"], height=args["p_height"], bytes=args["p_bytes"])
        item["photos"].append(photo)
        return {"id": photo["id"], "position": photo["position"], "replayed": False}

    def remove_photo(self, token: str, tenant_id: uuid.UUID, photo_id: uuid.UUID) -> dict[str, Any]:
        self._log(
            "catalogue_photo_remove",
            token,
            {"p_tenant_id": str(tenant_id), "p_photo_id": str(photo_id)},
        )
        for item in self.items.values():
            for p in item["photos"]:
                if p["id"] == str(photo_id):
                    item["photos"].remove(p)
                    return {"id": str(photo_id), "item_id": item["id"], "replayed": False}
        raise KeyError(photo_id)

    def reorder(
        self, token: str, tenant_id: uuid.UUID, item_id: uuid.UUID, photo_ids: list[uuid.UUID]
    ) -> dict[str, Any]:
        self._log(
            "catalogue_photos_reorder",
            token,
            {"p_item_id": str(item_id), "p_photo_ids": [str(p) for p in photo_ids]},
        )
        item = self.items[str(item_id)]
        by_id = {p["id"]: p for p in item["photos"]}
        item["photos"] = [dict(by_id[str(pid)], position=n) for n, pid in enumerate(photo_ids, 1)]
        return {"item_id": str(item_id)}

    def prices_set(self, token: str, tenant_id: uuid.UUID, request_id: uuid.UUID, items: list[dict[str, Any]]) -> dict[str, Any]:
        self._log("prices_set", token, {"p_request_id": str(request_id), "p_items": items})
        bad = [i for i in items if i["kind"] == "catalogue" and i["id"] not in self.items]
        rows = [{**i, "result": ("refused" if i in bad else "not_saved") if bad else "saved", **({"reason": "not_found"} if i in bad else {})} for i in items]
        out = {"request_id": str(request_id), "replayed": False, "quotes_updated": self.quotes_updated and not bad, "ok": not bad, "items": rows}
        return out if bad else out | {"quotes_missing": self.quotes_missing}

    def price_quote_fields_set(self, token: str, tenant_id: uuid.UUID, request_id: uuid.UUID, items: list[dict[str, Any]]) -> dict[str, Any]:
        self._log("price_quote_fields_set", token, {"p_request_id": str(request_id), "p_items": items})
        bad = [i for i in items if i["kind"] == "catalogue" and i["id"] not in self.items]
        rows = [{**i, "result": ("refused" if i in bad else "not_saved") if bad else "saved", **({"reason": "not_found"} if i in bad else {})} for i in items]
        out = {"request_id": str(request_id), "replayed": False, "quotes_updated": self.quotes_updated and not bad, "ok": not bad, "items": rows}
        return out if bad else out | {"quotes_missing": self.quotes_missing}

    def prices_gst_shop(self, token: str, tenant_id: uuid.UUID, preview: bool, gst_included: bool | None, gst_bps: int | None, replace_answered: bool = False) -> dict[str, Any]:
        self._log("prices_gst_shop", token, {"p_preview": preview, "p_gst_included": gst_included, "p_gst_bps": gst_bps, "p_replace_answered": replace_answered})
        if gst_included is False and gst_bps is None:
            return {"ok": False, "reason": "rate_needed", "preview": preview}
        counts = {"ok": True, "preview": preview, "replace_answered": replace_answered, "catalogue": len(self.items), "entries": 0, "lists": 0, "list_prices": 0, "already_answered": 0}
        return counts if preview else counts | {"changed": {"catalogue": len(self.items), "entries": 0, "lists": 0}, "quotes_updated": self.quotes_updated, "quotes_missing": self.quotes_missing}

    def prices_gst_summary(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._log("prices_gst_summary", token, {"p_tenant_id": str(tenant_id)})
        return {"included": len(self.items), "extra": 0, "none": 0, "not_answered": 0, "unclear": 0, "answer": {"kind": "included", "gst_bps": None} if self.items else None}

    def undo_price(self, token: str, tenant_id: uuid.UUID, item_id: uuid.UUID) -> dict[str, Any]:
        self._log("catalogue_price_undo", token, {"p_item_id": str(item_id)})
        if str(item_id) not in self.items:
            from app.crm.repository import NotFoundError

            raise NotFoundError("23503")
        if self.nothing_to_undo:
            from app.catalogue.errors import NothingToUndoError

            raise NothingToUndoError("SM851")
        self.items[str(item_id)] = {**self.items[str(item_id)], "price_paise": self.undo_to}
        return dict(self.items[str(item_id)])

    def get_item(self, token: str, tenant_id: uuid.UUID, item_id: uuid.UUID) -> dict[str, Any]:
        self._log("catalogue_get", token, {"p_item_id": str(item_id)})
        if str(item_id) not in self.items:
            from app.crm.repository import InvalidReferenceError

            raise InvalidReferenceError("23503")
        return dict(self.items[str(item_id)])

    def set_quantity(
        self, token: str, tenant_id: uuid.UUID, item_id: uuid.UUID, quantity: int | None
    ) -> dict[str, Any]:
        self._log(
            "catalogue_quantity_set", token, {"p_item_id": str(item_id), "p_quantity": quantity}
        )
        self.items[str(item_id)]["quantity"] = quantity
        return dict(self.items[str(item_id)])

    def search(
        self, token: str, tenant_id: uuid.UUID, args: dict[str, Any], kind: str = "saree"
    ) -> list[dict[str, Any]]:
        self._log("catalogue_search", token, args)
        rows = [r for r in self.items.values() if r["active"] or args["p_include_inactive"]]
        return [dict(r) for r in rows[: args["p_limit"]]]


class FakeStorage:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str, Any]] = []
        self.objects: dict[tuple[str, str], bytes] = {}
        self.fail_sign = False
        self.expires: list[int] = []

    def upload(self, token: str, bucket: str, path: str, data: bytes, content_type: str) -> None:
        self.calls.append(("upload", token, bucket, (path, content_type, len(data))))
        self.objects[(bucket, path)] = data

    def sign(self, token: str, bucket: str, paths: list[str], expires: int = 600) -> dict[str, str]:
        self.calls.append(("sign", token, bucket, list(paths)))
        self.expires.append(expires)
        if self.fail_sign:
            from app.tenancy.repository import UpstreamError

            raise UpstreamError("storage down")
        return {p: f"http://storage.local/object/sign/{bucket}/{p}?token=abc" for p in paths}

    def remove(self, token: str, bucket: str, paths: list[str]) -> None:
        self.calls.append(("remove", token, bucket, list(paths)))
        for p in paths:
            self.objects.pop((bucket, p), None)

    def remove_checked(self, token: str, bucket: str, paths: list[str]) -> bool:
        self.calls.append(("remove_checked", token, bucket, list(paths)))
        if getattr(self, "fail_remove", False):
            return False
        for p in paths:
            self.objects.pop((bucket, p), None)
        return True
