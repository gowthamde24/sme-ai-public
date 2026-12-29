# Terms, refund page and Privacy notice, version 2026-12-30 (prepared 29 Dec 2026)

**What changes**
* **Terms** (`apps/web/lib/legal/terms-text*.ts` sections 1, 2 and 4, `legal.sum.terms.3`) and **refund page** (`pub.refund.used`): approved by the owner on 29 Dec 2026 (English wording; Telugu, Hindi and Kannada approved unread). What is taken from credits is named exactly (calls, the number, extra lines, automatic replies after the free ones); WhatsApp's own fees are paid by the business directly to Meta; what happens without credits (incoming calls stop being answered after a short time); customers' photos are not in the data download.
* **Privacy notice** (`privacy-text*.ts`, row "Messages and chats" and one line in section 5): photos customers send on WhatsApp are saved for 90 days. The row's English was approved by the owner on 29 Dec 2026; the line in section 5 AWAITS THE OWNER.
* te/hi/kn are drafts, not read by a native speaker.
* **Website prices**: `SITE_REPLY_PRICE=1` (the reply price beside the extra line's price). The app's own notices follow the API's switch, which stays off.

**Changes together (one number for Terms and Privacy)**
| where | setting | old | new |
|---|---|---|---|
| web and website image | `LEGAL_VERSION`, `LEGAL_UPDATED` (built in) | 2026-12-29 | 2026-12-30 |
| API | `PRIVACY_VERSION`, `TERMS_VERSION` | 2026-12-29 | 2026-12-30 |
| API image | `subprocessors.json` `version`, `updated_on` | 2026-12-29 | 2026-12-30 |
| web `sme-web` | `SITE_REPLY_PRICE` | unset | 1 |
| website `sme-site` (its settings are in no file: set by hand) | `SITE_REPLY_PRICE` | unset | 1 |
| database, sign-up settings | terms and privacy version | 2026-12-29 | 2026-12-30 |
| worker | nothing | | |

`POLICY_ENFORCE` stays off. The acceptable-use version stays 2026-12-14, the data-deletion page 2026-12-22. The legal commits bring no migration; a release that also contains the customers' photos applies 20261231998890 (and every earlier one that is missing) BEFORE the API and the worker.

**Order**
1. The website and the app web from one commit, both with `SITE_REPLY_PRICE=1` (the web's settings check needs `ALLOW_FLAG_CHANGE=SITE_REPLY_PRICE`).
2. The API must already be built and waiting without traffic. Then, within one minute, move its traffic together with: the database's two sign-up settings and the API from the SAME commit. Its settings check needs `ALLOW_FLAG_CHANGE=PRIVACY_VERSION,TERMS_VERSION`.
3. Purge the page cache in front of the website once the API is at 100 %; read `/terms`, `/privacy`, `/refunds`, `/pricing` and `GET /v1/privacy/subprocessors`.
4. Only then `CUSTOMER_PHOTOS` (branch planner/customer-photos), and later the charging: `app.operator_set_reply_price(true)`.

**Way back:** the previous web, website and API revisions together, and the database's two settings back to 2026-12-29. If the charging is already on, switch it off first. Acceptances already recorded stay as evidence.

**Effect on existing acceptances:** a person who accepted 2026-12-29 counts as "not yet accepted"; nobody is stopped unless `POLICY_ENFORCE` is on.
