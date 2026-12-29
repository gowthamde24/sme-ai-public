# The photos customers send on WhatsApp

Owner, 29 Dec 2026: "cant we see the photos of customers chat, if they send?" Switch: `CUSTOMER_PHOTOS` (API and worker, the same value), **off** by default. Migration `20261231998890`.

## What a member sees
`GET /conversations/{lead_id}` (Owner, Admin, Sales): an incoming item that was a photo has, while the switch is on,
```json
"customer_photo": { "state": "stored", "thumb_url": "https://…", "url": "https://…", "width": 1280, "height": 960 }
```
| `state` | what it means | what the screen shows |
|---|---|---|
| `stored` | the picture is here; `thumb_url` (320 px) and `url` (1280 px) are signed with the caller's own token and work for 10 minutes | the picture, small; a tap shows it large |
| `waiting` | it was sent less than 5 minutes ago and is being fetched | "Photo received. It will show here in a moment." |
| `gone` | it is not here: Meta no longer had it, it was no photo, it takes longer than 5 minutes, or "Is this a customer?" is still open | the line of before ("Photo received. …") |
| `expired` | it was here and its 90 days are over | "This photo is no longer here. …" |

The four links and sizes are `null` unless `stored`. Without the switch, or when the photos cannot be read, `customer_photo` is absent and the chat is as before. The caption stays the item's `text` (`[image]` without one).
`GET /conversations/{lead_id}/media` stays "Photos you sent": a customer's photo is not in it.

## How it gets there
1. The webhook stores the message as before and then notes Meta's id of the picture (`wa_customer_photo`). It fetches nothing; when the note fails the message is still there and the chat keeps its line.
2. The worker (every minute, at most 10 photos or 15 seconds a pass; a business that got three in the last minute waits while another one has a photo waiting) asks Meta for the picture's address with the shop's own token, reads it from `lookaside.fbsbx.com` only (https, no redirect, 5 MB, 10 seconds), decides by the bytes that it is a JPEG, PNG or still WebP, and makes two new JPEGs from the pixels: no place, camera, time or other hidden detail survives. Refused: a side over 4096 px, a PNG or WebP over 6 megapixels, a JPEG that is not RGB or grey, a JPEG with more than 40 scans. The picture is decoded in a process of its own without any of our settings, ended by the kernel after 5 seconds of work or at 400 MB (`app/catalogue/photo_child.py`; the memory limit exists on Linux only), or by us after 8 seconds.
3. Six attempts (at once, then after 2 minutes, 10 minutes, 1, 6 and 12 hours), none after 6 days: Meta keeps a received picture for 7. A file that is no photo is not tried again.
4. On a number that is also used for private chats nothing is fetched while "Is this a customer?" is open. After "Yes, a customer" it is; "Not a customer" deletes the note.

Only photos. A voice note, a file, a video, a sticker and a photo sent from the shop's own phone keep their line. Instagram photos too.

## The assistant does not look at it
Nothing about the picture reaches the assistant. A photo without words is answered by nobody automatically and waits for a person; a photo with words is answered from the words only; a price question near a photo waits for a person (migration `20261231998871`). As before.

## Where it is and how it goes away
Private bucket `customer-photos`, `<workspace>/<file id>.jpg` and `<file id>_t.jpg`. A member reads a file only while its row says `stored`; only the worker writes and deletes. Kept **90 days** (`app.customer_photo_days`).
* An erased person, "Not a customer", an erased workspace: the rows are deleted in the same transaction, so no new link can be made from that moment (one made before works up to 10 minutes, unless the file is removed first); the worker removes the files with its next pass and only then forgets them. A file storage refuses to delete is tried again every 15 minutes, and the pass ends at the first such failure (or after 10 seconds). Files of an upload that failed are looked for an hour after the attempt, because storage may still have finished it; nobody can read them.
* A browser may keep a picture for the 10 minutes its link works.
* The worker removes files **with the switch off too**.
* **Later:** not part of "Download my data" yet. The export is one file made of the database's answers in one request; pictures need a way to read files from storage, a limit on their size (90 days of photos can be hundreds of MB) and probably the worker.

## Releasing
Migration, then the API and the worker (switch off), then the web app, then `CUSTOMER_PHOTOS=true` on the worker and the API. Back: the switch off (the line returns, files leave after their 90 days); to remove everything at once `delete from workspace.customer_photos;` and the worker empties the bucket.
