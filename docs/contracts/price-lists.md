# Contract: price lists (C1 to C2)

Existing (rehearsal step 5): `POST /price-lists/import/preview` and `POST /price-lists/import` (Owner or Admin, second factor): check a file and make one VERSION from it.

## GET /price-lists/current (15 Nov 2026, for the Price lists page)

`GET /v1/tenants/{t}/price-lists/current` (Owner, Admin, Sales; read only, no second factor): what is loaded now.
```json
{ "current":  { "version_id": uuid, "version_no": 2, "effective_from": "2026-11-13", "item_count": 7, "created_at": "...",
                "sample": [ { "sku", "name", "sale_unit", "unit_price_paise", "minimum_order_quantity", "tax_bps" } ] },   // the first 5 rows by sku
  "upcoming": { "version_id", "version_no", "effective_from", "item_count", "created_at" } }                              // a version loaded for a later day
```
`current` is the newest version whose day has come (India date) and is `null` until a first list is loaded; `upcoming` is `null` when nothing later is loaded. 401 without a token, 403 for a Viewer, 404 for another workspace. Money is integer paise.

## The quote store follows the items (998870)

- **One price, one place.** A product that stands for a catalogue item or a "What you sell" entry (sku `ITEM-...`, made when the item became quotable) always takes
  the item's own price, GST, "GST included" and minimum quantity. A file row for such a product is **not used**; the rest of the file is imported. The preview
  and the commit answer list these rows in `kept_from_items: [{name, sku, file_price_paise, kept_price_paise}]` (`kept_price_paise` is null when the item cannot be
  quoted now). The screen says: "These prices come from What you sell. Change them there." Rows of linked items that the file does not name stay in the new version.
- **`GET /price-lists/current`**: `current` is the version valid TODAY, read directly (the newest day on or before today, then the highest version number: the
  rule quotes use), so a shop with many price saves and later-dated lists always sees it. `upcoming` is the nearest later day's version with its highest version
  number, and `later` lists every later day loaded, earliest first, each with its highest version number. Each price save writes a copy of today's version
  (effective today) and of every later-dated version (keeping its date).
