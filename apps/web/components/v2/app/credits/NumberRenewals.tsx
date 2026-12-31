import type { PlannedNumber, RenewalResult, RenewNowResult } from "@/lib/phone-picker/renewal";

import { Card } from "../Card";
import { RenewalAct } from "../phone/RenewalAct";
import { RenewNowAct } from "../phone/RenewNowAct";
import { makeT, type Words } from "../words";

const DAY: Intl.DateTimeFormatOptions = { day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Kolkata" };
const day = (v: string | null | undefined, locale: string): string => (v ? new Date(`${v}T12:00:00+05:30`).toLocaleDateString(locale, DAY) : "");

/** What a number's renewal says in one line (the same words as its card on Phone numbers). */
export function renewalSaid(t: ReturnType<typeof makeT>, n: PlannedNumber, locale: string, releasePart = false): string {
  if (n.lifecycle === "released") return t("ren.released");
  if (n.lifecycle === "ending") return t("ren.ends", { date: day(n.endsOn, locale) });
  if (n.lifecycle === "held") return releasePart && n.releaseOn ? t("ren.held.until", { date: day(n.releaseOn, locale) }) : t("ren.held");
  // late (grace): the renewal day has gone by, so "Renews on <that day>" would read as a promise about the past
  if (n.state === "grace") return t("ren.grace", { rent: n.rentText });
  return t("ren.renews", { date: day(n.renewsOn, locale), rent: n.rentText });
}

const due = (n: PlannedNumber) => n.state === "due_soon" || n.state === "grace" || n.state === "held" || n.lifecycle === "held";

/**
 * "Your numbers" on Billing (31 Dec 2026; C1's docs/contracts/number-renewal.md; flag NUMBER_RENEW_NOW): each number with its renewal day and price in one line, and the real buttons: "Renew now" (when it is due soon, in grace or held) and "Stop renewing" (with the
 * explaining step) or "Keep this number" (when it is ending). The Owner acts, the API asks for the second factor and takes the month from the credits. Renewal stays automatic; nothing here changes that.
 */
export function NumberRenewals({ words, locale, numbers, renew, renewNow, releasePart = false }: { words: Words; locale: string; /** C1's release part works (NUMBER_RELEASE_PART) */ releasePart?: boolean; numbers: readonly PlannedNumber[]; renew: ((id: string, on: boolean) => Promise<RenewalResult>) | null; renewNow: ((id: string) => Promise<RenewNowResult>) | null }) {
  const t = makeT(words);
  const shown = numbers.filter((n) => n.lifecycle !== "released");
  if (shown.length === 0) return null;
  return (
    <Card aria-labelledby="cr-numbers" headingId="cr-numbers" title={t("ren.billing.title")} data-part="number-renewals">
      <ul className="m-0 flex list-none flex-col gap-4 p-0">
        {shown.map((n) => (
          <li key={n.id} data-number-renewal={n.id} className="flex flex-col gap-1">
            <p className="m-0 text-[17px] font-semibold tabular-nums text-ink">{n.display}</p>
            <p data-part="renewal-line" className="m-0 text-[15px] text-muted">{renewalSaid(t, n, locale, releasePart)}</p>
            {n.paidUntil && n.lifecycle !== "ending" ? <p data-part="paid-until" className="m-0 text-sm text-muted">{t("ren.paidUntil", { date: day(n.paidUntil, locale) })}</p> : null}
            {renewNow && due(n) ? <RenewNowAct words={words} id={n.id} renew={renewNow} price={n.rentText} locale={locale} stopped={n.renewal === "off"} /> : null}
            {renew && n.lifecycle === "ending" ? <RenewalAct words={words} id={n.id} ending until="" renew={renew} /> : null}
            {renew && n.lifecycle === "active" && n.renewal === "on" ? <RenewalAct words={words} id={n.id} ending={false} until={day(n.paidUntil ?? n.renewsOn, locale)} renew={renew} releases={releasePart} /> : null}
          </li>
        ))}
      </ul>
    </Card>
  );
}
