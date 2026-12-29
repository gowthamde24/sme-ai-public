# What an automatic WhatsApp reply costs (29 Dec 2026, migration 20261231998875)

The owner's price: **300 automatic replies a month are free for each paid phone number; after that 15 credits per 100** (0.15 credit = 15 paise a reply). Without a paid number the first reply costs already. What a person types or approves is always free.

**Off by default. Release order:** 1. the migration, 2. the API, 3. **the web, live** (it must know every kind below and show the count), 4. only then the switch. On: `select app.operator_set_reply_price(true);` (sets `pricing.settings.reply_price_since` to now; only replies written from then on count). Off: `(false)`. Free amount and price: `pricing.settings.reply_free_per_number`, `reply_price_per_100_paise` (a multiple of 100).

## What counts
A reply the assistant wrote and sent by itself, once WhatsApp has accepted it (outbox `sent`): also the reply with a saved price, the address, the photos asked for in the chat, the free visit times. One per customer message.
Not: a failed send, one WhatsApp later reports as not delivered (it is taken out again and paid back), held and approved drafts, typed messages, templates, campaigns, the away message, a visit's booking / move / cancel / confirmation / reminder, photos after a call.

## The month
It ends when the paid month of the oldest paid number ends; without a number, on the 1st in India. Free = 300 x the most paid numbers in that month. The first number bought opens a new month at once. One that ends or is deleted keeps its 300 until the month is over, also when no reply was sent yet. Switched on in the middle: the full free amount for the rest.

**One number more = 300 more free replies from that moment**, however many were already paid: only replies that took a free place are held against the free amount. What was charged stays charged (900 replies with one number = 600 paid; the second number then gives 300 more free ones).

**Renewed late.** Days of grace count as paid: the first reply in them opens the number's next month with its 300. That month stays until its end, whether the rent is paid during the grace, later, or never; paid later within it, there is no new month and no second 300. If the shop is without a paid number when it renews (that month is over, or no reply came in the grace), a new month with its 300 begins at once.

## `GET /v1/tenants/{t}/billing/auto-replies` (any member; 404 while `PRICING_V2` is off)
`{enabled: boolean, used: number, free_limit: number, has_paid_number: boolean, resets_on: "YYYY-MM-DD", price_credits_per_100: number, charged_credits: number, wallet_credits: number, low_credits: boolean}`

`enabled: false` = replies cost nothing. `used` = the free places used this month, never above `free_limit` (0 without a paid number); charged replies are not in it, they are in `charged_credits`. `charged_credits` is this month's, two decimals (0.15). `low_credits` is the low-balance notice's threshold (4 minutes of calls = 20 credits), never true for a billing-exempt workspace.

## Notices (Today, Needs you; one at a time)
`ref` = `used|free_limit|price_credits_per_100|wallet_credits|resets_on`.

| kind | when | how long |
|---|---|---|
| `reply_free_80` | 80 % of the free replies used | up to 7 days, until 100 % |
| `reply_free_used` | all used, enough credits: told before the first charge | 7 days |
| `reply_free_used_add_credits` | all used, credits under the threshold, nothing charged yet | until credits are added |
| `reply_credits_low` | replies were charged since the free ones ran out, or there is no paid number; credits under the threshold | until credits are added |
| `reply_credits_empty` | not enough for one more reply | until credits are added |
| `reply_paid_from_first` | no paid number, credits above the threshold: every reply costs, from the first one (`used` and `free_limit` are 0) | 7 days |

`reply_paid_from_first` begins with the latest of: the price switched on; the shop's automatic replies or automatic sending switched on; its last number's month over; credits added. Once a reply was charged since the shop last had a number, only a new price switch or a new number's end can begin it again; saving quiet hours or a daily limit does not.

After a second number the notices begin again: 80 % and 100 % of the 600.

`reply_free_used_add_credits`, `reply_credits_low` and `reply_credits_empty` take the place of `credits_low` (same threshold), so their words must also say that calls use the credits. The low-balance message to the shop's own channels is unchanged and goes once until credits are added.

## No credits
The free replies still work with an empty wallet. After them the assistant does not answer by itself: no model is asked, the message stays in the chat for a person, and is not answered late when credits come. A reply already on its way goes out and is not charged; there is never a debt.

**Automatic sending off** (every draft waits for approval): nothing can be charged, so the assistant goes on drafting with an empty wallet, no message is closed as "credits used up", and none of these cards shows.

## Warning: two old switches must stay off
`billing_enforced` and `lapse_erasure`. They follow the old plans: `app.billing_access_until` and the old minute meter do not know credits or paid numbers. Switched on, they would stop shops that have paid, and could start erasing them. Teach both about credits and numbers first.

## The credit history
`items[]` of the statement: one line a day, `kind: "usage"`, `label: "Automatic WhatsApp replies"`, `ref: "auto_replies:<day>:<how many>"`; and `kind: "credit"`, `label: "Reply not delivered, credits back"`, `ref: "reply:<id>"`. The labels are English; drafts for the web:

| key | en | te | hi | kn |
|---|---|---|---|---|
| `credits.history.autoReplies` | Automatic WhatsApp replies: {n} | ఆటోమేటిక్ వాట్సాప్ రిప్లైలు: {n} | ऑटोमैटिक व्हाट्सएप रिप्लाई: {n} | ಆಟೋಮ್ಯಾಟಿಕ್ ವಾಟ್ಸಾಪ್ ರಿಪ್ಲೈಸ್: {n} |
| `credits.history.replyBack` | Reply not delivered, credits back | రిప్లై చేరలేదు, క్రెడిట్స్ తిరిగి వచ్చాయి | रिप्लाई नहीं पहुँचा, क्रेडिट वापस | ರಿಪ್ಲೈ ತಲುಪಲಿಲ್ಲ, ಕ್ರೆಡಿಟ್ಸ್ ವಾಪಸ್ ಬಂದಿದೆ |
