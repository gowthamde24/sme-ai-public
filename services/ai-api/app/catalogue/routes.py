"""The catalogue under /v1/tenants/{tenant_id}/catalogue/... (job AY, ADR 0069).

Authorization, in order, for every endpoint: a valid JWT (401); membership of the tenant in the PATH (404); a role (403: every member reads; Owner and Admin write; only the Owner sets or clears an EXACT
price, with a second factor: 403 mfa_required); then the database decides again (row-level security, the storage rules, the photo limit). Nothing here names a storage path or a bucket: the database derives them.

A photo is uploaded as the RAW BODY of a POST with the photo's own Content-Type (image/jpeg, image/png or image/webp; at most 5 MB): the server decodes it, applies the camera's orientation, drops every piece of
metadata (EXIF, GPS), resizes it to at most 1280 px and makes a 320 px thumbnail, and stores both in the business's private bucket. Photos are shown by signed URLs that expire.

NOTE: no `from __future__ import annotations` here, for the same reason as app/orders/routes.py (request models are attached to the endpoint signatures at registration time)."""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app import gst_fields, paging
from app.auth.deps import AnyMember, Runtime, TenantContext, get_runtime, require_tenant_role
from app.catalogue import service
from app.catalogue.errors import NothingToUndoError
from app.catalogue.images import MAX_UPLOAD_BYTES
from app.catalogue.models import (
    CatalogueItemIn,
    CatalogueItemOut,
    CatalogueListOut,
    CatalogueProductIn,
    PhotoResultOut,
    QuantityIn,
    ReorderIn,
    SaveResultOut,
)
from app.catalogue.vocab import COLOURS, FABRICS, OCCASIONS, PRICE_BANDS
from app.crm.models import parse_uuid
from app.errors import ApiError, not_found
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}/catalogue", tags=["catalogue"])

RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
OwnerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, strong=True))]
Limit = Annotated[int, Query(ge=1, le=50)]


def _repo(runtime: Runtime) -> Any:
    if runtime.catalogue is None:
        raise ApiError(503, "catalogue_unavailable", "The catalogue is not available right now.")
    return runtime.catalogue


def _row_id(raw: str) -> uuid.UUID:
    parsed = parse_uuid(raw)
    if parsed is None:
        raise not_found()
    return parsed


def _gst(runtime: Runtime, ctx: TenantContext, ids: list[str]) -> dict[str, dict[str, Any]]:
    """998870: the saved GST answers of these items, read with the caller's token (members read items; RLS decides). An old data layer without the read: none."""
    rows = getattr(_repo(runtime), "rows", None)
    return gst_fields.read(rows, ctx.principal.token, ctx.tenant.id, "catalogue_items", ids) if callable(rows) else {}


def _item(runtime: Runtime, ctx: TenantContext, item_id: uuid.UUID) -> CatalogueItemOut:
    row = _repo(runtime).get_item(ctx.principal.token, ctx.tenant.id, item_id)
    if (
        row.get("item_kind") == "material"
    ):  # job CN: a building material has its own screens (/materials/items); it is not a saree
        raise not_found()
    urls = service.sign_urls(
        runtime.catalogue_storage, ctx.principal.token, row.get("photos") or []
    )
    out = service.item_out(row, urls)
    return out.model_copy(update=_gst(runtime, ctx, [str(out.id)]).get(str(out.id), {}))


def _csv(raw: str | None, allowed: tuple[str, ...]) -> list[str] | None:
    if raw is None or raw == "":
        return None
    values = [v.strip() for v in raw.split(",") if v.strip()]
    if any(v not in allowed for v in values):
        raise ApiError(422, "validation_error", "Invalid input.")
    return values


@router.get("/items", response_model=CatalogueListOut)
def list_items(
    ctx: AnyMember,
    runtime: RuntimeDep,
    fabric: str | None = None,
    colour: str | None = None,
    occasion: str | None = None,
    price_band: str | None = None,
    in_stock: bool = False,
    include_inactive: bool = False,
    category: str | None = None,
    after: str | None = None,
    limit: Limit = 20,
) -> CatalogueListOut:
    """The catalogue, in a fixed order: in stock, few left, made to order, then by name. `colour`, `occasion` and `price_band` take one or several words separated by commas (any of them matches). `category` is the id of one of the shop's categories, or `none`. Every member
    reads; `include_inactive` is honoured for the Owner and Admin only. Only items with a photo are ever active."""
    if fabric is not None and fabric not in FABRICS:
        raise ApiError(422, "validation_error", "Invalid input.")
    rows = _repo(runtime).search(
        ctx.principal.token,
        ctx.tenant.id,
        service.search_args(
            fabric=fabric,
            colours=_csv(colour, COLOURS),
            occasions=_csv(occasion, OCCASIONS),
            price_bands=_csv(price_band, PRICE_BANDS),
            in_stock_only=in_stock,
            include_inactive=include_inactive,
            limit=paging.ask(limit, 50),
            after=service.decode_cursor(after),
            category=category,
        ),
    )
    rows, more = paging.cut(rows, limit, 50)
    covers = [r["photos"][0] for r in rows if r.get("photos")]
    urls = service.sign_urls(runtime.catalogue_storage, ctx.principal.token, covers)
    gst = _gst(runtime, ctx, [str(r.get("id")) for r in rows])
    summaries = [service.summary_out(r, urls) for r in rows]
    return CatalogueListOut(
        items=[s.model_copy(update=gst.get(str(s.id), {})) for s in summaries],
        next_cursor=service.next_cursor(rows, limit) if more else None,
    )


@router.get("/items/{item_id}", response_model=CatalogueItemOut)
def get_item(item_id: str, ctx: AnyMember, runtime: RuntimeDep) -> CatalogueItemOut:
    return _item(runtime, ctx, _row_id(item_id))


@router.put("/items/{item_id}", response_model=SaveResultOut)
def put_item(
    item_id: str, body: CatalogueItemIn, ctx: OwnerAdmin, runtime: RuntimeDep
) -> SaveResultOut:
    """Create or change an item (the id is the caller's, so a retry is safe). Owner and Admin. `price_paise` sets or clears the EXACT price (Owner, second factor); leave it out to keep it."""
    iid = _row_id(item_id)
    change_price = "price_paise" in body.model_fields_set
    saved = _repo(runtime).save_item(
        ctx.principal.token,
        {
            "p_item_id": str(iid),
            "p_tenant_id": str(ctx.tenant.id),
            "p_name": body.name,
            "p_fabric": body.fabric,
            "p_colours": body.colours,
            "p_zari": body.zari,
            "p_border": body.border,
            "p_occasions": body.occasions,
            "p_price_band": body.price_band,
            "p_stock_status": body.stock_status,
            "p_active": body.active,
            "p_price_paise": body.price_paise if change_price else None,
            "p_change_price": change_price,
            **({} if body.assistant_may_tell is None else {"p_assistant_may_tell": body.assistant_may_tell}),   # only when it was sent: a database without the switch still saves the item
        },
    )
    return SaveResultOut(item=_item(runtime, ctx, iid), created=saved.get("created") is True)


@router.get("/products/{item_id}", response_model=CatalogueItemOut)
def get_product(item_id: str, ctx: AnyMember, runtime: RuntimeDep) -> CatalogueItemOut:
    """One item with photos of a business type with `photo_items` (the same answer as /items/{item_id}); a saree is not one."""
    item = _item(runtime, ctx, _row_id(item_id))
    if item.item_kind != "product":
        raise not_found()
    return item


@router.put("/products/{item_id}", response_model=SaveResultOut)
def put_product(
    item_id: str, body: CatalogueProductIn, ctx: OwnerAdmin, runtime: RuntimeDep
) -> SaveResultOut:
    """Create or change an item with photos: a name, and what the business wants to say about it. The rules of PUT /items/{item_id} (the caller's id, Owner and Admin, the exact price the Owner's). 409 module_off for a business type without `photo_items`."""
    iid = _row_id(item_id)
    change_price = "price_paise" in body.model_fields_set
    saved = _repo(runtime).save_product(
        ctx.principal.token,
        {
            "p_item_id": str(iid),
            "p_tenant_id": str(ctx.tenant.id),
            "p_name": body.name,
            "p_description": body.description or None,
            "p_colours": body.colours or None,
            "p_price_band": body.price_band,
            "p_stock_status": body.stock_status,
            "p_active": body.active,
            "p_price_paise": body.price_paise if change_price else None,
            "p_change_price": change_price,
            "p_assistant_may_tell": body.assistant_may_tell,
        },
    )
    return SaveResultOut(item=_item(runtime, ctx, iid), created=saved.get("created") is True)


@router.post("/items/{item_id}/undo-price", response_model=CatalogueItemOut)
def undo_price(item_id: str, ctx: OwnerStrong, runtime: RuntimeDep) -> CatalogueItemOut:
    """Put back the price the item had before its LAST price change, if that change is under 30 days old and was not itself an undo (28 Nov 2026). The Owner only; a second factor only when the Owner turned one on. The undo is recorded."""
    iid = _row_id(item_id)
    try:
        _repo(runtime).undo_price(ctx.principal.token, ctx.tenant.id, iid)
    except NothingToUndoError:
        raise ApiError(409, "nothing_to_undo", "There is no price change to undo for this item.", extra={"reason": "nothing_to_undo", "fields": ["nothing_to_undo"]}) from None
    return _item(runtime, ctx, iid)


@router.put("/items/{item_id}/quantity", response_model=CatalogueItemOut)
def put_quantity(
    item_id: str, body: QuantityIn, ctx: OwnerAdmin, runtime: RuntimeDep
) -> CatalogueItemOut:
    """Set how many of an item are in stock ("2 red Kanchi left"), or null to stop counting. Owner and Admin. Setting the same number again changes nothing (a retry is safe). With a count, the item
    is low stock at 3 or fewer; without one, when its status is "few left". 0 marks it out of stock; a number above 0 marks it in stock again only if it was out because its count was 0. If the answer
    still says `out_of_stock` with a count above 0, the owner marked it by hand: ask them whether it is back in stock. The assistant's tool for this is a WRITE: it always shows the plan card first."""
    iid = _row_id(item_id)
    _item(runtime, ctx, iid)  # a saree of this workspace (a building material has its own screens)
    _repo(runtime).set_quantity(ctx.principal.token, ctx.tenant.id, iid, body.quantity)
    return _item(runtime, ctx, iid)


@router.post("/items/{item_id}/photos", response_model=PhotoResultOut)
async def upload_photo(
    item_id: str,
    request: Request,
    ctx: OwnerAdmin,
    runtime: RuntimeDep,
    photo_id: str | None = None,
) -> PhotoResultOut:
    """Add a photo to an item (up to 8). The BODY is the photo itself with its Content-Type; `photo_id` (a UUID of the caller's) makes a retry safe. Owner and Admin."""
    iid = _row_id(item_id)
    pid = _row_id(photo_id) if photo_id is not None else uuid.uuid4()
    repository = _repo(runtime)
    if runtime.catalogue_storage is None:
        raise ApiError(503, "catalogue_unavailable", "The catalogue is not available right now.")
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > MAX_UPLOAD_BYTES + 65536:
        raise ApiError(413, "photo_too_large", "That photo is bigger than 5 MB.")
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_UPLOAD_BYTES + 65536:
            raise ApiError(413, "photo_too_large", "That photo is bigger than 5 MB.")
        chunks.append(chunk)
    data = b"".join(chunks)
    storage = runtime.catalogue_storage
    result = await run_in_threadpool(
        service.store_photo,
        repository,
        storage,
        ctx.principal.token,
        ctx.tenant.id,
        iid,
        pid,
        data,
        (request.headers.get("content-type") or ""),
    )
    item = await run_in_threadpool(_item, runtime, ctx, iid)
    photo = next((p for p in item.photos if p.id == pid), None)
    if (
        photo is None
    ):  # registered but not readable back: not possible unless the item changed under us
        raise ApiError(502, "upstream_error", "The data layer failed.")
    return PhotoResultOut(photo=photo, replayed=result.get("replayed") is True, item=item)


@router.post("/photos/{photo_id}/remove", response_model=CatalogueItemOut)
def remove_photo(photo_id: str, ctx: OwnerAdmin, runtime: RuntimeDep) -> CatalogueItemOut:
    """Take a photo off its item (Owner, Admin). The record stays (a message already sent may refer to it). An ACTIVE item keeps at least one photo: make it inactive first."""
    pid = _row_id(photo_id)
    repository = _repo(runtime)
    # the item is found from the photo through the database's own reads: the photo's item id comes back from the removal's own item read
    row = repository.remove_photo(ctx.principal.token, ctx.tenant.id, pid)
    item_id = row.get("item_id")
    if item_id is None:
        raise ApiError(502, "upstream_error", "The data layer failed.")
    return _item(runtime, ctx, uuid.UUID(str(item_id)))


@router.put("/items/{item_id}/photos/order", response_model=CatalogueItemOut)
def reorder_photos(
    item_id: str, body: ReorderIn, ctx: OwnerAdmin, runtime: RuntimeDep
) -> CatalogueItemOut:
    """Put the item's live photos in this order (every live photo exactly once); the first is the cover."""
    iid = _row_id(item_id)
    _repo(runtime).reorder(ctx.principal.token, ctx.tenant.id, iid, body.photo_ids)
    return _item(runtime, ctx, iid)


# ------------------------------------------------------------------------------------------------ one save for prices (998865)
prices_router = APIRouter(prefix="/v1/tenants/{tenant_id}", tags=["catalogue"])


# 998870: why a price is not in the quote store, in words the app can show; the codes are the database's (app.quote_prices_follow)
PRICE_TOO_HIGH = "Prices above Rs 10,00,000 cannot be put in a quote yet."
QUOTES_REASONS = ("quotes_off", "none_ready", "unchanged", "too_many_rows")


def _quote_words(result: dict[str, Any]) -> dict[str, Any]:
    """A quote-store row the database names 'price_too_high' carries the plain sentence too (never dropped silently)."""
    for row in result.get("quotes_missing") or []:
        if isinstance(row, dict) and "price_too_high" in (row.get("missing") or []):
            row["message"] = PRICE_TOO_HIGH
    return result


class PriceRowIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["catalogue", "entry", "list_row"]
    id: uuid.UUID
    column: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]{0,29}$")
    price_paise: int | None


class PricesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: uuid.UUID
    items: list[PriceRowIn] = Field(min_length=1, max_length=100)


@prices_router.post("/prices")
def set_prices(body: PricesIn, ctx: OwnerStrong, runtime: RuntimeDep) -> JSONResponse:
    """One save for the prices of catalogue items, "What you sell" entries and list rows: only the price, all or nothing, repeatable with the same request_id. 200 with
    `ok: true`; 409 with the same body and `ok: false` when a row is refused (it says which and why; nothing was saved). After a save the quote price list follows the items
    (migration 998870): `quotes_updated` is true when a new price list version was written, and `quotes_missing` names the catalogue items and entries of the call that are
    not quote-ready ([{kind, id, missing: gst | gst_included | min_qty | price | price_from | price_too_high, message?}]; a price_too_high row carries the sentence PRICE_TOO_HIGH);
    when no version was written, `quotes_reason` says why (QUOTES_REASONS: quotes_off, none_ready, unchanged, too_many_rows); the save itself has succeeded. When the last
    quotable price leaves, an EMPTY version is written (the old price never stays quotable).
    GST rate 0 counts as answered ("we do not charge GST"). List rows are not in the quote store yet. The Owner (second factor if turned on)."""
    rows = [{"kind": r.kind, "id": str(r.id), **({"column": r.column} if r.column is not None else {}), "price_paise": r.price_paise} for r in body.items]
    result = _quote_words(_repo(runtime).prices_set(ctx.principal.token, ctx.tenant.id, body.request_id, rows))
    return JSONResponse(status_code=200 if result.get("ok") is True else 409, content=result)


# ------------------------------------------------------------------------------------------------ GST fields and the shop's GST question (998869)
GstBps = Annotated[int, Field(strict=True, ge=0, le=10000)]   # basis points: 500 = 5%, 1250 = 12.5%
MinQty = Annotated[int, Field(strict=True, ge=1, le=10000)]
ONE_DECIMAL = "The GST rate takes at most one decimal (for example 12.5)."


def _one_decimal(*rates: int | None) -> None:
    """The reply writes the rate as a whole number or with one decimal (scheduler_price_reply_submit reads no more): 1250 yes, 1225 no."""
    if any(r is not None and r % 10 for r in rates):
        raise ApiError(422, "validation_error", ONE_DECIMAL, extra={"fields": ["gst_bps"]})


class QuoteFieldRowIn(BaseModel):
    """Each field may be left out: a left-out field keeps the saved value, an explicit null clears it (at least one field; a list has no min_qty)."""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["catalogue", "entry", "list"]
    id: uuid.UUID
    gst_bps: GstBps | None = None
    gst_included: Annotated[bool, Field(strict=True)] | None = None
    min_qty: MinQty | None = None

    @model_validator(mode="after")
    def _says_something(self) -> "QuoteFieldRowIn":
        if not ({"gst_bps", "gst_included"} | ({"min_qty"} if self.kind != "list" else set())) & self.model_fields_set:
            raise ValueError("a row needs at least one field")
        return self

    def given(self) -> dict[str, Any]:
        """The row for the database: only the fields that were sent (null included)."""
        return {"kind": self.kind, "id": str(self.id), **{k: getattr(self, k) for k in ("gst_bps", "gst_included", "min_qty") if k in self.model_fields_set}}


class QuoteFieldsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: uuid.UUID
    items: list[QuoteFieldRowIn] = Field(min_length=1, max_length=100)


class GstShopIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preview: Annotated[bool, Field(strict=True)]
    gst_included: Annotated[bool, Field(strict=True)] | None
    gst_bps: GstBps | None
    replace_answered: Annotated[bool, Field(strict=True)] = False   # false: only the rows whose GST is unanswered; answers already given stay


@prices_router.post("/prices/quote-fields")
def set_quote_fields(body: QuoteFieldsIn, ctx: OwnerStrong, runtime: RuntimeDep) -> JSONResponse:
    """GST rate (basis points), GST included and minimum quantity of catalogue items, "What you sell" entries and lists (a list: one GST answer for all its prices, no minimum
    quantity): only these fields, all or nothing, repeatable with the same request_id. A left-out field keeps the saved value, an explicit null clears it. 200 with `ok: true`;
    409 with the same body and `ok: false` when a row is refused (which and why; nothing was saved). `quotes_updated`, `quotes_missing` and `quotes_reason` as for POST /prices (998870).
    The Owner (second factor if turned on)."""
    _one_decimal(*(r.gst_bps for r in body.items))
    rows = [r.given() for r in body.items]
    result = _quote_words(_repo(runtime).price_quote_fields_set(ctx.principal.token, ctx.tenant.id, body.request_id, rows))
    return JSONResponse(status_code=200 if result.get("ok") is True else 409, content=result)


@prices_router.get("/prices/gst")
def get_shop_gst(ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    """The shop's GST answers, read (migration 998870): {included, extra, none, not_answered, unclear} counted over the catalogue items, "What you sell" entries and lists
    with prices, and `answer`: {kind: included | extra | none, gst_bps} when every answered price gives the same answer (extra: the same rate), else null. Derived from
    the rows, nothing stored. The Owner or an Admin; reading needs no second factor."""
    summary: dict[str, Any] = _repo(runtime).prices_gst_summary(ctx.principal.token, ctx.tenant.id)
    return summary


@prices_router.post("/prices/gst")
def set_shop_gst(body: GstShopIn, ctx: OwnerStrong, runtime: RuntimeDep) -> JSONResponse:
    """The shop's one GST question: included (gst_included true), extra at a rate (false + gst_bps), "we do not charge GST" (gst_bps 0). It fills only the prices whose GST is
    unanswered, unless replace_answered is true (then all null clears); it never touches a minimum quantity. preview true: only the counts, with `already_answered`. 200 with
    `ok: true`; 409 with the same body (`reason: rate_needed`) when GST is extra and no rate is given (nothing was written). A save (not a preview) also brings the quote store
    up to date with ONE new version for every row it changed: `quotes_updated`, `quotes_missing` and `quotes_reason` as for POST /prices (998870). The Owner (second factor if turned on)."""
    _one_decimal(body.gst_bps)
    result = _quote_words(_repo(runtime).prices_gst_shop(ctx.principal.token, ctx.tenant.id, body.preview, body.gst_included, body.gst_bps, body.replace_answered))
    return JSONResponse(status_code=200 if result.get("ok") is True else 409, content=result)
