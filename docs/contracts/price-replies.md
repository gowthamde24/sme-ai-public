# Prices in automatic WhatsApp replies (28 Dec 2026)

When a customer **asks** what something costs, the automatic reply may tell the shop's own saved price or price range. Code: `services/ai-api/app/autoreply/prices.py`, used by `runner.py`. Database: migration `20261231998864`.

* **Source.** Only `public.scheduler_price_reply_facts`: `items` and `ranges` (price list, items, what we sell). Rows with `answerable: false` (tax on top, or two amounts for the same thing) are not told. The owner's notes and approved facts are never a source of an amount: sentences with an amount or a number of three digits are taken out before the model sees them.
* **When.** A plain price question in English, Telugu, Hindi or Kannada, in their own or in English letters. With anything else about money in it (discount, total, a number of pieces, wholesale, GST, advance, delivery charge, a bid) the reply waits for a person, as before. A price nobody asked for is not even read.
* **What may be said.** Each amount behind the name it belongs to, in digits; the commas are set by code (Rs 1,25,000). A name with several prices only with the label ("Admission fee"). "Per month" or "per kg" always stands with the amount. A range only whole, and only where one is saved. Never how many pieces there are.
* **Checks.** `Prices.check` first, then the database (`public.scheduler_price_reply_submit`). When code does not accept the reply, an ordinary reply without a price is written and held. When the database does not accept it, the reply goes through the ordinary submit and is held.
* **Off.** "Answer prices" switched off (Settings > Assistant, or for the AI employee that answers), nothing saved, the function missing, or a read that fails: as before. There is no switch of its own.
