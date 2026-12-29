"use client";

import { cardBox } from "../Card";
import { telHref as telOf } from "@/components/v2/app/prospects/ProspectContact";
import { telHref } from "@/lib/calls/call-back";
import { queueSafe } from "../robust/offline-queue";
import { ArrowRight, CalendarDays, Check, FileText, MessageCircle, Phone } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import { formatRupeesShort } from "@/lib/money";
import { BRAND_NAME } from "@/design/brand";

import { dayMonth, dayShort, todayInIndia } from "../visits/dates";
import { SlotPicker } from "../visits/LazySlotPicker";
import { RefusalButtons } from "./LazyRefusalButtons";
import type { SlotChoice } from "../visits/SlotPicker";
import { CallBackBox } from "../calls/LazyCallBackBox";
import { PersonBook } from "./LazyPersonBook";
import { CardSentence } from "./LazyCardSentence";
import type { DecisionResult, TodayActions } from "./actions-types";
import { FreshPhotos } from "../catalogue/FreshPhotos";
import { AskFirstActions, DictTextarea, MessagePhotos } from "./lazy-bits";
import { useNeeds } from "./needs-store";
import { whenLabel, ago, indiaClock, indiaDay as indiaDayOf } from "./time";
import { NO_FRAME_DATA } from "../contract";
import { useFrameData } from "../frame-store";
import { say, type TodayWords } from "./today-words";
import type { CallCardRequest, NeedsCard, NeedsYouItem, OutboxCardMessage, Role } from "./types";
import { customerName } from "./customer-name";
import { isVisitCard, VISITS_HASH } from "./visit-cards";
import { visitRequestKey, visitRequestWhen } from "./visit-request";
import { quietButton } from "@/components/v2/quiet-button";

const card = "flex flex-col gap-3 rounded-xl border border-line bg-surface p-4 md:p-5";
const badge = "rounded-md px-2.5 py-1 text-sm font-semibold";
const primary = "inline-flex min-h-11 items-center justify-center gap-2 rounded-md border border-brand-edge bg-brand px-5 text-[15px] font-bold whitespace-nowrap text-on-brand hover:brightness-95 disabled:opacity-60";
const secondary = "inline-flex min-h-11 items-center justify-center gap-2 rounded-md border border-edge bg-transparent px-[18px] text-[15px] font-semibold whitespace-nowrap text-ink hover:bg-surface-2 disabled:opacity-60";
const quiet = "inline-flex min-h-11 items-center justify-center rounded-md px-[18px] text-[15px] font-semibold whitespace-nowrap text-muted hover:bg-surface-2 disabled:opacity-60";
const MAX_WORDS = 3000;

/** `who` is what the first fact is called: a customer, or (Lead Desk's plans, callbacks and limits) the plan the card is about. */
const KIND: Record<NeedsYouItem["kind"], { kind: string; step: string; tone: string; who: string }> = {
  quote_approval: { kind: "today.kind.quote", step: "today.step.quote", tone: "bg-brand-bg text-brand-text", who: "today.fact.customer" },
  followup_due: { kind: "today.kind.followup", step: "today.step.followup", tone: "bg-brand-bg text-brand-text", who: "today.fact.customer" },
  order_money_held: { kind: "today.kind.order", step: "today.step.order", tone: "bg-amber-bg text-amber-text", who: "today.fact.customer" },
  hot_lead_waiting: { kind: "today.kind.hot", step: "today.step.hot", tone: "bg-red-bg text-red-text", who: "today.fact.customer" },
  plan_waiting: { kind: "today.kind.plan", step: "today.step.plan", tone: "bg-brand-bg text-brand-text", who: "today.fact.plan" },
  callback_due: { kind: "today.kind.callback", step: "today.step.callback", tone: "bg-amber-bg text-amber-text", who: "today.fact.plan" },
  outreach_paused: { kind: "today.kind.cap", step: "today.step.cap", tone: "bg-amber-bg text-amber-text", who: "today.fact.plan" },
  prospect_waiting: { kind: "today.kind.prospect", step: "today.step.prospect", tone: "bg-amber-bg text-amber-text", who: "today.fact.customer" },
  material_quote_approval: { kind: "today.kind.quote", step: "today.step.quote", tone: "bg-brand-bg text-brand-text", who: "today.fact.customer" },
  campaign_approval: { kind: "today.kind.campaign", step: "today.step.campaign", tone: "bg-brand-bg text-brand-text", who: "today.fact.campaign" },
  fees_overdue: { kind: "today.kind.fees", step: "today.step.fees", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" },
  // Cartesia voice near or past its limit (C1, 6 Nov): the API's own sentence, and Plan & usage
  voice_credits: { kind: "today.kind.voice", step: "today.step.voice", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" },
  credits_low: { kind: "today.kind.voice", step: "today.step.voice", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" }, // C1's balance-low item (target {type: "billing"}): opens Credits and billing
  // what automatic WhatsApp replies cost (29 Dec 2026; target {type: "billing"}): title and sentence are worded on the server (lib/billing/reply-notice.ts)
  reply_paid_from_first: { kind: "today.kind.voice", step: "today.step.voice", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" },
  reply_free_80: { kind: "today.kind.voice", step: "today.step.voice", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" },
  reply_free_used: { kind: "today.kind.voice", step: "today.step.voice", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" },
  reply_free_used_add_credits: { kind: "today.kind.voice", step: "today.step.voice", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" },
  reply_credits_low: { kind: "today.kind.voice", step: "today.step.voice", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" },
  reply_credits_empty: { kind: "today.kind.voice", step: "today.step.voice", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" },
  // a connected CRM or sheet gave up on a result (migration 20261231992330, target {type: "connectors"}): opens Connectors
  crm_push_failing: { kind: "today.kind.crm", step: "today.step.crm", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" },
  // an extra line could not be renewed (26 Nov 2026, EXTRA_LINES): the API's own sentence, target {type: "billing"}: opens Credits and billing
  line_renewal: { kind: "today.kind.voice", step: "today.step.voice", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" },
  // the scheduled IndiaMART pull found the key refused (keys last 7 days; migration 20261231992420, target {type: "lead_sources"}): opens Lead sources
  indiamart_key_expired: { kind: "today.kind.key", step: "today.step.key", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" },
  // the owner has not turned on two-step sign-in (C1 #1357, target {type: "security"}): "Turn on" opens Settings > Security, "Not now" hides it for 30 days
  two_step_off: { kind: "today.kind.twostep", step: "today.step.twostep", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" },
  // C1's "your phone assistant has no prices to say" (migration 989000; target {type: "price_list"}): opens the price list
  phone_needs_prices: { kind: "today.kind.prices", step: "today.step.prices", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" },
  // support asks to look at the account (C1's support-visit-requests, target {type: "support_access"}): "Open" goes to Settings > Privacy > Support visits (Allow for 30 minutes, or Not now)
  // the shop's WhatsApp account at Meta has no payment method (C1 whatsapp_payment_needed, target {type: "whatsapp"}): the main button opens Meta's payment page in a new tab, the quiet one the chats
  whatsapp_payment_needed: { kind: "today.kind.payment", step: "today.step.payment", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" },
  // the automatic WhatsApp replies paused after very many messages in 24 hours (migration 998844, target {type: "whatsapp"}): the button opens the chats, where the owner answers themself
  auto_replies_paused: { kind: "today.kind.payment", step: "today.act.payment.chats", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" },
  // a caller asked on the phone to move or cancel a visit (C1, 27 Dec 2026): the ready sentence, one main button (Move / Cancel the visit) and a quieter "Leave it"
  visit_change_requested: { kind: "today.kind.visitchange", step: "today.step.visitchange", tone: "bg-amber-bg text-amber-text", who: "today.fact.customer" },
  // "Did they ask not to be called?" (C1 refusal_to_check, 27 Dec 2026; Owner and Admin): read that part of the call, then choose; there is no recording and no "Call" here
  refusal_to_check: { kind: "today.kind.refusal", step: "today.step.refusal.row", tone: "bg-amber-bg text-amber-text", who: "today.fact.customer" },
  support_asks: { kind: "today.kind.support", step: "today.step.support", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" },
  // a customer we already know enquired again (C1 #799): "Open chat", the hot-lead tone; the reason is OUR words in every language
  enquired_again: { kind: "today.kind.enquired", step: "today.step.enquired", tone: "bg-red-bg text-red-text", who: "today.fact.customer" },
  // a kind this screen does not know (a newer API): a plain "New item" row with the customer and Open, never a guess
  unknown_item: { kind: "today.kind.unknown", step: "today.step.unknown", tone: "bg-surface-2 text-ink", who: "today.fact.customer" },
  plan_upsell: { kind: "today.kind.upsell", step: "today.step.upsell", tone: "bg-surface-2 text-ink", who: "today.fact.what" },
};
/** Calls paused because 2+ people asked to stop (C1, 20 Nov: kind outreach_paused, target {type: "calls"}): not a limit, so not the limit's words; "See who" opens the Do-Not-Call list. */
const CALLS_PAUSED = { kind: "today.kind.callspaused", step: "today.step.callspaused", tone: "bg-amber-bg text-amber-text", who: "today.fact.what" };
/** The kinds whose one-line reason is made in the person's language by the server (the others' reasons are the API's English): their row shows it in every language. */
const OWN_WORDS: readonly NeedsYouItem["kind"][] = ["prospect_waiting", "plan_upsell"];

/** Which badge a message wears: what makes it wait for a person (money first, then a promise, then a complaint). */
function badgeOf(m: OutboxCardMessage | null): { key: string; tone: string } {
  if (m?.flags.includes("money")) return { key: "today.badge.price", tone: "bg-brand-bg text-brand-text" };
  if (m?.flags.includes("commitment")) return { key: "today.badge.promise", tone: "bg-amber-bg text-amber-text" };
  if (m?.flags.includes("complaint")) return { key: "today.badge.complaint", tone: "bg-red-bg text-red-text" };
  return { key: "today.badge.message", tone: "bg-surface-2 text-ink" };
}

export type Ctx = { words: TodayWords; now: number; role: Role; actions: TodayActions | null; lang: string; /** The design system v6 draws each row with an icon square, the title over its reason, and square buttons (the approved mock). */ design?: boolean; /** The design system v6: an outbox reply that carries a quote shows a link to that quote (its quote row is folded into it): the reply row's key to the quote's address. */ folds?: ReadonlyMap<string, string> | null; /** A desktop draws each thing as ONE row (badge, title, short reason, buttons); "Details" opens the whole card in its place. */ compact: boolean };

/** Meta's page for a WhatsApp business account's payment method: the same address for every shop (no id of a shop in it). */
export const META_PAYMENT_URL = "https://business.facebook.com/billing_hub/payment_settings/";

const rowPrimary = "relative inline-flex min-h-9 items-center justify-center rounded-md border border-brand-edge bg-brand px-4 text-sm font-bold whitespace-nowrap text-on-brand max-md:px-3 after:absolute after:inset-x-0 after:-inset-y-1 after:content-[''] hover:brightness-95 disabled:opacity-60";
/** the same as rowQuiet but ALSO on a phone (the design hides `row-quiet` there): for the buttons that must never be hidden, such as "Leave it" (declining is as normal as accepting) */
const rowQuietShown = "inline-flex min-h-9 items-center justify-center rounded-md border border-edge bg-transparent px-3.5 text-sm font-semibold whitespace-nowrap text-ink hover:bg-surface-2 disabled:opacity-60";
const rowQuiet = "row-quiet inline-flex min-h-9 items-center justify-center rounded-md border border-edge bg-transparent px-3.5 text-sm font-semibold whitespace-nowrap text-ink hover:bg-surface-2 disabled:opacity-60";

/** The icon square of a row in the design system v6: a rupee for a quote, a calendar for a visit, a phone for a call, a speech bubble for a message. */
function RowIcon({ cardKey }: { cardKey: string }) {
  const k = cardKey.toLowerCase();
  const cls = "size-[18px]";
  return (
    <span aria-hidden="true" data-needs-icon="" data-k={k.includes("quote") || k.includes("offer") ? "offer" : k.includes("visit") ? "visit" : k.includes("call") || k.includes("person") || k.includes("callback") ? "call" : "chat"} className="grid size-9 shrink-0 place-items-center rounded-xl bg-brand-bg text-base font-bold text-brand-text">
      {k.includes("quote") ? "₹" : k.includes("visit") ? <CalendarDays className={cls} /> : k.includes("call") || k.includes("person") || k.includes("callback") ? <Phone className={cls} /> : k.includes("outbox") || k.includes("message") ? <MessageCircle className={cls} /> : <FileText className={cls} />}
    </span>
  );
}

/**
 * "Every number once" (the design system v6): the outbox reply that carries a quote's amount for the same customer IS that quote's reply, so the quote's own row is folded into it (one row, one Approve) and the reply row gets a link to the quote. It is told by the customer's name and the amount
 * (the reply holds no quote id): the same name and the same amount, nothing else. Returns the quote rows to hide and, for each reply row, where its quote opens.
 */
export function foldQuotes(cards: readonly NeedsCard[]): { hide: ReadonlySet<string>; href: ReadonlyMap<string, string> } {
  const norm = (x: string | null | undefined): string => (x ?? "").trim().toLowerCase().replace(/\s+/g, " ");
  const hide = new Set<string>();
  const href = new Map<string, string>();
  for (const c of cards) {
    if (c.type !== "outbox" || !c.message || !c.customer) continue;
    const amount = amountIn(c.message.text);
    if (!amount) continue;
    const quote = cards.find((q) => q.type === "item" && !hide.has(q.key) && (q.item.kind === "quote_approval" || q.item.kind === "material_quote_approval") && typeof q.item.amount_paise === "number" && q.item.amount_paise > 0 && formatRupeesShort(q.item.amount_paise) === amount && norm(q.item.customer) === norm(c.customer));
    if (quote && quote.type === "item") {
      hide.add(quote.key);
      href.set(c.key, quote.item.href);
    }
  }
  return { hide, href };
}

/** One thing that waits, as one line on a desktop (the owner's target, 31 Oct): its badge, "title · reason" as one line, the quick buttons on the right. The words open the whole card (with every button it has); "Details" stays for the keyboard and screen readers. The rows share ONE card (see `NeedsYou`). */
function CompactRow({ cardKey, tone, label, title, reason, tag = null, late = null, amount = null, quote = null, whole = false, at, ctx, children, onOpen }: { cardKey: string; /** a visit's row: its title ends with the day and the time, so it is never cut; the buttons go under it where there is no room beside it */ whole?: boolean; /** The design system v6: where the quote this reply carries opens (its own row is folded into this one); null = none. */ quote?: string | null; /** The big figure of the row in the design system v6: the amount, or the time ("₹24,500", "11:00"); null = none. */ amount?: string | null; tone: string; label: string; title: string; reason: string; /** A small badge after the words (a prospect's "Needs OK"). */ tag?: string | null; /** A red badge: "Overdue · 6 Nov" (a promise whose day has passed). */ late?: string | null; at: string; ctx: Ctx; children?: React.ReactNode; onOpen: () => void }) {
  if (ctx.design) {
    const sub = reason && reason !== amount ? reason : amount ? whenLabel(at, ctx.now) : null;
    // the design system v6 row, ONE shape on a phone and a desktop (phone density v2, owner 19 Nov): the words (the title; under it the kind, the overdue or tag chip, the reason and the quote link on ONE line) and the ONE button on the right.
    // The quiet buttons (Done, Not now) are in the card the row opens (tap the words): a phone shows one compact button per row, so more rows are in view.
    return (
      <div data-needs-row={cardKey} data-write className={`flex ${whole ? "flex-wrap gap-y-2" : "flex-nowrap"} items-center gap-x-3 px-4 py-2.5 md:gap-x-3.5 md:px-[18px] md:py-3.5`}>
        <span className="max-md:hidden">
          <RowIcon cardKey={cardKey} />
        </span>
        <div onClick={onOpen} title={`${title} · ${reason} · ${whenLabel(at, ctx.now)}`} className={`min-w-0 flex-1 cursor-pointer ${whole ? "basis-56" : ""}`}>
          <h3 id={`needs-${cardKey}`} className={`${whole ? "[overflow-wrap:anywhere]" : "max-md:line-clamp-2 md:truncate"} text-[15px] font-bold leading-snug`}>
            <span className="sr-only">{label}: </span>
            {title}
          </h3>
          <p className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5 text-[12.5px] text-muted">
            {late ? (
              <span data-needs-late="" className={`${badge} shrink-0 !py-0.5 !text-xs bg-red-bg text-red-text`}>
                {late}
              </span>
            ) : null}
            {tag ? (
              <span data-needs-tag="" className={`${badge} shrink-0 !py-0.5 !text-xs bg-amber-bg text-amber-text`}>
                {tag}
              </span>
            ) : null}
            <span data-needs-sub="" data-whole={whole ? "" : undefined} className={`min-w-0 max-w-full ${whole ? "[overflow-wrap:anywhere]" : "truncate"}`}>{sub && !sub.toLowerCase().startsWith(label.toLowerCase()) ? `${label} · ${sub}` : (sub ?? label)}</span>
            {quote ? (
              <Link prefetch={false} href={quote} data-needs-quote="" className="inline-flex min-h-7 shrink-0 items-center rounded-md border border-edge bg-surface px-2 text-xs font-semibold text-ink hover:bg-surface-2">
                {say(ctx.words, "today.quote.open")}
              </Link>
            ) : null}
          </p>
        </div>
        {amount ? (
          <span data-needs-amount="" className="shrink-0 whitespace-nowrap font-display text-lg font-extrabold max-md:text-[15px]">
            {amount}
          </span>
        ) : null}
        <div className={`flex items-center gap-2 ${whole ? "w-full flex-wrap md:ml-auto md:w-auto md:shrink-0 md:flex-nowrap" : "shrink-0"}`}>
          {children}
          <button type="button" data-needs="details" aria-expanded="false" aria-controls={`needs-full-${cardKey}`} onClick={onOpen} className="sr-only">
            {say(ctx.words, "today.row.details")}
          </button>
        </div>
      </div>
    );
  }
  // a phone: the badge and the words (two lines at most) on the first line, the buttons on the line under them; a desktop: all on one line
  return (
    <div data-needs-row={cardKey} data-write className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-2.5 md:min-h-14 md:flex-nowrap md:py-2">
      <span className={`${badge} shrink-0 !py-0.5 !text-xs ${tone}`}>{label}</span>
      <div onClick={onOpen} title={`${title} · ${reason} · ${whenLabel(at, ctx.now)}`} className="min-w-0 flex-1 basis-40 cursor-pointer text-[15px] max-md:line-clamp-2 md:flex md:items-baseline md:gap-1.5">
        <h3 id={`needs-${cardKey}`} className="font-semibold max-md:inline md:max-w-[60%] md:shrink-0 md:truncate">
          {title}
        </h3>
        {reason ? (
          <>
            <span aria-hidden="true" className="text-muted">
              {" · "}
            </span>
            <p className="text-muted max-md:inline md:min-w-0 md:flex-1 md:truncate">{reason}</p>
          </>
        ) : null}
      </div>
      <div className="flex shrink-0 items-center gap-2 max-md:basis-full max-md:justify-end">
        {/* the small badge sits with the buttons: beside them on a desktop, on their line on a phone (never a line of its own) */}
        {late ? (
          <span data-needs-late="" className={`${badge} shrink-0 !py-0.5 !text-xs bg-red-bg text-red-text max-md:mr-auto`}>
            {late}
          </span>
        ) : null}
        {tag ? (
          <span data-needs-tag="" className={`${badge} shrink-0 !py-0.5 !text-xs bg-amber-bg text-amber-text max-md:mr-auto`}>
            {tag}
          </span>
        ) : null}
        {children}
        <button type="button" data-needs="details" aria-expanded="false" aria-controls={`needs-full-${cardKey}`} onClick={onOpen} className="sr-only">
          {say(ctx.words, "today.row.details")}
        </button>
      </div>
    </div>
  );
}

function Note({ id, words }: { id: string; words: TodayWords }) {
  const { notes } = useNeeds();
  const note = notes[id];
  if (!note) return null;
  return (
    <p role="alert" className="rounded-lg border border-amber-text bg-amber-bg px-3 py-2 text-sm font-medium text-amber-text">
      {note.text}
      {note.mfa ? (
        <>
          {" "}
          <Link prefetch={false} href="/app/security" className="font-semibold underline">
            {say(words, "today.err.mfa.link")}
          </Link>
        </>
      ) : null}
    </p>
  );
}

/** Takes the card off the list at once, asks the server, and either says what happened or puts the card back with the reason. */
function useDecide(card: NeedsCard, offlineWords?: TodayWords) {
  const store = useNeeds();
  const router = useRouter();
  const v4 = useFrameData(NO_FRAME_DATA).v4 === true;
  /** `safe`: a tap that changes no money and sends nothing (skip, "Not now", handled): offline it waits for the network (app v4). Anything else is never queued: offline it says to ask again when back online. */
  const decide = async (run: () => Promise<DecisionResult>, opts: { safe?: boolean } = {}): Promise<void> => {
    if (v4 && typeof navigator !== "undefined" && !navigator.onLine) {
      if (opts.safe) return queueSafe(card.key, () => decide(run, opts));
      return store.notify(say(offlineWords ?? {}, "today.offline.again"));
    }
    store.clearNote(card.key);
    const index = store.remove(card.key);
    let result: DecisionResult;
    try {
      result = await run();
    } catch {
      result = { ok: false, error: "" };
    }
    if (result.ok) {
      store.notify(result.message);
      return;
    }
    store.restore(card, index, { text: result.error, mfa: result.mfa === true });
    if (result.stale) router.refresh();
  };
  return decide;
}

function Head({ tone, label, at, ctx, onCollapse }: { tone: string; label: string; at: string; ctx: Ctx; onCollapse?: () => void }) {
  return (
    <div className="flex items-center justify-between gap-2">
      <span className={`${badge} ${tone}`}>{label}</span>
      <span className="flex items-center gap-2 text-sm text-muted">
        {whenLabel(at, ctx.now)}
        {onCollapse ? (
          <button type="button" data-needs="less" aria-expanded="true" onClick={onCollapse} className="inline-flex min-h-9 max-md:min-h-11 items-center rounded-lg border border-edge px-2.5 text-sm font-semibold text-ink hover:bg-surface-2">
            {say(ctx.words, "today.row.less")}
          </button>
        ) : null}
      </span>
    </div>
  );
}

function ClassicCard({ c, item, ctx }: { c: NeedsCard; item: NeedsYouItem; ctx: Ctx }) {
  const { words } = ctx;
  const decide = useDecide(c, ctx.words);
  const router = useRouter();
  // a Lead Finder business (not the "N more" row): "Call from your phone" (a tel: link, the person's own dialer), "Plan a visit" and Skip. The assistant never calls a business (owner, Lead Finder v1.0, 18 Nov 2026)
  const acts = item.kind === "prospect_waiting" && item.prospect && ctx.actions?.prospect ? ctx.actions.prospect : null;
  const skip = () => void decide(() => acts!.skip(item.id), { safe: true });
  const prospectButtons = (row: boolean) =>
    acts ? (
      <>
        {telOf(item.prospect?.phone ?? null) ? (
          <a data-needs="phone" href={telOf(item.prospect?.phone ?? null) as string} className={row ? rowPrimary : `${primary} max-md:grow`}>
            {say(words, "lf.v6.call_phone")}
          </a>
        ) : null}
        <Link prefetch={false} data-needs="visit" href={`${item.href.replace(/\/retailers.*$/, "")}/visits${item.prospect?.leadId ? `?lead=${item.prospect.leadId}` : ""}`} className={row ? rowQuiet : quiet}>
          {say(words, "lf.v6.plan_visit")}
        </Link>
        <button type="button" data-needs="skip" onClick={skip} className={row ? rowQuiet : quiet}>
          {say(words, "lf.act.skip")}
        </button>
      </>
    ) : null;
  // "Enquired again": a person handled it (C1 #810): Done takes it off Today; the lead's id is the item's target (Owner, Admin and Sales; the API checks)
  const leadId = item.kind === "enquired_again" && ctx.role !== "viewer" && ctx.actions?.enquiryDone && item.target?.id ? item.target.id : null;
  // "Not now" on the two-step heads-up (C1 #1357; the Owner): it is hidden for 30 days, then it may come back
  const later = item.kind === "two_step_off" && ctx.role === "owner" && ctx.actions?.twoStepLater ? () => void decide(() => ctx.actions!.twoStepLater!(), { safe: true }) : null;
  const enquiryDone = leadId ? () => void decide(() => ctx.actions!.enquiryDone!(leadId), { safe: true }) : null;
  // the heads-up's "customer" is the account itself: said in the person's language (the API sends English)
  const pay = item.kind === "whatsapp_payment_needed";
  const payKey = item.ref === "payment_replies" ? "today.ns.payment_replies" : "today.ns.payment"; // replies are refused too, or only first messages
  // "Move the visit" / "Cancel the visit" and "Leave it": only where the API said which wish it is and this screen may decide (Owner, Admin, Sales); else the row only opens the call
  const vc = item.kind === "visit_change_requested" && item.visitChange && ctx.role !== "viewer" && ctx.actions?.visitChange ? item.visitChange : null;
  // WHAT changes is said on the row (worded on the server: item.visitChange.line); a move without the agreed new time offers the call as the main button and no "Move the visit"
  const vcLine = vc?.line ?? null;
  // "Did they ask not to be called?": the two answers (equal, clearly different) and "Read the call"; "They asked not to be called" cannot be taken back, so it asks once more
  const rf = item.kind === "refusal_to_check" ? (ctx.actions?.refusalAnswer ?? null) : null; // bound only for the Owner and Admin
  const rfAnswer = (answer: "asked" | "fine") => void decide(() => rf!(item.id, answer), { safe: false });
  const rfButtons = (main: string, quietBtn: string) => (rf ? <RefusalButtons words={words} names={item.customer} href={item.href} main={main} quiet={quietBtn} answer={rfAnswer} /> : null);
  const vcAcceptable = vc !== null && vc.acceptable;
  const vcAccept = vc ? () => void decide(() => ctx.actions!.visitChange!(item.id, "accept"), { safe: true }) : null;
  const vcLeave = vc ? () => void decide(() => ctx.actions!.visitChange!(item.id, "decline"), { safe: true }) : null;
  // the buttons of that row, in the look of the row (compact: `main` / `quietBtn`) or of the opened card; ONE piece of code for both
  const vcButtons = (main: string, quietBtn: string, callWord: string) =>
    vc ? (
      <>
        {vc.clear && vcAcceptable ? null : (
          <Link prefetch={false} data-needs="vc-call" href={item.href} className={main}>
            {say(words, callWord)}
          </Link>
        )}
        {vcAcceptable ? (
          <button type="button" data-needs="vc-accept" onClick={vcAccept!} className={vc.clear ? main : quietBtn}>
            {say(words, vc.wish === "move" ? "today.act.vc.move" : "today.act.vc.cancel")}
          </button>
        ) : null}
        <button type="button" data-needs="vc-leave" onClick={vcLeave!} className={quietBtn}>
          {say(words, "today.act.vc.leave")}
        </button>
      </>
    ) : null;
  const paused = item.kind === "auto_replies_paused" ? (item.ref === "away_message" ? "away_paused" : "replies_paused") : null;
  const nm = pay ? say(words, "today.cust.payment") : paused ? say(words, `today.cust.${paused}`) : item.kind === "two_step_off" ? say(words, "today.cust.account") : item.kind === "phone_needs_prices" ? say(words, "today.cust.phone") : item.kind === "support_asks" ? say(words, "today.cust.support").replace("{brand}", BRAND_NAME) : customerName(item.customer, words);
  const k = item.kind === "outreach_paused" && item.target?.type === "calls" ? CALLS_PAUSED : KIND[item.kind];
  const facts: [string, string][] = [[say(words, k.who), nm]];
  if (item.city) facts.push([say(words, "today.fact.city"), item.city]);
  if (item.amount_paise !== null) facts.push([say(words, "today.fact.amount"), formatRupeesShort(item.amount_paise)]);
  facts.push([say(words, "today.fact.when"), ago(item.at, ctx.now)]);
  const [open, setOpen] = React.useState(false);
  const name = nm;
  // the row is SHORT (owner, 4 Nov: "Quote | Lakshmi · ₹40,000"): the amount when there is one, the hot lead's own gist (English only, as before), else just the name; the API's full sentence is in the opened card
  // a kind whose summary is OUR words (OWN_WORDS: the Lead Finder's "fit 64 · low stock") is short already and shown in every language
  const reason = rf ? say(words, "today.ns.refusal") : vcLine ? vcLine : pay ? say(words, payKey) : paused ? say(words, `today.ns.${paused}`) : item.rowLine !== undefined ? item.rowLine : item.kind === "enquired_again" ? say(words, "today.sum.enquired.row") : OWN_WORDS.includes(item.kind) ? item.summary : item.amount_paise !== null ? formatRupeesShort(item.amount_paise) : item.kind === "hot_lead_waiting" && ctx.lang === "en" ? item.summary : item.kind === "voice_credits" ? item.summary : "";
  const tag = item.prospect?.needsOk ? say(words, "today.prospect.needsok") : null;
  if (ctx.compact && !open) {
    return (
      <CompactRow cardKey={c.key} tone={k.tone} whole={vc !== null || rf !== null} label={say(words, `${k.kind}.row`)} title={`${name}${item.city ? `, ${item.city}` : ""}`} reason={reason} tag={tag} amount={typeof item.amount_paise === "number" && item.amount_paise > 0 ? formatRupeesShort(item.amount_paise) : null} at={item.at} ctx={ctx} onOpen={() => setOpen(true)}>
        {acts ? (
          prospectButtons(true)
        ) : rf ? (
          rfButtons(rowPrimary, rowQuietShown)
        ) : vc ? (
          vcButtons(rowPrimary, rowQuietShown, "today.step.visitchange.row")
        ) : pay ? (
          <>
            <a data-needs="payment" href={META_PAYMENT_URL} target="_blank" rel="noopener noreferrer" className={rowPrimary}>
              {say(words, "today.step.payment.row")}
            </a>
            {item.href === "" ? null : (
              <Link prefetch={false} data-needs="chats" href={item.href} className={rowQuiet}>
                {say(words, "today.act.payment.chats")}
              </Link>
            )}
          </>
        ) : item.href === "" ? null : (
          <Link prefetch={false} href={item.href} className={rowPrimary}>
            {say(words, paused || item.kind.startsWith("reply_") ? k.step : `${k.step}.row`)}
          </Link>
        )}
        {enquiryDone ? (
          <button type="button" data-needs="done" onClick={enquiryDone} className={rowQuiet}>
            {say(words, "today.act.handled.row")}
          </button>
        ) : null}
        {later ? (
          <button type="button" data-needs="later" onClick={later} className={rowQuiet}>
            {say(words, "today.act.twostep.later")}
          </button>
        ) : null}
      </CompactRow>
    );
  }
  return (
    <article id={`needs-full-${c.key}`} aria-labelledby={`needs-${c.key}`} data-write className={card}>
      <Head tone={k.tone} label={say(words, k.kind)} at={item.at} ctx={ctx} onCollapse={ctx.compact ? () => setOpen(false) : undefined} />
      <h3 id={`needs-${c.key}`} className="text-lg font-semibold leading-snug">
        {nm}
        {item.city ? `, ${item.city}` : ""}
      </h3>
      <p className="text-base text-muted [overflow-wrap:anywhere]">
        {say(words, `agent.${item.agent}`)} · {ago(item.at, ctx.now)}
      </p>
      <p className="whitespace-pre-wrap [overflow-wrap:anywhere]">{pay ? say(words, payKey) : paused ? say(words, `today.ns.${paused}`) : item.kind === "enquired_again" ? say(words, "today.sum.enquired") : ctx.lang !== "en" ? <CardSentence item={item} words={words} lang={ctx.lang} /> : item.summary}</p>
      {item.kind === "plan_upsell" ? null : (
      <dl className="flex flex-wrap gap-x-6 gap-y-2 rounded-xl bg-surface-2 p-3">
        {facts.map(([label, value]) => (
          <div key={label} className="min-w-0 max-w-full">
            <dt className="text-sm text-muted">{label}</dt>
            <dd className="break-words font-semibold tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      )}
      <Note id={c.key} words={words} />
      <div className="flex flex-wrap items-center gap-2">
        {acts ? (
          prospectButtons(false)
        ) : rf ? (
          rfButtons(primary, quiet)
        ) : vc ? (
          vcButtons(primary, quiet, "today.step.visitchange")
        ) : pay ? (
          <>
            <a data-needs="payment" href={META_PAYMENT_URL} target="_blank" rel="noopener noreferrer" className={primary}>
              {say(words, "today.step.payment")}
            </a>
            {item.href === "" ? null : (
              <Link prefetch={false} data-needs="chats" href={item.href} className={quiet}>
                {say(words, "today.act.payment.chats")}
              </Link>
            )}
          </>
        ) : item.href === "" ? null : (
          <Link prefetch={false} href={item.href} className={primary}>
            {say(words, k.step)}
          </Link>
        )}
        {enquiryDone ? (
          <button type="button" data-needs="done" onClick={enquiryDone} className={quiet}>
            {say(words, "today.act.enquired.done")}
          </button>
        ) : null}
        {later ? (
          <button type="button" data-needs="later" onClick={later} className={quiet}>
            {say(words, "today.act.twostep.later")}
          </button>
        ) : null}
        {item.href === "" || pay ? null : (
          <Link prefetch={false} href={item.href} className={`${quiet} ml-auto gap-1.5 text-brand-text`}>
            {say(words, "common.open")}
            <ArrowRight className="size-4" aria-hidden="true" />
          </Link>
        )}
      </div>
      {item.kind === "plan_upsell" ? null : <p className="text-sm text-muted">{say(words, "today.hint.nothingSent")}</p>}
    </article>
  );
}

/** An amount the message names ("₹500", "Rs 500", "500 రూపాయలు"), as "₹500", or null: the row says the price without showing the message. */
const AMOUNT: readonly RegExp[] = [/₹\s?(\d[\d,]*(?:\.\d{1,2})?)/, /\brs\.?\s?(\d[\d,]*)/i, /(\d[\d,]*)\s*(?:rupees?|రూపాయ|रुपय|रुपए|रुपये|ರೂಪಾಯ)/i];
export function amountIn(text: string): string | null {
  for (const re of AMOUNT) {
    const m = re.exec(text);
    if (!m) continue;
    const n = Number(m[1].replace(/,/g, ""));
    if (Number.isFinite(n) && n > 0) return `₹${n.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
  }
  return null;
}

/**
 * The one line of a held message's row (owner's review, 5 Nov): never the message's own words (they open with the row), a short summary in the person's language: what it is ("Price reply", "Follow-up", "Order update") and the amount
 * it names when it names one ("Price reply · ₹500").
 */
export function messageSummary(m: OutboxCardMessage, words: TodayWords): string {
  const what = m.flags.includes("money") ? "today.sum.price" : m.flags.includes("commitment") ? "today.sum.promise" : m.flags.includes("complaint") ? "today.sum.complaint" : `today.sum.${m.category}`;
  const amount = m.flags.includes("money") ? amountIn(m.text) : null;
  return amount ? `${say(words, what)} · ${amount}` : say(words, what);
}

function OutboxCard({ c, ctx }: { c: Extract<NeedsCard, { type: "outbox" }>; ctx: Ctx }) {
  const { words, actions, role } = ctx;
  const decide = useDecide(c, ctx.words);
  const store = useNeeds();
  const [editing, setEditing] = React.useState(false);
  const [draft, setDraft] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [editError, setEditError] = React.useState<string | null>(null);
  const m = c.message;
  const b = badgeOf(m);
  const customer = customerName(c.customer, words);
  const may = (role === "owner" || role === "admin") && actions !== null && m !== null;
  const title = say(words, `today.title.${m?.category ?? "other"}`, { customer });
  const [open, setOpen] = React.useState(false);

  const save = async () => {
    if (!actions) return;
    setBusy(true);
    setEditError(null);
    let result: DecisionResult;
    try {
      result = await actions.editMessage(c.id, draft);
    } catch {
      result = { ok: false, error: say(words, "today.err.generic") };
    }
    setBusy(false);
    if (!result.ok) {
      setEditError(result.error || say(words, "today.err.generic"));
      return;
    }
    store.update(c.key, (x) => (x.type === "outbox" && x.message ? { ...x, message: { ...x.message, text: result.ok && result.text ? result.text : draft.trim() } } : x));
    setEditing(false);
    store.notify(result.message);
  };

  if (ctx.compact && !open) {
    return (
      <CompactRow cardKey={c.key} tone={b.tone} label={say(words, `${b.key}.row`)} title={title} reason={m ? messageSummary(m, words) : say(words, "today.notext")} amount={m ? amountIn(m.text) : null} quote={ctx.folds?.get(c.key) ?? null} at={c.at} ctx={ctx} onOpen={() => setOpen(true)}>
        {may ? (
          <>
            <button type="button" onClick={() => void decide(() => actions.approveMessage(c.id))} className={rowPrimary} aria-label={say(words, "today.act.approve")}>
              {say(words, "today.act.approve.row")}
            </button>
            <button type="button" onClick={() => void decide(() => actions.rejectMessage(c.id), { safe: true })} className={rowQuiet}>
              {say(words, "today.act.notnow")}
            </button>
          </>
        ) : null}
      </CompactRow>
    );
  }
  return (
    <article id={`needs-full-${c.key}`} aria-labelledby={`needs-${c.key}`} data-write className={card}>
      <Head tone={b.tone} label={say(words, b.key)} at={c.at} ctx={ctx} onCollapse={ctx.compact ? () => setOpen(false) : undefined} />
      <h3 id={`needs-${c.key}`} className="text-lg font-semibold leading-snug">
        {title}
        {c.city ? <span className="font-normal text-muted"> · {c.city}</span> : null}
      </h3>
      {m === null ? (
        <p className="rounded-xl bg-surface-2 p-3.5 text-base text-muted">{say(words, "today.notext")}</p>
      ) : editing ? (
        <div className="flex flex-col gap-2">
          <label htmlFor={`edit-${c.key}`} className="text-sm font-semibold">
            {say(words, "today.edit.label")}
          </label>
          <DictTextarea id={`edit-${c.key}`} lang={m.language} value={draft} maxLength={MAX_WORDS} onChange={(e) => setDraft(e.target.value)} rows={6} className="min-h-32 w-full rounded-xl border border-edge bg-bg p-3 text-base text-ink focus:border-brand-edge" />
          <p className="text-sm text-muted">{say(words, "today.edit.hint")}</p>
          {editError ? (
            <p role="alert" className="text-sm font-medium text-red-text">
              {editError}
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busy || draft.trim().length < 2} onClick={() => void save()} className={primary}>
              {busy ? say(words, "today.act.working") : say(words, "today.act.save")}
            </button>
            <button type="button" disabled={busy} onClick={() => setEditing(false)} className={quiet}>
              {say(words, "today.act.cancel")}
            </button>
          </div>
        </div>
      ) : (
        <>
          <div className="rounded-xl rounded-bl-sm bg-surface-2 px-4 py-3.5">
            {m.media.length > 0 ? (
              <div className="mb-2">
                <MessagePhotos media={m.media} words={words} size="md" />
              </div>
            ) : null}
            <p lang={m.language} className="whitespace-pre-wrap text-base [overflow-wrap:anywhere]">
              {m.text}
            </p>
            {m.gloss ? (
              <div data-part="gloss" className="mt-2 border-t border-line pt-2">
                <p className="text-sm font-semibold text-muted">{say(words, "outbox.gloss")}</p>
                <p lang="en" className="whitespace-pre-wrap text-base [overflow-wrap:anywhere]">
                  {m.gloss}
                </p>
              </div>
            ) : null}
            <p className="mt-2 text-sm text-muted">{say(words, "today.goes", { language: say(words, `today.lang.${m.language}`) })}</p>
          </div>
          <p className="text-sm text-muted">{say(words, "today.why", { reason: (ctx.lang !== "en" && words[`outbox.reason.${m.reason}`]) || m.reasonText })}</p>
        </>
      )}
      <Note id={c.key} words={words} />
      {may && !editing ? (
        <div className="flex flex-wrap gap-2">
          <button type="button" data-needs="approve" onClick={() => void decide(() => actions.approveMessage(c.id))} className={`${primary} max-md:grow`}>
            {say(words, "today.act.approve")}
          </button>
          <button
            type="button"
            onClick={() => {
              setDraft(m.text);
              setEditError(null);
              setEditing(true);
            }}
            className={secondary}
          >
            {say(words, "today.act.edit")}
          </button>
          <button type="button" onClick={() => void decide(() => actions.rejectMessage(c.id), { safe: true })} className={quiet}>
            {say(words, "today.act.notnow")}
          </button>
        </div>
      ) : null}
    </article>
  );
}

/**
 * What the call is about, in a few words, in the person's language ("price and visit"): the topics found in the request's own words (the API writes them in English) are named from the translations, so a Telugu row is Telugu all through. When no topic is
 * recognised English shows the request's own sentence; another language shows nothing rather than a line in English.
 */
const TOPICS: readonly [string, RegExp][] = [["price", /\b(price|prices|rate|rates|cost)\b/i], ["quote", /\b(quote|quotation|estimate)\b/i], ["stock", /\b(stock|availability|available)\b/i], ["order", /\border(s)?\b/i], ["delivery", /\bdeliver(y|ies)\b/i], ["visit", /\b(visit|store|shop|showroom)\b/i]];
function callReason(words: TodayWords, reason: string, lang: string): string {
  const found = TOPICS.filter(([, re]) => re.test(reason)).map(([key]) => say(words, `today.topic.${key}`));
  if (found.length === 0) return lang === "en" ? reason : "";
  return found.length === 1 ? found[0] : `${found.slice(0, -1).join(", ")} ${say(words, "today.topic.and")} ${found[found.length - 1]}`;
}

function CallCard({ c, ctx }: { c: Extract<NeedsCard, { type: "call" }>; ctx: Ctx }) {
  const { words, actions, role } = ctx;
  const decide = useDecide(c, ctx.words);
  const customer = customerName(c.customer, words);
  const r: CallCardRequest | null = c.request;
  const owner = role === "owner" && actions !== null;
  const [open, setOpen] = React.useState(false);
  if (ctx.compact && !open) {
    return (
      <CompactRow cardKey={c.key} tone="bg-info-bg text-info-text" label={say(words, "today.badge.call.row")} title={titled(say(words, "today.title.call", { customer }))} reason={r ? callReason(words, r.reason, ctx.lang) : ""} at={c.at} ctx={ctx} onOpen={() => setOpen(true)}>
        {owner ? (
          <>
            <button type="button" onClick={() => void decide(() => actions.approveCall(c.id))} className={rowPrimary} aria-label={say(words, "today.act.callok")}>
              {say(words, "today.act.callok.row")}
            </button>
            <button type="button" onClick={() => void decide(() => actions.offerVisit(c.id, r?.language ?? "en"))} className={rowQuiet} aria-label={say(words, "today.act.visit")}>
              {say(words, "today.act.visit.row")}
            </button>
          </>
        ) : null}
      </CompactRow>
    );
  }
  return (
    <article id={`needs-full-${c.key}`} aria-labelledby={`needs-${c.key}`} data-write className={card}>
      <Head tone="bg-info-bg text-info-text" label={say(words, "today.badge.call")} at={c.at} ctx={ctx} onCollapse={ctx.compact ? () => setOpen(false) : undefined} />
      <h3 id={`needs-${c.key}`} className="text-lg font-semibold leading-snug">
        {titled(say(words, "today.title.call", { customer }))}
        {c.city ? <span className="font-normal text-muted"> · {c.city}</span> : null}
      </h3>
      {r ? <p lang="en" className="text-base text-muted [overflow-wrap:anywhere]">{r.reason}</p> : null}
      <Note id={c.key} words={words} />
      {owner ? (
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => void decide(() => actions.approveCall(c.id))} className={`${primary} max-md:grow`}>
            {say(words, "today.act.callok")}
          </button>
          <button type="button" onClick={() => void decide(() => actions.offerVisit(c.id, r?.language ?? "en"))} className={secondary}>
            {say(words, "today.act.visit")}
          </button>
        </div>
      ) : (
        <p className="text-sm text-muted">{say(words, "today.owneronly")}</p>
      )}
    </article>
  );
}

/**
 * A caller asked to talk to a person (C1 #347). "Call back" opens the lead the call belongs to (the number is there); "Done" says the team called back and takes the card off (Owner, Admin, Sales; the API checks). A call with no lead has no
 * Call back, only Done. The call's own short summary is the API's English: shown in English only, like a call request's reason.
 */
function PersonCard({ c, ctx }: { c: Extract<NeedsCard, { type: "person" }>; ctx: Ctx }) {
  const { words, actions, role } = ctx;
  const decide = useDecide(c, ctx.words);
  const customer = customerName(c.customer, words);
  const handled = role !== "viewer" && actions?.callHandled ? actions.callHandled : null;
  const also = c.also ?? []; // the same person's other calls for the same visit time: this one row settles them all
  const done = handled ? () => void decide(() => (also.length > 0 ? handled(c.id, also) : handled(c.id)), { safe: true }) : null;
  const times = also.length > 0 ? say(words, "today.asked.times", { n: also.length + 1 }) : "";
  const gist = c.gist && ctx.lang === "en" ? c.gist : "";
  const [open, setOpen] = React.useState(false);
  const visit = c.bookHref !== null; // a caller who agreed a visit time (C1 #354): Book is the first move
  // "Book this visit" from the call itself (C1, 22 Dec 2026): Owner, Admin and Sales, only where the API sent `visit_asked` and says it can work. The form and the reason line are a chunk of their own (PersonBook); the row's button is here, so it is there from the first paint;
  // only this decision is here, so the old "Book" (Visits) link is right before the chunk arrives: not beside the press, nor for a visit already booked from this call
  const asked = c.book?.asked;
  const canBook = !!asked?.bookable && role !== "viewer" && !!actions?.bookFromCall && !!actions.visit?.slots;
  const [booking, setBooking] = React.useState(false);
  const visitsLink = visit && !canBook && asked?.reason !== "already_booked";
  const tone = visit ? "bg-amber-bg text-amber-text" : "bg-red-bg text-red-text";
  const when = c.visitAt ? `${dayShort(indiaDayOf(c.visitAt), ctx.lang)}, ${indiaClock(c.visitAt)}` : null;
  const owed = c.followUp ?? null; // a call said somebody would follow up: the server's sentence says why
  const hung = c.hungUp ?? null; // nobody could help this caller: a PERSON calls back from their own phone, the assistant never does
  const lost = c.hungUp !== undefined;
  const why = hung ? [hung.through ? (hung.seconds === 1 ? say(words, "today.hungup.after.one") : say(words, "today.hungup.after", { n: String(hung.seconds) })) : say(words, "today.hungup.busy"), ...(hung.calls > 1 ? [say(words, "today.hungup.calls", { n: String(hung.calls) })] : []), ...(c.callBack ? [say(words, "today.hungup.ending", { n: c.callBack.phone.slice(-3) })] : [])].join(" · ") : (owed?.why ?? "");
  const title = titled(lost ? say(words, "today.title.hungup", { customer }) : owed ? say(words, "today.title.owed", { customer }) : visit ? (when ? say(words, "today.title.visitcall", { customer, when }) : say(words, "today.title.visitcall.notime", { customer })) : say(words, "today.title.person", { customer }));
  // the row's title is short, so the day and the time are always in view ("Meena, visit Mon 19 Oct, 11 am"); the opened card says it as a sentence
  const rowTitle = !lost && !owed && visit && when ? titled(say(words, "today.title.visitcall.row", { customer, when: when.replace(",", "") })) : title;
  const badge = lost ? "today.badge.hungup" : owed ? "today.badge.owed" : visit ? "today.badge.visit" : "today.badge.person";
  // a to-do from a TEST call (C1 #1709, item 25): marked, so nobody rings a tester
  const test = c.test ? say(words, "today.fromtest") : null;
  const first = visitsLink ? { href: c.bookHref as string, label: say(words, "today.act.book") } : c.leadHref ? { href: c.leadHref, label: say(words, "today.act.callback") } : owed ? { href: owed.callHref, label: say(words, "today.act.opencall") } : null;
  if (ctx.compact && !open) {
    return (
      <CompactRow cardKey={c.key} tone={tone} label={say(words, `${badge}.row`)} title={rowTitle} whole={visit} reason={owed ? why : [times, gist].filter(Boolean).join(" · ")} tag={test} amount={c.visitAt && !canBook ? indiaClock(c.visitAt) : null} at={c.at} ctx={ctx} onOpen={() => setOpen(true)}>
        {canBook ? (
          // a caller who asked for a visit: booking it is the row's main move (owner, 27 Dec 2026); it opens the form with the name, the day and the time filled in, and the line that says whether a WhatsApp confirmation goes out
          <button type="button" data-part="row-book-visit" onClick={() => { setBooking(true); setOpen(true); }} className={rowPrimary}>
            {say(words, "calls6.bv.confirm")}
          </button>
        ) : null}
        {c.callBack ? (
          // the caller's number (C1, 1 Dec 2026): the way to call them back, right in the row (Owner, Admin, Sales only: the API sends it to nobody else)
          <a href={telHref(c.callBack.phone)} data-part="row-call" className={canBook ? rowQuiet : rowPrimary} aria-label={say(words, "cb.call", { number: c.callBack.phone })}>
            {say(words, "today.act.callback")}
          </a>
        ) : first ? (
          <Link prefetch={false} href={first.href} className={canBook ? rowQuiet : rowPrimary}>
            {first.label}
          </Link>
        ) : null}
        {done ? (
          <button type="button" onClick={done} className={rowQuiet} aria-label={say(words, "today.act.handled")}>
            {say(words, "today.act.handled.row")}
          </button>
        ) : null}
      </CompactRow>
    );
  }
  return (
    <article id={`needs-full-${c.key}`} aria-labelledby={`needs-${c.key}`} data-write className={card}>
      <Head tone={tone} label={say(words, badge)} at={c.at} ctx={ctx} onCollapse={ctx.compact ? () => setOpen(false) : undefined} />
      <h3 id={`needs-${c.key}`} className="text-lg font-semibold leading-snug">
        {title}
        {c.city ? <span className="font-normal text-muted"> · {c.city}</span> : null}
      </h3>
      {owed ? <p lang={hung ? undefined : "en"} data-part="followup-why" className="text-base text-muted [overflow-wrap:anywhere]">{why}</p> : gist ? <p lang="en" className="text-base text-muted [overflow-wrap:anywhere]">{gist}</p> : null}
      {times ? <p data-part="asked-times" className="text-sm font-semibold text-ink">{times}</p> : null}
      {canBook ? null : <p className="text-sm text-muted">{say(words, lost ? "today.hungup.hint" : owed ? "today.owed.hint" : visit ? "today.visitcall.hint" : "today.person.hint")}</p>}
      {test ? <p data-part="from-test" className="text-sm font-semibold text-amber-text">{test}</p> : null}
      <CallBackBox words={words} value={c.callBack} todo lang={ctx.lang} />
      {asked ? <PersonBook c={c} ctx={ctx} can={canBook} startOpen={booking} /> : null}
      <Note id={c.key} words={words} />
      <div className="flex flex-wrap gap-2">
        {first ? (
          <Link prefetch={false} href={first.href} className={`${primary} max-md:grow`}>
            {first.label}
          </Link>
        ) : null}
        {done ? (
          <button type="button" onClick={done} className={secondary}>
            {say(words, owed && !lost ? "today.owed.done" : "today.act.handled")}
          </button>
        ) : null}
      </div>
    </article>
  );
}

/**
 * A price question or a promise the shop made to a customer (C1, 15-16 Nov, `GET /price-asks`): "Price asked: Semi silk tissue" or "Promised: …", the customer and the day they need it by ("by Sun, 23 Nov"). The earliest deadline comes first (the API's order). Open the chat to answer, then Done: the item leaves Today. The words of the hint are held back in English (they speak of a price and a promise made in the shop's name) until a person approves them.
 */
function PromiseCard({ c, ctx }: { c: Extract<NeedsCard, { type: "promise" }>; ctx: Ctx }) {
  const { words, actions, role } = ctx;
  const decide = useDecide(c, ctx.words);
  const customer = customerName(c.customer, words);
  const done = role !== "viewer" && actions?.priceAskAnswered ? actions.priceAskAnswered : null;
  const [open, setOpen] = React.useState(false);
  const price = c.kind === "price";
  const visit = visitRequestKey(c.item); // a visit request: a fixed line, in the reader's language
  const title = visit ? say(words, visit, { when: visitRequestWhen(c.item) }) : say(words, price ? "today.ask.price" : "today.ask.promise", { item: c.item });
  const today = todayInIndia(ctx.now);
  const late = c.neededBy !== null && c.neededBy <= today; // due today or already past
  const overdue = c.neededBy !== null && c.neededBy < today; // the day has passed (owner, 17 Nov): "Overdue · 6 Nov" in red
  const tone = late ? "bg-red-bg text-red-text" : "bg-amber-bg text-amber-text";
  const lateText = overdue && c.neededBy ? say(words, "today.overdue", { day: dayMonth(c.neededBy, ctx.lang) }) : null;
  const by = c.neededBy && !overdue ? say(words, "today.ask.by", { day: dayShort(c.neededBy, ctx.lang) }) : null;
  const line = [customer, by].filter(Boolean).join(" · ");
  if (ctx.compact && !open) {
    return (
      <CompactRow cardKey={c.key} tone={tone} label={say(words, ctx.design ? (price ? "today.badge.price.row" : "today.badge.promise.row") : "today.ask.badge.row")} title={ctx.design && !visit ? c.item : title} reason={line} late={lateText} at={c.at} ctx={ctx} onOpen={() => setOpen(true)}>
        {c.chatHref ? (
          <Link prefetch={false} href={c.chatHref} className={rowPrimary}>
            {say(words, "today.ask.chat.row")}
          </Link>
        ) : null}
        {done ? (
          <button type="button" onClick={() => void decide(() => done(c.id), { safe: true })} className={rowQuiet} aria-label={say(words, "today.ask.done")}>
            {say(words, "today.act.handled.row")}
          </button>
        ) : null}
      </CompactRow>
    );
  }
  return (
    <article id={`needs-full-${c.key}`} aria-labelledby={`needs-${c.key}`} data-write data-needs="promise" className={card}>
      <Head tone={tone} label={say(words, "today.ask.badge")} at={c.at} ctx={ctx} onCollapse={ctx.compact ? () => setOpen(false) : undefined} />
      <h3 id={`needs-${c.key}`} className="text-lg font-semibold leading-snug">
        {title}
      </h3>
      {line || lateText ? (
        <p className="flex flex-wrap items-center gap-2 text-base text-muted">
          {line}
          {lateText ? (
            <span data-needs-late="" className={`${badge} bg-red-bg text-red-text`}>
              {lateText}
            </span>
          ) : null}
        </p>
      ) : null}
      <p className="text-sm text-muted">{say(words, price ? "today.ask.hint.price" : "today.ask.hint.promise", { customer })}</p>
      <Note id={c.key} words={words} />
      <div className="flex flex-wrap gap-2">
        {c.chatHref ? (
          <Link prefetch={false} href={c.chatHref} className={`${primary} max-md:grow`}>
            {say(words, "today.ask.chat")}
          </Link>
        ) : null}
        {done ? (
          <button type="button" onClick={() => void decide(() => done(c.id), { safe: true })} className={secondary}>
            {say(words, "today.ask.done")}
          </button>
        ) : null}
      </div>
    </article>
  );
}

/** A plan that left out people whose consent is unknown: "12 people need to agree first". They are NOT called. The Owner asks them on WhatsApp (a "reply OK": not consent until they agree) or confirms they agreed (recorded, a new plan for them), or closes the item. Others see the line only. */
function AskFirstCard({ c, ctx }: { c: Extract<NeedsCard, { type: "ask_first" }>; ctx: Ctx }) {
  const { words, actions, role } = ctx;
  const t = (k: string, v?: Record<string, string | number>) => say(words, k, v);
  const owner = role === "owner" ? (actions?.askFirst ?? null) : null;
  const [gone, setGone] = React.useState(false);
  if (gone) return null;
  return (
    <article id={`needs-full-${c.key}`} aria-labelledby={`needs-${c.key}`} data-write data-needs="ask-first" className={card}>
      <Head tone="bg-amber-bg text-amber-text" label={t("dst.af.row")} at={c.at} ctx={ctx} />
      <h3 id={`needs-${c.key}`} className="text-lg font-semibold leading-snug">
        {t("dst.af.title", { n: c.people })}
      </h3>
      {c.goal ? <p className="text-base text-muted [overflow-wrap:anywhere]">{c.goal}</p> : null}
      <p className="text-sm text-muted">{t("dst.af.why")}</p>
      {c.asked > 0 ? <p data-part="ask-first-asked" className="text-sm text-muted">{t("dst.af.asked", { n: c.asked })}</p> : null}
      {owner ? (
        <>
          <AskFirstActions t={t} people={c.people} channel={c.channel} onAsk={(how) => owner.ask(c.taskId, how)} />
          <div>
            <button
              type="button"
              data-part="ask-first-dismiss"
              onClick={() => void owner.dismiss(c.taskId).then((r) => (r.ok ? setGone(true) : undefined))}
              className={`${rowQuiet} !min-h-11`}
            >
              {t("dst.af.dismiss")}
            </button>
          </div>
        </>
      ) : null}
    </article>
  );
}

/** Moves the time shown on a proposal after a move: the day and the slot are India time. */
const startsAt = (date: string, slot: string) => new Date(`${date}T${slot}:00+05:30`).toISOString();

function VisitProposalCard({ c, ctx }: { c: Extract<NeedsCard, { type: "visit" }>; ctx: Ctx }) {
  const { words, actions, role, lang, now } = ctx;
  const decide = useDecide(c, ctx.words);
  const store = useNeeds();
  const [moving, setMoving] = React.useState(false);
  const [pick, setPick] = React.useState<SlotChoice>({ date: indiaDayOf(c.visit.startsAt), slot: null });
  const [busy, setBusy] = React.useState(false);
  const [moveError, setMoveError] = React.useState<string | null>(null);
  const v = c.visit;
  const may = role !== "viewer" && actions !== null && actions.visit !== null;
  const today = todayInIndia(now);
  const when = `${dayShort(indiaDayOf(v.startsAt), lang)}, ${indiaClock(v.startsAt)}`;
  const facts: [string, string][] = [
    [say(words, "today.visit.when"), when],
    [say(words, "today.visit.party"), say(words, v.partySize === 1 ? "visits.party.one" : "visits.party.other", { n: v.partySize })],
  ];
  if (v.purpose) facts.push([say(words, "today.visit.purpose"), v.purpose]);
  const [open, setOpen] = React.useState(false);

  const move = async () => {
    if (!actions?.visit || pick.slot === null) return;
    setBusy(true);
    setMoveError(null);
    let result: DecisionResult;
    try {
      result = await actions.visit.move(c.id, pick.date, pick.slot);
    } catch {
      result = { ok: false, error: say(words, "today.err.generic") };
    }
    setBusy(false);
    if (!result.ok) {
      setMoveError(result.error || say(words, "today.err.generic"));
      return;
    }
    const at = startsAt(pick.date, pick.slot);
    store.update(c.key, (x) => (x.type === "visit" ? { ...x, visit: { ...x.visit, startsAt: at } } : x));
    setMoving(false);
    store.notify(result.message);
  };

  if (ctx.compact && !open) {
    return (
      <CompactRow cardKey={c.key} tone="bg-amber-bg text-amber-text" label={say(words, "today.badge.visit.row")} title={say(words, "today.title.visit.proposed", { who: v.who })} reason={facts.map((f) => f[1]).join(" · ")} amount={indiaClock(v.startsAt)} at={c.at} ctx={ctx} onOpen={() => setOpen(true)}>
        {may ? (
          <button type="button" onClick={() => void decide(() => actions.visit!.confirm(c.id))} className={rowPrimary} aria-label={say(words, "today.act.vconfirm")}>
            {say(words, "today.act.vconfirm.row")}
          </button>
        ) : null}
      </CompactRow>
    );
  }
  return (
    <article id={`needs-full-${c.key}`} aria-labelledby={`needs-${c.key}`} data-write className={card}>
      <Head tone="bg-amber-bg text-amber-text" label={say(words, "today.badge.visit")} at={c.at} ctx={ctx} onCollapse={ctx.compact ? () => setOpen(false) : undefined} />
      <h3 id={`needs-${c.key}`} className="text-lg font-semibold leading-snug [overflow-wrap:anywhere]">
        {say(words, "today.title.visit.proposed", { who: v.who })}
        {v.city ? <span className="font-normal text-muted"> · {v.city}</span> : null}
      </h3>
      <dl className="flex flex-wrap gap-x-6 gap-y-2 rounded-xl bg-surface-2 p-3">
        {facts.map(([label, value]) => (
          <div key={label} className="min-w-0 max-w-full">
            <dt className="text-sm text-muted">{label}</dt>
            <dd className="break-words font-semibold tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="text-sm text-muted">{say(words, "today.visit.hint")}</p>
      <Note id={c.key} words={words} />
      {moving && actions?.visit ? (
        <div className="flex flex-col gap-3 rounded-xl bg-surface-2 p-3.5">
          <SlotPicker words={words} lang={lang} min={today} value={pick} onChange={setPick} load={actions.visit.slots} idPrefix={`pm-${c.key}`} />
          {moveError ? (
            <p role="alert" className="text-sm font-medium text-red-text">
              {moveError}
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busy || pick.slot === null} onClick={() => void move()} className={primary}>
              {busy ? say(words, "today.act.working") : say(words, "visits.act.move")}
            </button>
            <button type="button" disabled={busy} onClick={() => setMoving(false)} className={quiet}>
              {say(words, "today.act.cancel")}
            </button>
          </div>
        </div>
      ) : null}
      {may && !moving ? (
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => void decide(() => actions.visit!.confirm(c.id))} className={`${primary} max-md:grow`}>
            {say(words, "today.act.vconfirm")}
          </button>
          <button
            type="button"
            onClick={() => {
              setPick({ date: indiaDayOf(v.startsAt), slot: null });
              setMoveError(null);
              setMoving(true);
            }}
            className={secondary}
          >
            {say(words, "today.act.vchange")}
          </button>
          <button type="button" onClick={() => void decide(() => actions.visit!.cancel(c.id, ""))} className={quiet}>
            {say(words, "today.act.vcancel")}
          </button>
        </div>
      ) : null}
    </article>
  );
}

function Toast({ words }: { words: TodayWords }) {
  const { toast } = useNeeds();
  void words;
  return (
    <div role="status" aria-live="polite" className="pointer-events-none fixed inset-x-4 bottom-[calc(9rem+env(safe-area-inset-bottom))] z-50 flex justify-center md:inset-x-auto md:bottom-6 md:right-6">
      {toast ? (
        <p key={toast.id} className="pointer-events-auto max-w-md rounded-xl border border-line bg-charcoal px-4 py-3 text-base font-medium text-on-charcoal shadow-[var(--v2-shadow-pop)]">
          {toast.text}
        </p>
      ) : null}
    </div>
  );
}

/**
 * "Needs you" (job AU): the count, then one card per thing that waits. A WhatsApp message held for approval shows its exact words, the language it goes out in and why it waits, with Approve and send,
 * Edit and Not now; a request for a call has Approve call and Offer a store visit (which declines the call and queues a message offering a visit in the outbox); a visit Agent OWL proposed has Confirm, Change time and Cancel (nothing is sent to the customer by them); the three older kinds are cards that open the page that decides. A decision takes its card off the list at once and
 * a toast says what really happened ("Sent", "Approved, it goes out at 9:00", "Not sent: ..."); a refusal puts the card back with the reason. The buttons shown follow the role (a message: Owner and Admin;
 * a call: the Owner; a visit Agent OWL proposed: Owner, Admin and Sales); the API checks again. On a phone only the two newest cards show; on a desktop each thing is one row and the three newest show (so the assistant's command bar is in view under them); each with "See all". Nothing here sends a thing: the outbox does, after re-checking every rule.
 */
/** Is the address asking for the waiting visits only (`#visits-waiting`, from the visits job's "Review")? */
const visitsHash = (): boolean => window.location.hash === `#${VISITS_HASH}`;
const onHash = (f: () => void) => {
  window.addEventListener("hashchange", f);
  return () => window.removeEventListener("hashchange", f);
};
const showEverything = () => {
  window.history.replaceState(window.history.state, "", window.location.pathname + window.location.search);
  window.dispatchEvent(new Event("hashchange"));
};

/**
 * Every thing that waits is ONE compact row, on a phone as on a desktop (owner, 1 Nov): badge, "Name asked for a call · price and visit", the quick buttons; "Details" (or the words) opens the whole card in its place. `compact={false}` draws the full
 * cards at once (the tests of the cards use it). At most three rows show, then "See all".
 */
export function NeedsYou({ words, role, actions, now, lang = "en", compact = true, design = false }: { words: TodayWords; role: Role; actions: TodayActions | null; now: number; lang?: string; compact?: boolean; /** The design system v6 (DESIGN_V6): rows with an icon square, as in the approved mock. */ design?: boolean }) {
  const { cards, total, extra } = useNeeds();
  const [all, setAll] = React.useState(false);
  const asksVisits = React.useSyncExternalStore(onHash, visitsHash, () => false);
  const section = React.useRef<HTMLElement>(null);
  React.useEffect(() => {
    if (asksVisits) section.current?.scrollIntoView?.({ block: "start" }); // (the list may arrive after the page: the browser's own jump found nothing then)
  }, [asksVisits]);
  const fold = design && cards !== null ? foldQuotes(cards) : null;
  const ctx: Ctx = { words, now, role, actions, lang, compact, design, folds: fold ? fold.href : null };
  const draw = (c: NeedsCard, cx: Ctx) => (c.type === "item" ? <ClassicCard c={c} item={c.item} ctx={cx} /> : c.type === "outbox" ? <OutboxCard c={c} ctx={cx} /> : c.type === "visit" ? <VisitProposalCard c={c} ctx={cx} /> : c.type === "person" ? <PersonCard c={c} ctx={cx} /> : c.type === "promise" ? <PromiseCard c={c} ctx={cx} /> : c.type === "ask_first" ? <AskFirstCard c={c} ctx={cx} /> : <CallCard c={c} ctx={cx} />);
  // the photo links of a catalogue send run out after ten minutes: while a card shows photos, the page reads its data again before they do
  const hasPhotos = cards?.some((c) => c.type === "outbox" && (c.message?.media.length ?? 0) > 0) === true;
  // a list that cannot be read: no section (owner's review, 5 Nov: Today never says "Not available yet"; the count in the menu stays the API's)
  if (cards === null) return null;
  // the design system v6: a quote that the reply below already carries is one row, not two (every number once); the badge counts the rows that are drawn
  const every = fold ? cards.filter((c) => !fold.hide.has(c.key)) : cards;
  // "Review" of the visits job: only the waiting visits, all of them; when the last one is settled the whole list is back
  const visits = asksVisits ? every.filter(isVisitCard) : [];
  const only = visits.length > 0;
  const list = only ? visits : every;
  // the number is the menu's number (owner, 17 Nov: the badge in the menu equals the Needs-you count): a quote the reply below already carries is one ROW, but it still waits, so it stays in the count
  const shownTotal = only ? visits.length : total;
  return (
    <FreshPhotos seconds={hasPhotos ? 600 : null}>
    <section ref={section} id="needs-you" aria-labelledby="needs-you-heading" {...(design ? { "data-needs-design": "" } : {})} className={`flex min-w-0 scroll-mt-24 flex-col gap-3${design ? ` ${cardBox}` : ""}`}>
      <div className="flex items-center gap-2.5">
        <h2 id="needs-you-heading" className={design ? "m-0 font-display text-[17px] font-extrabold leading-snug" : "font-display text-xl font-semibold md:text-2xl"}>
          <span id={VISITS_HASH} className="scroll-mt-24" />
          {say(words, only ? "today.needs.visits" : "today.needsYou")}
        </h2>
        {shownTotal !== null ? (
          <span data-count={shownTotal} className={`inline-flex h-7 min-w-7 items-center justify-center rounded-md px-2 text-sm font-bold ${shownTotal === 0 ? "bg-surface-2 text-muted" : "bg-brand text-on-brand"}`}>
            <span aria-hidden="true">{shownTotal}</span>
            <span className="sr-only">{say(words, "today.needs.count", { n: shownTotal })}</span>
          </span>
        ) : null}
        {/* "See all (10)" whenever more rows wait than the three shown (owner, 5 Nov); its number is the badge's, the count of THINGS (a "11 more prospects" row is 11) */}
        {only ? (
          <button type="button" data-needs="show-everything" onClick={showEverything} className={`${quietButton} ml-auto`}>
            {say(words, "cr.range.clear")}
          </button>
        ) : shownTotal !== null && list.length > 3 ? (
          <button type="button" data-needs="see-all" aria-expanded={all} aria-controls="needs-you-list" onClick={() => setAll((v) => !v)} className={`${quietButton} ml-auto`}>
            {all ? say(words, "today.seeless") : say(words, "today.seeall.plain")}
          </button>
        ) : null}
      </div>
      {list.length === 0 && extra === 0 ? (
        <p data-empty="needs" className="flex items-center gap-2 text-sm font-medium text-muted">
          <Check className="size-4 shrink-0 text-green-text" aria-hidden="true" />
          {say(words, "today.empty")}
        </p>
      ) : (
        <>
          <ul id="needs-you-list" className={compact ? (design ? "flex flex-col divide-y divide-line [&_article]:rounded-none [&_article]:border-0" : "flex flex-col divide-y divide-line overflow-hidden rounded-xl border border-line bg-surface [&_article]:rounded-none [&_article]:border-0") : "flex flex-col gap-2.5"}>
            {list.map((c, i) => (
              <li key={c.key} className={!all && !only && i >= 3 ? (design && i < 6 ? "hidden max-md:list-item" : "hidden") : ""}>
                {draw(c, ctx)}
              </li>
            ))}
          </ul>
          {extra > 0 && !only && (all || list.length <= 3) ? <p className="text-sm text-muted">{say(words, "today.needs.more", { shown: (shownTotal ?? 0) - extra, total: shownTotal ?? 0 })}</p> : null}
        </>
      )}
      <Toast words={words} />
    </section>
    </FreshPhotos>
  );
}

/** A title that starts with "a caller" or "a customer" starts with a capital; a real name is never touched. */
export const titled = (text: string): string => text.replace(/^a (?=caller\b|customer\b)/, "A ");

export { customerName } from "./customer-name";
