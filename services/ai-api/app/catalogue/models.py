"""API-facing models of the catalogue (job AY, ADR 0069). The contract the web is built on: docs in the job AY report.

Photos are reached by SIGNED URLs that expire (`expires_in_seconds`): fetch them again when they have; never store one. A price band is words (`price_band_label`); an exact price (`price_paise`,
`price_text`) is there only when the Owner set one. Requests are closed: an unknown field is a 422. Nothing here carries a bucket, a storage path or a token."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StringConstraints

from app.catalogue.vocab import Colour, Fabric, Occasion, PriceBand, Stock, Zari

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Border = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CatalogueItemIn(_Strict):
    """The whole item at once; the same id again changes it. `active` can be true only while the item has a photo. `price_paise` is the EXACT price: leave the field OUT to keep it as it is; send a number to
    set it or `null` to clear it. Only the Owner, with a second factor, may send it at all."""

    name: Name
    fabric: Fabric
    colours: Annotated[list[Colour], Field(min_length=1, max_length=4)]
    zari: Zari = "none"
    border: Border | None = None
    occasions: Annotated[list[Occasion], Field(max_length=4)] = []
    # null = the shop gave no price range; always sent, so an old form that forgets it is still refused
    price_band: PriceBand | None
    stock_status: Stock = "in_stock"
    active: StrictBool = False
    price_paise: Annotated[int, Field(ge=100, le=100_000_000)] | None = None
    # true = the assistant knows this item on calls, false = it never mentions it. Leave it out unless the owner used that switch: then hiding a shown item sets false, showing it sets true, and a new item starts with true.
    # Sent, it wins over both
    assistant_may_tell: StrictBool | None = None


class CatalogueProductIn(_Strict):
    """An item with photos in a business's own words (module `photo_items`, 25 Dec 2026): a name is enough. Like CatalogueItemIn, without the saree fields; `price_paise` the same way (left out = kept, null = cleared), up to Rs 100 crore."""

    name: Name
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    colours: Annotated[list[Colour], Field(max_length=4)] = []
    price_band: PriceBand | None = None
    stock_status: Stock = "in_stock"
    active: StrictBool = False
    price_paise: Annotated[int, Field(ge=100, le=100_000_000_000)] | None = None
    assistant_may_tell: StrictBool | None = None


class ReorderIn(_Strict):
    photo_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=8)]


class PhotoOut(_Strict):
    id: uuid.UUID
    # 1 = the cover
    position: int
    url: str | None
    thumb_url: str | None
    width: int
    height: int
    bytes: int
    expires_in_seconds: int


class CategoryRef(_Strict):
    """The shop's own category of an item (docs/contracts/categories.md)."""

    id: uuid.UUID
    name: str


class ItemBase(_Strict):
    id: uuid.UUID
    name: str
    # "product" = an item of a business type with `photo_items`: no fabric, zari, border or occasion, and maybe a description
    item_kind: Literal["saree", "product"] = "saree"
    description: str | None = None
    fabric: Fabric | None
    fabric_label: str | None
    colours: list[Colour]
    zari: Zari
    border: str | None
    occasions: list[Occasion]
    # null = no price range: nothing is made up, the shop tells the price
    price_band: PriceBand | None
    price_band_label: str | None
    # the exact price, only when the Owner set one
    price_paise: int | None
    price_text: str | None
    stock_status: Stock
    stock_label: str
    # how many are in stock, when the owner counts them (null: not counted; the stock status says it)
    quantity: int | None = None
    # the same count under the name "What you sell" uses (jobs contract 1.1 W3): null = not counted, 0 = sold out, n = n in stock
    stock_count: int | None = Field(default=None, ge=0)
    active: bool
    # does the assistant know this item on calls? This alone decides, shown to customers or not
    assistant_may_tell: bool = True
    # the shop's own category, or none; set through POST /categories/assign
    category: CategoryRef | None = None
    # the saved GST answers (998869; null = not answered): the rate in basis points, whether the price includes GST, the smallest quantity sold at this price
    gst_bps: int | None = None
    gst_included: bool | None = None
    min_qty: int | None = None
    photo_count: int
    created_at: datetime
    updated_at: datetime
    # who last changed the item (a display name; only a member of this business is ever named; null for a system change)
    updated_by_name: str | None = None


class CatalogueItemSummary(ItemBase):
    """A list row: the cover photo only."""

    cover: PhotoOut | None


class CatalogueItemOut(ItemBase):
    photos: list[PhotoOut]


class CatalogueListOut(_Strict):
    items: list[CatalogueItemSummary]
    next_cursor: str | None


class SaveResultOut(_Strict):
    item: CatalogueItemOut
    created: bool


class PhotoResultOut(_Strict):
    photo: PhotoOut
    replayed: bool
    item: CatalogueItemOut


class QuantityIn(_Strict):
    """How many are in stock: a whole number from 0 to 1,000,000, or null to stop counting."""

    quantity: StrictInt | None = Field(ge=0, le=1_000_000)
