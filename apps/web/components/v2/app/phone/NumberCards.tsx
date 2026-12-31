import { Check } from "lucide-react";
import Link from "next/link";
import type * as React from "react";

import { quietButton } from "@/components/v2/quiet-button";
import type { RentDue } from "@/lib/billing/rent-due";
import type { PausedBy, Teammate } from "@/lib/employees/copy";
import type { NumberHistory } from "@/lib/phone-picker/history";
import type { RenewalResult, RenewNowResult } from "@/lib/phone-picker/renewal";
import type { ReleaseResult } from "@/lib/phone-picker/source";
import { setupDone, type OwnNumber } from "@/lib/phone-picker/types";

import { cardBox, SectionHeading } from "../Card";
import { WhoLine } from "../employees/copy/LazyCopy";
import type { LineActions } from "../employees/copy/NumbersList";
import { makeT, type Words } from "../words";
import { Badge } from "./Badge";
import { CardFoot } from "./CardFoot";
import { paymentNeeded, standOf, type CardNumber } from "./card-model";
import { ReleaseNumber } from "./ReleaseNumber";
import { RenewalAct } from "./RenewalAct";
import { RenewNowAct } from "./RenewNowAct";
import { SetupWatch } from "./SetupWatch";

/** A rent in paise as "₹499" (before GST, as the API sends it). */
const rupees = (paise: number): string => `₹${Math.round(paise / 100).toLocaleString("en-IN")}`;
const DAY: Intl.DateTimeFormatOptions = { day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Kolkata" };
/** A moment as an Indian calendar day; a day the API sent as a day (YYYY-MM-DD) stays that day. */
const day = (v: string | null, locale: string): string => (v ? new Date(v.length === 10 ? `${v}T12:00:00+05:30` : v).toLocaleDateString(locale, DAY) : "");

export type CardsProps = {
  words: Words;
  cards: readonly CardNumber[];
  locale: string;
  /** the price we show when an older API sends none; null = no price line (a number whose business is still being verified) */
  fallbackPrice: string | null;
  /** C1's phone_number_state is "ready" (a working call proved the number); undefined = an older API */
  proven?: boolean;
  kyc?: "needed" | "checking" | null;
  /** where a number that waits for the verification sends the owner */
  verifyHref?: string;
  addHref?: string | null;
  who?: { team: readonly Teammate[]; mainName: string; actions: LineActions } | null;
  paused?: PausedBy;
  rent?: RentDue | null;
  history?: Readonly<Record<string, NumberHistory>>;
  renew?: ((id: string, on: boolean) => Promise<RenewalResult>) | null;
  /** "Renew now" (NUMBER_RENEW_NOW; the Owner): for a number that is due soon, in grace or held. */
  renewNow?: ((id: string) => Promise<RenewNowResult>) | null;
  /** C1's release part works (NUMBER_RELEASE_PART): the sentences about release and "answers calls until" are said only then */
  releasePart?: boolean;
  /** "Release this number": the number it is for, and the move (Owner only) */
  release?: { number: string; act: (typed: string) => Promise<ReleaseResult> } | null;
  poll?: (number?: string) => Promise<OwnNumber | null>;
};

/**
 * "Your numbers" (owner, 27 Dec 2026: "make it look better, and simpler"): ONE card per phone number with everything about it: the number and its type, one badge for where it stands, who answers it (changed right there), its rent
 * and when it renews in one line, "Copy number", and "More" for what is rarely used (history, stop renewing, release). "Add another number" stands at the top right.
 */
export function NumberCards(p: CardsProps) {
  const t = makeT(p.words);
  return (
    <section data-part="number-cards" aria-labelledby="nrow-title">
      <SectionHeading
        id="nrow-title"
        action={
          p.addHref ? (
            <Link href={p.addHref} prefetch={false} data-part="add-number" className={quietButton}>
              {t("nrow.add")}
            </Link>
          ) : null
        }
      >
        {t("nrow.title")}
      </SectionHeading>
      <ul className="m-0 flex list-none flex-col gap-4 p-0">
        {p.cards.map((c) => (
          <NumberCard key={c.number} c={c} {...p} />
        ))}
      </ul>
    </section>
  );
}

function NumberCard({ c, words, cards, locale, fallbackPrice, proven, kyc = null, verifyHref, who = null, paused = null, rent = null, history = {}, renew = null, renewNow = null, release = null, poll, releasePart = false }: CardsProps & { c: CardNumber }) {
  const t = makeT(words);
  const { own, plan, line } = c;
  const h = plan ? history[plan.id] : undefined;
  const whoLine = who && line ? { ...who, line } : null;
  const stand = standOf(c, { proven, paused: paused !== null, pay: paymentNeeded(c, cards.length, rent, h), kyc, whoShown: whoLine !== null });
  const waits = own?.state === "getting_ready" || own?.state === "kyc_pending";
  const canStop = renew !== null && plan?.lifecycle === "active" && plan.renewal === "on";
  const canRelease = release !== null && release.number === c.number;
  const more =
    h || canStop || canRelease ? (
      <>
        {setupDone(own) ? (
          <p data-part="setup-finished" className="m-0 mt-4 flex items-center gap-2 text-[15px] text-muted">
            <Check aria-hidden="true" className="size-4 shrink-0" strokeWidth={2.4} />
            {t("pick.s2.finished")}
          </p>
        ) : null}
        {h ? <History t={t} h={h} locale={locale} /> : null}
        {canStop && plan ? <RenewalAct words={words} id={plan.id} ending={false} until={day(plan.paidUntil ?? plan.renewsOn, locale)} renew={renew} releases={releasePart} /> : null}
        {canRelease ? <ReleaseNumber words={words} display={c.display} release={release.act} /> : null}
      </>
    ) : null;
  return (
    <li data-part="number-card" data-number={c.number} data-state={own?.state} data-badge={stand.badge} className={cardBox}>
      {waits && own && poll ? <SetupWatch own={own} poll={poll} /> : null}
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          {/* the size is on the text, not on the heading: the app gives every h3 the size of a card's title */}
          <h3 data-part="my-number" className="m-0 text-ink">
            <span className="block text-[23px] font-semibold leading-tight tabular-nums">{c.display}</span>
          </h3>
          {c.type ? <p className="m-0 mt-1 text-sm text-muted">{t(`pick.type.short.${c.type}`)}</p> : null}
        </div>
        <Badge tone={stand.tone}>{t(`nrow.badge.${stand.badge}`)}</Badge>
      </div>
      {stand.line ? (
        <p data-part="row-state" className="m-0 mt-3 text-[15px] text-ink">
          {t(stand.line)}
          {own?.state === "getting_ready" && own.readyHint === "activation_pending" ? ` ${t("nrow.tip")}` : ""}
        </p>
      ) : null}
      {own?.state === "kyc_pending" && verifyHref ? (
        <p className="m-0 mt-3">
          <Link href={verifyHref} data-part="verify-now" className={quietButton}>
            {t("phn.kyc.go")}
          </Link>
        </p>
      ) : null}
      {whoLine ? (
        <div className="mt-3">
          <WhoLine first={{ lines: [whoLine.line], callsAtOnce: 1 }} single={whoLine.line.id} team={whoLine.team} mainName={whoLine.mainName} words={words} canEdit actions={whoLine.actions} paused={paused !== null} />
        </div>
      ) : null}
      <RentLine t={t} c={c} locale={locale} fallbackPrice={fallbackPrice} releasePart={releasePart} />
      {renewNow && plan && (plan.state === "due_soon" || plan.state === "grace" || plan.state === "held" || plan.lifecycle === "held") ? <RenewNowAct words={words} id={plan.id} renew={renewNow} price={plan.rentText} locale={locale} stopped={plan.renewal === "off"} /> : null}
      {renew && plan?.lifecycle === "ending" ? <RenewalAct words={words} id={plan.id} ending until="" renew={renew} /> : null}
      <CardFoot number={c.number} words={{ copy: t("nrow.copy"), copied: t("lsrc.copied"), failed: t("lsrc.copy.fail"), more: t("frame.more") }}>
        {more}
      </CardFoot>
    </li>
  );
}

/** What it costs and until when, in one small line. With the renewal part of the API (`plan`) its own words; a number our support stopped renewing (C1's PR-3) is not charged again, so it says no price and no "Renews on". */
function RentLine({ t, c: { own, plan }, locale, fallbackPrice, releasePart = false }: { t: ReturnType<typeof makeT>; c: CardNumber; locale: string; fallbackPrice: string | null; releasePart?: boolean }): React.ReactNode {
  const line = (part: string, text: string) => (
    <p data-part={part} className="m-0 mt-3 text-[15px] text-muted">
      {text}
    </p>
  );
  if (plan) {
    const said = plan.lifecycle === "released" ? t("ren.released") : plan.lifecycle === "ending" ? t("ren.ends", { date: day(plan.endsOn, locale) }) : plan.lifecycle === "held" ? (releasePart && plan.releaseOn ? t("ren.held.until", { date: day(plan.releaseOn, locale) }) : t("ren.held")) : plan.state === "grace" ? t("ren.grace", { rent: plan.rentText }) : t("ren.renews", { date: day(plan.renewsOn, locale), rent: plan.rentText });
    return line("renewal-line", said);
  }
  if (!own) return null;
  if (own.renews === false) return line("row-renew-stopped", own.paidUntil ? t("nrow.renew_stopped", { date: day(own.paidUntil, locale) }) : t("nrow.renew_stopped.short"));
  if (fallbackPrice === null) return null;
  const price = typeof own.monthlyPricePaise === "number" ? rupees(own.monthlyPricePaise) : fallbackPrice;
  return line("row-rent", `${t("nrow.price", { price })}${own.paidUntil ? ` · ${t("nrow.renews", { date: day(own.paidUntil, locale) })}` : ""}`);
}

/** One number's history: bought on, its rent and until when it is paid, and its calls (counts only; C1's #1499). */
function History({ t, h, locale }: { t: ReturnType<typeof makeT>; h: NumberHistory; locale: string }) {
  const c = h.calls;
  return (
    <div data-part="number-history" className="mt-4">
      <h4 className="m-0 text-[15px] font-semibold text-ink">{t("hist.title")}</h4>
      <ul className="m-0 mt-1 flex list-none flex-col gap-1 p-0 text-[15px] text-muted">
        <li data-part="bought">{t("hist.bought", { date: day(h.boughtOn, locale) })}</li>
        {h.rent ? (
          <li data-part="rent" data-status={h.rent.status}>
            {h.rent.status === "held"
              ? t("hist.rent.held")
              : h.rent.status === "grace"
                ? t("hist.rent.grace", { date: day(h.rent.paidUntil, locale), grace: day(h.rent.graceUntil ?? h.rent.paidUntil, locale) })
                : t("hist.rent.active", { rent: rupees(h.rent.pricePaise), date: day(h.rent.paidUntil, locale) })}
          </li>
        ) : null}
        {c.total === 0 ? (
          <li data-part="calls">{t("hist.none")}</li>
        ) : (
          <>
            <li data-part="calls" className="tabular-nums">{t("hist.calls", { total: c.total, answered: c.answered, last30: c.last30 })}</li>
            <li data-part="calls-dir" className="tabular-nums">{t("hist.calls.dir", { inbound: c.inbound, outbound: c.outbound })}</li>
            {c.lastAt ? <li data-part="last-call">{t("hist.last", { date: day(c.lastAt, locale) })}</li> : null}
          </>
        )}
      </ul>
    </div>
  );
}
