# Contract: categories, the shop's own words for what it sells (C1 side -> C2), 28 Dec 2026
Status: built on `planner/categories`, migration 20261231998866. The shape below is what C2 can start from. No flag: the database goes first, then the API, then the web.

A category is ONE word or short name of the shop ("Kanchipuram pattu", "Dharmavaram pattu"; "Root canal"; "Class 10"). There is one set of them per business, for every business type; nothing is made for the business by itself.

## Products and lists: how they belong together
1. **Products** are the things with photos, a price and a stock (the catalogue). **Your lists** are the shop's own tables, with columns it chose. Both are read by the assistant.
2. There is **one set of category words**. A product (or a "what you sell" entry) points to one of them. A list keeps its words in its Category column as today; where that word is the same (small and capital letters and spaces do not matter) it IS the same category: it is counted, filtered and renamed with it.
3. So the owner sees one screen, **by category**: "Kanchipuram pattu" with its products, and under it the lines of the lists with that word. "Products 23" and "Sarees 19" are no longer two worlds.
4. **The same saree in both places:** proposal is *show together, then link, never move by itself*. `possible_same` names a list line with the same name as a product; the screen shows them as one, and asks "Is this the same?". What "yes" does (hide the list line from the assistant, the product stays) is the next step, not in this one: it needs the owner's word.
5. Until then nothing is moved, merged or deleted. For a new shop: things with photos go to Products, a plain table without photos stays a list.

## Rules
- Setting a category alone does not count as a change of the item (`updated_at` stays).
- Write calls ask for the second factor when the person turned it on, as the lists do.
- Name 1 to 60 characters, unique per business (letters' case and all spaces ignored), at most 60 categories. A phone number or an e-mail address in a name is refused.
- A product or an entry has at most one category, or none.
- Read: every member. Write: Owner and Admin, as for editing items. Never a price: no route here reads or changes one.
- The number of items is for the business only. The assistant never says it to a customer.

## Routes (prefix `/v1/tenants/{t}/categories`)
* `GET ""` -> `{"items": [{"id", "name", "order", "products", "entries", "list_items"}], "without_category": {"products", "entries"}, "limit": 60}`. In the shop's order. `list_items` = active lines of the shop's lists (never a list of people) whose Category word is this one.
* `POST ""` `{"id", "name"}` (the web makes the id once; the same id again is a retry) -> 201 the category (200 for the retry). It is put last.
* `PUT /{id}` `{"name"}` -> the category. The word changes with it in the lists' Category columns: in the choices and in every line that holds it (also a line whose word is no longer a choice). A list of people (customers, staff) is left alone. 409 `name_taken` also when such a list already has the new word as another word (two words are never made one). A list's word holds 40 characters: 422 `name_too_long` when the new name is longer and a list uses it.
* `PUT /order` `{"ids": [every category once]}` -> what `GET ""` answers. 409 `order_changed` when the set is not the present one: read again.
* `POST /{id}/remove` `{}` -> `{"removed": true, "products": n, "entries": n}`: how many are now without a category. No item is deleted; the lists keep their word.
* `POST /assign` -> `{"category": {"id", "name"} | null, "changed": n, "unchanged": n, "created": false}`, body
  `{"to": {"id": "<uuid>"} | {"name": "Kanchipuram pattu"} | null, "items": [{"kind": "product" | "entry", "id": "<uuid>"}]}` (1 to 200 items). `{"name"}` uses the category with that name or makes it (`created: true`); `null` = without a category. **All or nothing:** one wrong item refuses all with 422 `items_not_set` and `rows: [{"kind", "id", "reason": "not_found"}]`; nothing is changed.
* `GET /proposals` (Owner, Admin) -> `{"words": [{"name", "category_id" | null, "from": "yours" | "lists" | "fabric" | "starter", "products": [{"kind", "id", "name"}]}], "possible_same": [{"product": {"id", "name"}, "list": {"id", "name"}, "row": {"id", "name"}}]}`. **Nothing is saved.** `products` = products and entries without a category whose own name has that word in it (for `fabric`: whose fabric it is). A product is proposed for one word only (the longest its name holds). `starter` = the words the business type's lists start with. The person ticks, then the web calls `/assign` with `{"name"}`. At most 60 words, 100 items a word, 50 same names.

## On the items
* `GET /materials/items` (building materials; `kind` is `product` too), `GET /catalogue/items` and `/catalogue/items/{id}` (also `/products/{id}`), `GET /what-you-sell`: every item has `"category": {"id", "name"} | null`. All of these lists take `?category=<uuid>` or `?category=none`.
* Saving an item (`PUT`) does not touch its category: call `/assign` after it. An older web that does not know the field changes nothing.
* The lists' rows are as before (`cells[<category column>]` is the word). A list's Category column may be offered the shop's words as its choices.

## From a sheet
* Import into a list is as it was: a word the Category column does not have is left empty with the note `cell_unreadable` in the preview, and a commit with such a word is refused (422 `value_not_allowed`). Taking new words from a sheet is not built: it waits for the owner's word.
* `POST /what-you-sell/{style}/read` of a sheet with a heading "Category" (also Type, Kind, Group, Section): each draft carries `"category": "<the sheet's word>"`. After saving, the web calls `/assign` with `{"name"}`: matched, or made.

## The assistant
The facts of a call and the WhatsApp answer (same source) name the shop's categories in one line ("Kinds of things the business has: Kanchipuram pattu; Uppada."), each product's category ("Bridal red (Kanchipuram pattu): ..."), and a few names of a category that no other line says. So "do you have Kanchipuram?" is answered. Never a number of items. A category that holds nothing to tell (no product the assistant may tell and has, no entry, no active list line) is not told.

## Refusals (`error.code`)
409 `name_taken`, `category_limit`, `order_changed`; 422 `items_not_set`, `name_too_long`, `validation_error`; 403 `forbidden` (Sales, Viewer); 404 for a category that is not this business's.
