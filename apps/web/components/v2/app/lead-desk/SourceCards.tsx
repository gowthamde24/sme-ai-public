"use client";

import type { MetaReturn } from "@/lib/lead-desk/meta-return";
import { refText } from "@/lib/sources/codes";
import * as React from "react";
import { Globe, Mail, Megaphone, MessageCircle, MessageSquare, PhoneMissed, Search, ShoppingBag, Table2, Upload, type LucideIcon } from "lucide-react";

import type { PullResult } from "@/lib/lead-desk/sources/types";
import type { Card, CardAction, CardKind, ConnectInfo, Done, EmailAddress, MetaFetched, MetaOutcome, MetaPage, SourceError, TestResult, WebsiteSnippet } from "@/lib/sources/types";
import { SecretInput } from "@/components/v2/app/ds/secret-input";

import { alertBox, btnMain, btnQuiet, fieldHelp, fieldInput, fieldLabel, okBox, warnBox } from "../ui";
import { makeT, type Words } from "../words";
import { makeCardsPost, type CardsPost } from "./cards-post";
import { ConsentTick } from "./ConsentTick";
import { CopyBox } from "./CopyBox";
import { PortalsList } from "./PortalsList";

/** A bare line icon in the category colour of what the source is (design system: no tile, no circle): ads and the web find customers, calls are blue, chats are green. */
const SOURCE_ICON: Record<CardKind, { Icon: LucideIcon; k: "call" | "chat" | "find" | "offer" }> = {
  meta: { Icon: Megaphone, k: "find" },
  indiamart: { Icon: ShoppingBag, k: "offer" },
  email_forward: { Icon: Mail, k: "find" },
  website: { Icon: Globe, k: "find" },
  files: { Icon: Upload, k: "find" },
  whatsapp: { Icon: MessageCircle, k: "chat" },
  missed_calls: { Icon: PhoneMissed, k: "call" },
  click_to_whatsapp: { Icon: MessageSquare, k: "chat" },
  google_ads: { Icon: Search, k: "find" },
  sheets: { Icon: Table2, k: "find" },
};

/**
 * Lead sources as big simple cards (job context-and-easy-sources part B): each kind of source is ONE card with a live status ("Connected · 12 leads this week") and ONE clear action: Continue with Facebook and pick the Page; paste the IndiaMART key (shown back only as a hint);
 * copy the address to forward JustDial / Sulekha mails to, with a short Gmail guide; copy a snippet or form link for the website; add a file (the existing import); WhatsApp and missed calls say what they do. A card that has a problem says so in plain words with one tap to fix it:
 * never silent. The card's own sentences come from the API as they are; the titles, buttons and answers are this app's words. Calls go to this app's own route (`endpoint`), never the API.
 */
export function SourceCards({ words, initial, endpoint, base, metaReturn, openCard = null, post: given, consentTick = false, metaConnect = "on", metaResult = null, syncSheets, inPanel = false }: { /** the cards sit in the Connectors side panel (one column, whatever the screen: the breakpoints below read the SCREEN, and the panel is only 560px wide) */ inPanel?: boolean; /** META_CONNECT_SCREENS: off = the Facebook card has no Connect (nothing behind it yet) */ metaConnect?: "off" | "mock" | "on"; /** how the way back from Facebook ended (`?meta=`), when it did not just connect */ metaResult?: MetaReturn | null; /** JOBS: Connect (Facebook, the website form) waits for the round consent tick and sends `consentConfirmed`. */ consentTick?: boolean; words?: Words; initial: Card[]; endpoint: string; base: string; metaReturn: boolean; /** a card to open at once (the assistant's "connect my IndiaMART": `?card=indiamart`) */ openCard?: CardKind | null; post?: CardsPost; /** Sync now for the linked sheets (Owner, Admin); absent = the card only links to the Add leads page */ syncSheets?: SyncSheets }) {
  const t = makeT(words);
  const post = React.useMemo(() => given ?? makeCardsPost(endpoint), [given, endpoint]);
  const [cards, setCards] = React.useState(initial);
  const [open, setOpen] = React.useState<CardKind | null>(metaReturn ? "meta" : openCard);
  const refresh = async () => {
    const r = (await post({ op: "cards" })) as Done<Card[]>;
    if (r.ok) setCards(r.data);
  };
  // the one orange button of the grid is the first card that can still be connected; every other action is outlined (CSS, ds.css)
  const first = cards.findIndex((c) => c.available && c.state !== "connected");
  // two groups (owner-approved picture, 3 Dec 2026): the places that bring leads in now, then the ones to add. A card that is switched off, coming soon or not connected is in the second group, in a compact form.
  const live = (c: Card) => c.available && (c.status === "connected" || c.status === "needs_attention");
  // ONE list, so a card that gets connected moves to the first group WITHOUT being rebuilt (the address a card shows once must not vanish when its state changes)
  const rows: ({ head: "now" | "add" } | { card: Card })[] = [
    ...(cards.some(live) ? [{ head: "now" as const }] : []),
    ...cards.filter(live).map((card) => ({ card })),
    ...(cards.some((c) => !live(c)) ? [{ head: "add" as const }] : []),
    ...cards.filter((c) => !live(c)).map((card) => ({ card })),
  ];
  return (
    <section className="mt-5 flex flex-col gap-3" aria-labelledby="cards-h" data-part="source-cards">
      {/* one heading on the page (owner, 17 Nov: "Lead sources" and "Where your leads come from" said the same twice): the page's title and sub line carry it, this one is for screen readers */}
      <h2 id="cards-h" className="sr-only">{t("sc.title")}</h2>
      <ul className={inPanel ? "grid grid-cols-1 gap-3.5" : "grid grid-cols-1 gap-3.5 md:grid-cols-2 xl:grid-cols-3"} data-part="source-grid">
        {rows.map((row) => {
          if ("head" in row)
            return (
              <li key={`head-${row.head}`} data-group={row.head} className="col-span-full m-0 mt-2 list-none text-xs font-bold uppercase tracking-wide text-muted">
                {t(row.head === "now" ? "sc.group.now" : "sc.group.add")}
              </li>
            );
          const raw = row.card;
          // with the Connect screens off there is nothing behind Facebook's button: the card says it is not switched on (one already connected still shows its state)
          const metaOff = raw.kind === "meta" && metaConnect === "off";
          const c = metaOff && raw.status !== "connected" ? { ...raw, available: false } : raw;
          const { Icon, k } = SOURCE_ICON[c.kind];
          const connected = c.available && (c.status === "connected" || c.status === "needs_attention");
          const consent = c.kind === "meta" || c.kind === "google_ads" || c.kind === "website";
          return (
            <li key={c.kind} className="flex h-full min-w-0 flex-col items-start gap-2 rounded-xl border border-line bg-surface p-[18px] text-left" data-card={c.kind} data-cstate={c.status} data-first={cards.indexOf(raw) === first ? "1" : undefined}>
              <div className="flex w-full min-w-0 items-center gap-3">
                <Icon aria-hidden="true" data-k={k} className="size-6 shrink-0" strokeWidth={1.8} />
                <h4 className="m-0 min-w-0 text-[17px] font-semibold leading-snug text-ink">{t(`sc.${c.kind}` as "sc.meta")}</h4>
              </div>
              <p className="m-0 text-[15px] leading-snug text-muted">{t(`sc.${c.kind}.what` as "sc.meta.what")}</p>
              {/* ONE status line, one dot (never two lines that can disagree): Facebook's is worked out with what a press found, the others from the card's own state */}
              {connected && c.kind === "meta" && c.status === "connected" && !metaOff ? <MetaStatus card={c} t={t} post={post} base={base} onChanged={refresh} /> : connected && c.kind !== "files" ? <StatusLine card={c} t={t} /> : connected ? null : c.detail ? <p className="m-0 text-sm text-ink">{refText(words, c.codes?.detail, c.detail)}</p> : null}
              {c.problem ? <p className={warnBox} role="alert">{refText(words, c.codes?.problemMessage, c.problem.message)}</p> : null}
              {c.kind === "meta" && !metaOff && metaResult ? <p className={warnBox} role="alert" data-part="meta-return">{t(`sc.meta.ret.${metaResult}` as "sc.meta.ret.error")}</p> : null}
              {consent ? <ConsentNote kind={c.kind as "meta" | "google_ads" | "website"} t={t} recopy={c.kind === "website" && connected} compact={!connected} /> : null}
              {!c.available ? (
                <p className="m-0 text-sm text-muted" data-part="card-off">{t("sc.unavailable")}</p>
              ) : metaOff ? null : (
                <CardBody card={c} t={t} words={words} post={post} base={base} syncSheets={syncSheets} consentTick={consentTick} open={open === c.kind} onOpen={(o) => setOpen(o ? c.kind : null)} onChanged={refresh} />
              )}
              {/* a workspace taken off the Meta list keeps no other Facebook button, but what it still holds it can give up (review A2, 1 Dec 2026): only when the API says so */}
              {c.kind === "meta" && c.canDisconnect && (!c.available || metaOff) ? <MetaDisconnect t={t} post={post} onChanged={refresh} /> : null}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/** The ONE status line of a connected card (not Facebook): working with the last lead and the week's number, or "Connected. No leads yet.", or the state that needs the owner. */
function StatusLine({ card, t }: { card: Card; t: T }) {
  const tone = card.state === "needs_attention" ? "bg-brand" : card.state === "paused" ? "bg-muted" : "bg-green-text";
  const text = card.state === "needs_attention" ? t("sc.state.needs_attention") : card.state === "paused" ? t("sc.state.paused") : card.lastReceivedAt ? `${t("sc.status.working")} · ${lastLead(t, card)}` : t("sc.status.none");
  return (
    <p className="m-0 flex items-center gap-2 text-[15px] font-semibold text-ink" data-part="card-state" data-state={card.state}>
      <span aria-hidden="true" className={`size-2.5 shrink-0 rounded-full ${tone}`} />
      <span>{text}</span>
    </p>
  );
}

/** The consent rule in one plain sentence, with the long explanation behind "How to set up the form" (owner, 3 Dec 2026: the paragraph was too heavy). */
function ConsentNote({ kind, t, recopy, compact }: { kind: "meta" | "google_ads" | "website"; t: T; recopy: boolean; /** a card that is not connected yet: only the fold (the sentence sits inside it), so the row stays short */ compact: boolean }) {
  return (
    <div className="w-full" data-part={kind === "website" ? "website-consent" : "ad-consent"}>
      {compact ? null : <p className={`${fieldHelp} m-0`}>{t(`sc.${kind}.consent.short` as "sc.meta")}</p>}
      <details className="mt-1" data-part="card-howto">
        <summary className="cursor-pointer text-sm font-semibold text-brand-text">{t("sc.howto")}</summary>
        {compact ? <p className={`${fieldHelp} mt-2`}>{t(`sc.${kind}.consent.short` as "sc.meta")}</p> : null}
        <p className={`${fieldHelp} mt-2`}>{t(`sc.${kind}.consent` as "sc.meta")}</p>
        {recopy ? <p className={fieldHelp} data-part="website-recopy">{t("sc.website.recopy")}</p> : null}
      </details>
    </div>
  );
}

type T = ReturnType<typeof makeT>;
const sentence = (t: T, e: SourceError) => t(`sc.err.${e}` as "sc.err.down");

/** What a test says: the closed results of the IndiaMART check and the e-mail parser in this app's own words; any other test says what the API says. */
function testSaid(d: TestResult, t: T): string {
  if (d.result === "key_valid") return t("sc.test.keyok");
  if (d.result === "rate_limited") return t("sc.test.slow");
  if (d.result === "lead_created" && d.portal) return t("sc.test.portal", { portal: d.portal });
  return d.message || t("sc.test.done");
}

export type SyncSheets = () => Promise<{ ok: true; data: { synced: number } } | { ok: false; error: string }>;

/** The Google Sheet card: "Link a sheet" before there is one; after it "Sync now" (when the person may) and "Manage" (the Add leads page, where each sheet shows what the last pass did). Sync now waits 30 s after a press, as the server does. */
function SheetsActions({ connected, base, t, sync }: { connected: boolean; base: string; t: T; sync?: SyncSheets }) {
  const [state, setState] = React.useState<"idle" | "reading" | "started" | "soon" | "failed">("idle");
  const [cool, setCool] = React.useState(false);
  const href = `${base}/import?source=sheet`;
  const press = async () => {
    setState("reading");
    const out = await sync?.().catch(() => ({ ok: false as const, error: "down" }));
    if (out?.ok) {
      setState("started");
      setCool(true);
      window.setTimeout(() => setCool(false), 30_000);
    } else setState(out && out.error === "sync_too_soon" ? "soon" : "failed");
  };
  return (
    <div className="flex flex-col gap-2" data-part="sheets-actions">
      <div className="flex flex-wrap items-center gap-2">
        {connected && sync ? (
          <button type="button" data-part="sheets-sync" className={btnMain} disabled={state === "reading" || cool} onClick={() => void press()}>
            {t("sc.sheets.sync")}
          </button>
        ) : null}
        <a href={href} className={`${connected ? btnQuiet : btnMain} self-start`}>{connected ? t("sc.sheets.lists") : t("sc.act.sheets_link")}</a>
      </div>
      {state === "reading" ? <p role="status" className="m-0 text-sm text-ink">{t("sc.sheets.reading")}</p> : null}
      {state === "started" ? (
        <p role="status" className="m-0 text-sm text-ink">
          {t("sc.sheets.started")} <a href={href} className="font-semibold text-brand-text underline">{t("sc.sheets.result")}</a>
        </p>
      ) : null}
      {state === "soon" ? <p role="status" className="m-0 text-sm text-muted">{t("sc.sheets.soon")}</p> : null}
      {state === "failed" ? <p role="alert" className="m-0 text-sm font-semibold text-amber-text">{t("sc.sheets.failed")}</p> : null}
    </div>
  );
}

function CardBody({ card, t, words, post, base, open, onOpen, onChanged, consentTick, syncSheets }: { syncSheets?: SyncSheets; consentTick: boolean; card: Card; t: T; words?: Words; post: CardsPost; base: string; open: boolean; onOpen: (o: boolean) => void; onChanged: () => Promise<void> }) {
  const action: CardAction = card.problem?.fix && card.problem.fix !== "none" ? card.problem.fix : card.action;
  const label = card.status === "connected" ? t("sc.manage") : card.status === "needs_attention" ? t("sc.fix") : t(`sc.act.${action}` as "sc.act.oauth");
  // the e-mail parser (slice 5) is shown the once-only way when the API gives it a Test; the older card (the address read any time) stays until then
  if (card.kind === "missed_calls" || card.kind === "google_ads" || (card.kind === "email_forward" && card.testLabel !== null)) return <AddressCard card={card} t={t} words={words} post={post} onChanged={onChanged} consentTick={consentTick} />;
  // Instagram and Facebook ads that open WhatsApp: nothing to connect here, test or disconnect: it is on when the business's WhatsApp is connected, else the way to connect it
  // "Connect WhatsApp" opens the WhatsApp setup (/integrations/whatsapp; with CONNECT_V2_SCREENS it opens Connect your tools with the WhatsApp panel). Was "Open Integrations" to /integrations, which with CONNECT_V2_SCREENS only sent the person back to this list (walkthrough 16 Dec 2026)
  if (card.kind === "click_to_whatsapp") return card.state === "off" ? <a href={`${base}/integrations/whatsapp`} className={`${btnMain} self-start`}>{t("sc.act.open")}</a> : <More t={t}><CostBox card={card} t={t} post={post} onChanged={onChanged} /></More>;
  if (card.kind === "files") return <a href={`${base}/import?source=file`} className={`${btnMain} self-start`}>{t("sc.act.upload")}</a>;
  // the Google Sheet card: the API calls its action "upload" like the file card, which has no panel to open here (an EMPTY grey box showed, owner's test 2 Dec 2026). A sheet is linked on the import page, opened at the "Google Sheet" source.
  if (card.kind === "sheets") return <SheetsActions connected={card.status === "connected"} base={base} t={t} sync={syncSheets} />;
  if (card.kind === "whatsapp") return card.status === "connected" ? null : <a href={`${base}/integrations/whatsapp`} className={`${btnMain} self-start`}>{t("sc.act.open")}</a>;
  if (action === "resume") return <ResumeButton card={card.kind} label={t("sc.act.resume")} t={t} post={post} onChanged={onChanged} />;
  if (action === "none" || action === "open") return <More t={t}><Tools card={card} t={t} words={words} post={post} onChanged={onChanged} /><CostBox card={card} t={t} post={post} onChanged={onChanged} /></More>;
  return (
    <div className="flex flex-col gap-3">
      <div><button type="button" className={card.status === "connected" ? btnQuiet : btnMain} aria-expanded={open} onClick={() => onOpen(!open)}>{label}</button></div>
      {open ? <Panel card={card} action={action} t={t} words={words} post={post} onChanged={onChanged} consentTick={consentTick} /> : null}
      {card.kind === "indiamart" && (card.state === "connected" || card.state === "waiting") ? <PullNow t={t} post={post} onChanged={onChanged} /> : null}
      <More t={t}>
        <Tools card={card} t={t} words={words} post={post} onChanged={onChanged} />
        <CostBox card={card} t={t} post={post} onChanged={onChanged} />
      </More>
    </div>
  );
}

/** The card's second-line parts (test, disconnect, what a lead costs) sit behind one quiet line, so a card shows ONE action and the rest is a tap away. */
function More({ t, children }: { t: T; children: React.ReactNode }) {
  return (
    <details className="w-full" data-part="card-more">
      <summary className="cursor-pointer text-sm text-muted underline underline-offset-4">{t("sc.card.more")}</summary>
      <div className="mt-3 flex flex-col gap-3">{children}</div>
    </details>
  );
}

/** "Last lead 2 h ago" · "3 this week", or the honest "No lead yet" for a card that is connected and has had nothing. */
function lastLead(t: T, c: Card): string {
  if (!c.lastReceivedAt) return t("sc.never");
  const mins = Math.max(0, Math.round((Date.now() - new Date(c.lastReceivedAt).getTime()) / 60000));
  const when = mins < 2 ? t("sc.last.now") : mins < 60 ? t("sc.last.min", { n: mins }) : mins < 2880 ? t("sc.last.hour", { n: Math.round(mins / 60) }) : t("sc.last.day", { n: Math.round(mins / 1440) });
  return c.received7d > 0 ? `${when} · ${t("sc.week", { n: c.received7d })}` : when;
}

/** The tick's sentence for a source whose people did not fill in OUR form: what is true for them (a missed call: they rang the number themselves). A source not listed says the form sentence. */
const TICK_SENTENCE: Readonly<Record<string, string>> = { google_ads: "jobs.trust.consent.google_ads", missed_calls: "jobs.trust.consent.missed_calls", email_forward: "jobs.trust.consent.email_forward", indiamart: "jobs.trust.consent.indiamart" };
/** The word to type in Google's "Key" box: Google asks for one with every webhook, we do not use it (any word is accepted: the secret address protects the door). */
const GOOGLE_KEY = "lead-key";

/** Google Ads lead forms, for somebody who has never done it: six short numbered steps, the key word ready to copy, and the box the form needs (form_templates.json `google_ads`). */
function GoogleSteps({ t, words }: { t: T; words?: Words }) {
  return (
    <div className="flex flex-col gap-3" data-part="google-steps">
      <ol className="m-0 list-decimal pl-5 text-sm text-muted [&>li]:mb-1">
        {[1, 2, 3, 4, 5, 6].map((n) => <li key={n}>{t(`sc.ga.step${n}` as "sc.ga.step1")}</li>)}
      </ol>
      <CopyBox words={words ?? {}} id="sc-ga-key" label={t("sc.ga.key")} value={GOOGLE_KEY} />
    </div>
  );
}

/**
 * Missed calls and Google Ads (Track D): off -> one button makes the address; the address is shown ONCE, with Copy and the three steps, because the API keeps only a hash of it (it is never in the cards). Connected -> Test, Disconnect and "Make a new address" (asks once: the old one stops at once, and the new one is shown once too). The address is only ever in this component's state, never stored or logged.
 */
function AddressCard({ card, t, words, post, onChanged, consentTick = false }: { consentTick?: boolean; card: Card; t: T; words?: Words; post: CardsPost; onChanged: () => Promise<void> }) {
  const [agreed, setAgreed] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [asking, setAsking] = React.useState(false);
  const [shown, setShown] = React.useState<ConnectInfo | null>(null);
  const [error, setError] = React.useState<SourceError | null>(null);
  const go = async (op: "connect" | "rotate") => {
    setBusy(true);
    setError(null);
    // with JOBS on the API refuses a connect without the tick (422 consent_required): this card forgot it once (27 Dec 2026: Google Ads, missed calls and the portals' e-mail could not be turned on)
    const r = (await post(op === "connect" && consentTick ? { op, card: card.kind, consentConfirmed: true } : { op, card: card.kind })) as Done<ConnectInfo | null>;
    if (r.ok) {
      setShown(r.data);
      setAsking(false);
      await onChanged();
    } else setError(r.error);
    setBusy(false);
  };
  const off = card.state === "off";
  return (
    <div className="flex flex-col gap-3" data-part="address-card">
      {shown ? (
        <div className="flex flex-col gap-3 rounded-xl border border-edge bg-surface-2 p-4" data-panel={card.kind}>
          {shown.fields.map((f, i) => <CopyBox key={f.label} words={words ?? {}} id={`sc-addr-${card.kind}-${i}`} label={f.label} value={f.value} />)}
          {card.kind === "google_ads" ? null : <ol className="list-decimal pl-5 text-sm text-muted">{shown.steps.map((x) => <li key={x}>{x}</li>)}</ol>}
          <p className={fieldHelp}>{t("sc.addr.once")}</p>
          <div><button type="button" className={btnMain} onClick={() => setShown(null)}>{t("sc.addr.done")}</button></div>
        </div>
      ) : null}
      {card.kind === "google_ads" && (off || shown) ? <GoogleSteps t={t} words={words} /> : null}
      {off && consentTick ? <ConsentTick words={words} id={`sc-consent-${card.kind}`} checked={agreed} onChange={setAgreed} sentence={TICK_SENTENCE[card.kind] ?? "jobs.trust.consent"} /> : null}
      {off ? (
        <div><button type="button" className={btnMain} disabled={busy || (consentTick && !agreed)} onClick={() => void go("connect")}>{t("sc.addr.turnon")}</button></div>
      ) : asking ? (
        <div className="flex flex-col gap-2 rounded-xl bg-surface-2 p-3" role="group" aria-label={t("sc.addr.new")}>
          <p className="text-sm text-ink">{t("sc.web.rotate.ask")}</p>
          <div className="flex gap-2">
            <button type="button" className={btnMain} disabled={busy} onClick={() => void go("rotate")}>{t("sc.web.rotate.yes")}</button>
            <button type="button" className={btnQuiet} disabled={busy} onClick={() => setAsking(false)}>{t("sc.disconnect.no")}</button>
          </div>
        </div>
      ) : shown ? null : (
        <div><button type="button" className={btnQuiet} disabled={busy} onClick={() => setAsking(true)}>{t("sc.addr.new")}</button></div>
      )}
      {error ? <p className={alertBox} role="alert">{sentence(t, error)}</p> : null}
      {card.kind === "email_forward" ? (
        <details data-part="portals-fold">
          <summary className="cursor-pointer text-sm font-semibold text-brand-text">{t("sc.portals.title")}</summary>
          <div className="mt-2">
            <PortalsList words={words} post={post} address={shown?.fields[0]?.value ?? null} hideTitle />
          </div>
        </details>
      ) : null}
      <Tools card={card} t={t} words={words} post={post} onChanged={onChanged} />
      <CostBox card={card} t={t} post={post} onChanged={onChanged} />
    </div>
  );
}

/** "What one lead from here costs you (₹)": optional, in rupees; Reports turn it into the cost of a visit per source. Kept as paise; empty means nothing entered (nothing is sent). */
function CostBox({ card, t, post, onChanged }: { card: Card; t: T; post: CardsPost; onChanged: () => Promise<void> }) {
  const start = card.costPerLeadPaise === null ? "" : String(card.costPerLeadPaise / 100);
  const [value, setValue] = React.useState(start);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<SourceError | null>(null);
  const [done, setDone] = React.useState(false);
  if (!card.costSource || card.state === "off") return null;
  const rupees = value.trim() === "" ? null : Number(value.replace(",", "."));
  const valid = rupees !== null && Number.isFinite(rupees) && rupees >= 0 && rupees <= 100000;
  const id = `sc-cost-${card.kind}`;
  return (
    <div className="flex flex-col gap-1" data-part="cost-box">
      <label htmlFor={id} className={fieldLabel}>{t("sc.cost.label")}</label>
      <div className="flex flex-wrap items-center gap-2">
        <input id={id} inputMode="decimal" className={`${fieldInput} max-w-40`} value={value} onChange={(e) => { setValue(e.target.value); setDone(false); }} />
        <button type="button" className={btnQuiet} disabled={busy || !valid || (card.costPerLeadPaise !== null && Math.round((rupees ?? 0) * 100) === card.costPerLeadPaise)} onClick={() => void (async () => { setBusy(true); setError(null); setDone(false); const r = (await post({ op: "cost", source: card.costSource as string, paise: Math.round((rupees ?? 0) * 100) })) as Done<null>; if (r.ok) { setDone(true); await onChanged(); } else setError(r.error); setBusy(false); })()}>{t("sc.cost.save")}</button>
      </div>
      <p className={fieldHelp}>{t("sc.cost.help")}</p>
      {error ? <p className={alertBox} role="alert">{sentence(t, error)}</p> : null}
      {done ? <p className={okBox} role="status">{t("sc.cost.saved")}</p> : null}
    </div>
  );
}

/** Test and Disconnect, the same on every card: a test makes one marked lead (or checks the key or address) and says what happened in the API's words; Disconnect asks once and keeps every lead already received. */
function Tools({ card, t, words, post, onChanged }: { card: Card; t: T; words?: Words; post: CardsPost; onChanged: () => Promise<void> }) {
  const [busy, setBusy] = React.useState(false);
  const [asking, setAsking] = React.useState(false);
  const [error, setError] = React.useState<SourceError | null>(null);
  const [note, setNote] = React.useState<string | null>(null);
  if (!card.canTest && !card.canDisconnect) return null;
  return (
    <div className="flex flex-col gap-2" data-part="card-tools">
      <div className="flex flex-wrap items-center gap-3">
        {card.canTest ? (
          <button type="button" className={btnQuiet} disabled={busy} onClick={() => void (async () => { setBusy(true); setError(null); setNote(null); const r = (await post({ op: "test", card: card.kind })) as Done<TestResult>; if (r.ok) { const d = r.data; if (d.result === "key_rejected") setError("badkey"); else setNote(testSaid(d, t)); await onChanged(); } else setError(r.error); setBusy(false); })()}>{refText(words, card.codes?.testLabel, card.testLabel) ?? t("sc.test")}</button>
        ) : null}
        {card.canDisconnect && !asking ? <button type="button" className="text-sm text-muted underline underline-offset-2" onClick={() => setAsking(true)}>{t("sc.disconnect")}</button> : null}
      </div>
      {asking ? (
        <div className="flex flex-col gap-2 rounded-xl bg-surface-2 p-3" role="group" aria-label={t("sc.disconnect")}>
          <p className="text-sm text-ink">{t("sc.disconnect.ask")}</p>
          <div className="flex gap-2">
            <button type="button" className={btnMain} disabled={busy} onClick={() => void (async () => { setBusy(true); setError(null); const r = (await post({ op: "disconnect", card: card.kind })) as Done<null>; if (r.ok) { setAsking(false); await onChanged(); } else setError(r.error); setBusy(false); })()}>{t("sc.disconnect.yes")}</button>
            <button type="button" className={btnQuiet} disabled={busy} onClick={() => setAsking(false)}>{t("sc.disconnect.no")}</button>
          </div>
        </div>
      ) : null}
      {error ? <p className={alertBox} role="alert">{sentence(t, error)}</p> : null}
      {note ? <p className={okBox} role="status">{note}</p> : null}
    </div>
  );
}

/** "Disconnect" of a connected Facebook Page: asked once, saying what stays. */
function MetaDisconnect({ t, post, onChanged }: { t: T; post: CardsPost; onChanged: () => Promise<void> }) {
  const [busy, setBusy] = React.useState(false);
  const [asking, setAsking] = React.useState(false);
  const [error, setError] = React.useState<SourceError | null>(null);
  const go = async () => {
    setBusy(true);
    setError(null);
    const r = (await post({ op: "meta_disconnect" })) as Done<null>;
    if (r.ok) {
      setAsking(false);
      await onChanged();
    } else setError(r.error);
    setBusy(false);
  };
  return (
    <div className="flex flex-col gap-2" data-part="meta-disconnect">
      {asking ? (
        <div className="flex flex-col gap-2" role="group" aria-label={t("sc.disconnect")}>
          <p className="m-0 text-sm text-ink">{t("sc.meta.disconnect.ask")}</p>
          <div className="flex gap-2">
            <button type="button" className={btnMain} disabled={busy} onClick={() => void go()}>{t("sc.disconnect")}</button>
            <button type="button" className={btnQuiet} disabled={busy} onClick={() => setAsking(false)}>{t("sc.disconnect.no")}</button>
          </div>
        </div>
      ) : (
        <button type="button" className="self-start text-sm text-muted underline underline-offset-2" onClick={() => setAsking(true)}>{t("sc.disconnect")}</button>
      )}
      {error ? <p className={alertBox} role="alert">{sentence(t, error)}</p> : null}
    </div>
  );
}

function ResumeButton({ card, label, t, post, onChanged }: { card: CardKind; label: string; t: T; post: CardsPost; onChanged: () => Promise<void> }) {
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<SourceError | null>(null);
  return (
    <div className="flex flex-col gap-3">
      <div>
        <button type="button" className={btnMain} disabled={busy} onClick={() => void (async () => { setBusy(true); setError(null); const r = (await post({ op: "resume", card })) as Done<null>; if (r.ok) await onChanged(); else setError(r.error); setBusy(false); })()}>{label}</button>
      </div>
      {error ? <p className={alertBox} role="alert">{sentence(t, error)}</p> : null}
    </div>
  );
}

function Panel({ card, action, t, words, post, onChanged, consentTick }: { consentTick: boolean; card: Card; action: CardAction; t: T; words?: Words; post: CardsPost; onChanged: () => Promise<void> }) {
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<SourceError | null>(null);
  const [note, setNote] = React.useState<string | null>(null);
  const [key, setKey] = React.useState("");
  const [pages, setPages] = React.useState<MetaPage[] | null>(null);
  const [pagesFailed, setPagesFailed] = React.useState<SourceError | null>(null);
  const [email, setEmail] = React.useState<EmailAddress | null>(null);
  const [site, setSite] = React.useState<WebsiteSnippet | null>(null);
  const [asking, setAsking] = React.useState(false);
  const [agreed, setAgreed] = React.useState(false);
  const waits = consentTick && !agreed;
  const sure = consentTick ? ({ consentConfirmed: true } as const) : {};
  const run = async <R,>(body: Parameters<CardsPost>[0], then: (data: R) => void | Promise<void>) => {
    setBusy(true);
    setError(null);
    setNote(null);
    const r = (await post(body)) as Done<R>;
    if (r.ok) await then(r.data);
    else setError(r.error);
    setBusy(false);
  };
  // what each card shows when it opens: the Page list after Facebook, the address, the snippet
  React.useEffect(() => {
    let live = true;
    void (async () => {
      const body = card.kind === "meta" && card.status === "connected" ? { op: "meta_pages" as const } : card.kind === "email_forward" ? { op: "email" as const } : card.kind === "website" && card.state !== "off" ? { op: "website" as const } : null;
      if (!body) return;
      const r = (await post(body)) as Done<MetaPage[] & EmailAddress & WebsiteSnippet>;
      if (!live) return;
      if (!r.ok) {
        if (body.op === "meta_pages") setPagesFailed(r.error);
        return setError(r.error);
      }
      if (body.op === "meta_pages") setPages(r.data);
      else if (body.op === "email") setEmail(r.data);
      else setSite(r.data);
    })();
    return () => {
      live = false;
    };
  }, [card.kind, card.status, card.state, post]);

  const connected = card.status === "connected";
  // A card the API calls connected can still need a new sign-in (a Page waiting to be chosen with a sign-in that ran out, an empty or unreadable Page list). The panel then offers "Continue with Facebook" itself: the person must not
  // have to disconnect first (owner's test, 1 Dec 2026). The API takes a new sign-in from any state. Not offered where it would be refused again: no permission here, not switched on, or too many tries.
  const NO_RETRY: readonly (SourceError | null)[] = ["forbidden", "notavailable", "slow"];
  const again = card.kind === "meta" && connected && (error === "meta_signin" || (pagesFailed !== null && !NO_RETRY.includes(pagesFailed)) || (pages !== null && pages.length === 0));
  const connectFacebook = (
    <>
      <p className="text-sm text-muted">{t("sc.meta.how")}</p>
      {/* the words we recommend for the box on the shop's own form: they name a call and WhatsApp, in words the database counts as asking to be called */}
      <CopyBox words={words ?? {}} id="sc-meta-box" label={t("sc.meta.box.l")} value={t("sc.meta.box")} multiline />
      {consentTick ? <ConsentTick words={words} id="sc-consent-meta" checked={agreed} onChange={setAgreed} /> : null}
      <div>
        <button type="button" className={btnMain} disabled={busy || waits} onClick={() => void run<string>({ op: "meta_connect", ...sure }, (url) => window.location.assign(url))}>{t("sc.meta.go")}</button>
      </div>
    </>
  );
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-edge bg-surface-2 p-4" data-panel={card.kind}>
      {action === "oauth" && !connected ? connectFacebook : null}
      {card.kind === "meta" && connected && pagesFailed === null ? (
        <>
          {pages !== null && pages.length === 0 ? null : <p className="text-sm text-muted">{t("sc.meta.pick")}</p>}
          {pages !== null && pages.length === 0 ? <p className={warnBox} role="alert" data-part="meta-nopage">{t("sc.meta.nopage")}</p> : null}
          <ul className="flex flex-col gap-2">
            {(pages ?? []).map((p) => (
              <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span>{p.name}{p.selected ? ` · ${t("sc.meta.chosen")}` : ""}</span>
                {!p.selected ? <button type="button" className={btnQuiet} disabled={busy} onClick={() => void run({ op: "meta_select", pageId: p.id }, async () => { setPages((x) => (x ?? []).map((y) => ({ ...y, selected: y.id === p.id }))); await onChanged(); })}>{t("sc.meta.use")}</button> : null}
              </li>
            ))}
          </ul>
        </>
      ) : null}
      {card.kind === "meta" && connected && !card.canDisconnect ? <MetaDisconnect t={t} post={post} onChanged={onChanged} /> : null}
      {action === "paste_key" ? (
        <>
          <ol className="list-decimal pl-5 text-sm text-muted">
            {[1, 2, 3].map((n) => <li key={n}>{t(`sc.im.step${n}` as "sc.im.step1")}</li>)}
          </ol>
          <div>
            <label htmlFor="sc-key" className={fieldLabel}>{t("sc.im.key")}</label>
            <SecretInput id="sc-key" value={key} onChange={(e) => setKey(e.target.value)} className={fieldInput} />
            <p className={fieldHelp}>{t("sc.im.hint")}</p>
          </div>
          {consentTick ? <ConsentTick words={words} id="sc-consent-indiamart" checked={agreed} onChange={setAgreed} sentence="jobs.trust.consent.indiamart" /> : null}
          <div className="flex flex-wrap gap-2">
            <button type="button" className={`${btnMain} w-full`} disabled={busy || waits || key.trim().length < 4} onClick={() => void run<{ status: string; hint: string }>({ op: "indiamart_key", key, ...sure }, async (d) => { setKey(""); setNote(d.status !== "connected" ? t("sc.err.badkey") : d.hint ? t("sc.im.saved", { hint: d.hint }) : t("sc.im.saved.plain")); await onChanged(); })}>{t("sc.im.save")}</button>
          </div>
        </>
      ) : null}
      {action === "copy_address" ? (
        <>
          <p className="text-sm text-muted">{t("sc.mail.how")}</p>
          {email ? (
            <>
              <CopyBox words={words ?? {}} id="sc-address" label={t("sc.mail.address")} value={email.address} />
              {email.confirmation ? <CopyBox words={words ?? {}} id="sc-code" label={t("sc.mail.code")} value={email.confirmation.code} /> : null}
              <ol className="list-decimal pl-5 text-sm text-muted">{email.guide.map((g) => <li key={g.step}>{g.text}</li>)}</ol>
              <div><button type="button" className={btnQuiet} disabled={busy} onClick={() => void run<EmailAddress>({ op: "email", rotate: true }, (d) => { setEmail(d); setNote(t("sc.mail.rotated")); })}>{t("sc.mail.rotate")}</button></div>
            </>
          ) : null}
        </>
      ) : null}
      {action === "copy_snippet" ? (
        <>
          <p className="text-sm text-muted">{t("sc.web.how")}</p>
          {card.state === "off" && consentTick ? <ConsentTick words={words} id="sc-consent-website" checked={agreed} onChange={setAgreed} /> : null}
          {card.state === "off" ? (
            <div><button type="button" className={btnMain} disabled={busy || waits} onClick={() => void run({ op: "connect", card: card.kind, ...sure }, onChanged)}>{t("sc.web.connect")}</button></div>
          ) : null}
          {site && card.state !== "off" ? (
            <>
              <CopyBox words={words ?? {}} id="sc-snippet" label={t("sc.web.snippet")} value={site.snippet} multiline />
              {site.formLink ? <CopyBox words={words ?? {}} id="sc-form" label={t("sc.web.form")} value={site.formLink} /> : null}
              {site.webhookUrl ? <CopyBox words={words ?? {}} id="sc-webhook" label={t("sc.web.webhook")} value={site.webhookUrl} /> : null}
              {asking ? (
                <div className="flex flex-col gap-2 rounded-xl bg-surface p-3" role="group" aria-label={t("sc.web.rotate")}>
                  <p className="text-sm text-ink">{t("sc.web.rotate.ask")}</p>
                  <div className="flex gap-2">
                    <button type="button" className={btnMain} disabled={busy} onClick={() => void run({ op: "rotate", card: card.kind }, async () => { setAsking(false); setSite(null); setNote(t("sc.web.rotated")); const r = (await post({ op: "website" })) as Done<WebsiteSnippet>; if (r.ok) setSite(r.data); })}>{t("sc.web.rotate.yes")}</button>
                    <button type="button" className={btnQuiet} disabled={busy} onClick={() => setAsking(false)}>{t("sc.disconnect.no")}</button>
                  </div>
                </div>
              ) : (
                <div><button type="button" className={btnQuiet} disabled={busy} onClick={() => setAsking(true)}>{t("sc.web.rotate")}</button></div>
              )}
            </>
          ) : null}
        </>
      ) : null}
      {error ? <p className={alertBox} role="alert">{sentence(t, error)}</p> : null}
      {again ? connectFacebook : null}
      {note ? <p className={okBox} role="status">{note}</p> : null}
    </div>
  );
}

/**
 * The Facebook card's ONE status line and its ONE button (owner-approved picture, 3 Dec 2026; C1's meta-lead-ads.md "Change, 3 Dec (afternoon)"). The line is worked out from what C1 says: the card's `pendingCount` (leads on their way) and the `outcome`
 * of a press (queued / pending / stored / skipped by closed reasons), never from "added" alone. While leads are being read the screen asks again every 2 seconds (at most 60 times), and the card every 5 seconds when leads are on their way without a press.
 * Never two lines that disagree: Checking... -> Found n new leads, getting details... -> Added n / Could not add n: why. A lead dropped for no phone or e-mail is not a received lead. Nothing is sent or called by itself.
 */
function MetaStatus({ card, t, post, base, onChanged }: { card: Card; t: T; post: CardsPost; base: string; onChanged: () => Promise<void> }) {
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<SourceError | null>(null);
  const [done, setDone] = React.useState<MetaFetched | null>(null);
  const [outcome, setOutcome] = React.useState<MetaOutcome | null>(null);
  const polls = React.useRef(0);
  const change = React.useRef(onChanged);
  React.useEffect(() => {
    change.current = onChanged;
  });
  const waiting = outcome?.summary === "waiting";
  React.useEffect(() => {
    if (!waiting || polls.current >= 60) return;
    const timer = window.setTimeout(() => {
      polls.current += 1;
      void (async () => {
        const r = (await post({ op: "meta_outcome" })) as Done<MetaOutcome | null>;
        if (r.ok && r.data) {
          setOutcome(r.data);
          if (r.data.summary !== "waiting") await change.current();
        }
      })();
    }, 2000);
    return () => window.clearTimeout(timer);
  }, [waiting, outcome, post]);
  // leads that are on their way without a press (Meta announced them): the card reads itself again every 5 seconds, at most 24 times
  const onTheWay = card.pendingCount ?? 0;
  const refreshes = React.useRef(0);
  React.useEffect(() => {
    if (onTheWay === 0 || outcome !== null || refreshes.current >= 24) return;
    const timer = window.setTimeout(() => {
      refreshes.current += 1;
      void change.current();
    }, 5000);
    return () => window.clearTimeout(timer);
  }, [onTheWay, outcome, card]);
  const go = async () => {
    setBusy(true);
    setError(null);
    setDone(null);
    setOutcome(null);
    polls.current = 0;
    const r = (await post({ op: "meta_fetch" })) as Done<MetaFetched>;
    if (r.ok) {
      setDone(r.data);
      setOutcome(r.data.outcome);
      await onChanged();
    } else setError(r.error);
    setBusy(false);
  };
  const one = (n: number, key: string, vars: Record<string, string | number> = {}) => t(`${key}.${n === 1 ? "one" : "other"}` as "sc.meta", { n, ...vars });
  const why = (o: MetaOutcome) => t(`sc.meta.why.${o.reason ?? "other"}` as "sc.meta.why.other");
  let tone = "bg-green-text";
  let text: string;
  let hint: string | null = null;
  let seeIt = false;
  if (busy) {
    tone = "bg-brand-edge";
    text = t("sc.meta.s.checking");
  } else if (outcome && outcome.summary !== "nothing") {
    const skipped = outcome.skipped.no_contact + outcome.skipped.invalid + outcome.skipped.other;
    if (outcome.summary === "waiting") {
      tone = "bg-brand-edge";
      text = one(outcome.queued, "sc.meta.s.found");
    } else if (outcome.summary === "all_stored") {
      text = one(outcome.stored, "sc.meta.s.added");
      seeIt = true;
    } else if (outcome.summary === "some_stored") {
      tone = "bg-amber-text";
      text = t("sc.meta.s.some", { a: outcome.stored, b: skipped, why: why(outcome) });
      seeIt = true;
    } else {
      tone = "bg-amber-text";
      text = one(skipped, "sc.meta.s.cannot", { why: why(outcome) });
    }
    if (outcome.summary !== "waiting" && outcome.reason === "no_contact") hint = t("sc.meta.fix.no_contact");
  } else if (done && outcome === null) {
    text = t("sc.meta.s.asked"); // an older API: it says nothing of what became of them
  } else if (done && done.already > 0 && onTheWay === 0) {
    text = t("sc.meta.s.already", { n: done.already });
  } else if (onTheWay > 0) {
    tone = "bg-brand-edge";
    text = one(onTheWay, "sc.meta.s.ontheway");
  } else if (card.state === "needs_attention") {
    tone = "bg-brand";
    text = t("sc.state.needs_attention");
  } else text = card.lastReceivedAt ? `${t("sc.status.working")} · ${lastLead(t, card)}` : t("sc.status.none");
  // what the line already says is not said again: the sub-line only adds the last lead when the line is about a press
  const sub = !busy && (outcome || done) && card.lastReceivedAt ? lastLead(t, card) : null;
  const said = (e: SourceError) => (e === "slow" ? t("sc.meta.fetch.slow") : e === "notconnected" ? t("sc.meta.fetch.none") : sentence(t, e));
  return (
    <div className="flex w-full flex-col gap-2" data-part="meta-fetch">
      <p className="m-0 flex flex-wrap items-center gap-x-2 text-[15px] font-semibold text-ink" role="status" data-part="card-state" data-meta-status={outcome?.summary ?? (onTheWay > 0 ? "ontheway" : "idle")}>
        <span aria-hidden="true" className={`size-2.5 shrink-0 rounded-full ${tone}`} />
        <span>{text}</span>
        {seeIt ? <a href={`${base}/instant-leads?source=meta_ads`} className="text-brand-text underline underline-offset-4">{t("sc.meta.seeit")}</a> : null}
      </p>
      {hint ? <p className={`${fieldHelp} m-0`}>{hint}</p> : null}
      {sub ? <p className={`${fieldHelp} m-0`} data-part="last-lead">{sub}</p> : null}
      <div>
        <button type="button" className={btnMain} disabled={busy} onClick={() => void go()}>
          {busy ? t("sc.meta.fetch.busy") : t("sc.meta.fetch")}
        </button>
      </div>
      {error ? <p className={alertBox} role="alert">{said(error)}</p> : null}
    </div>
  );
}

/** IndiaMART "Pull now" (C1, 15 Nov: there is no scheduled pull yet): asks IndiaMART for the enquiries since the last pull and says what came. IndiaMART allows about one call in five minutes: a "slow down" from the API is said in plain words. */
function PullNow({ t, post, onChanged }: { t: T; post: CardsPost; onChanged: () => Promise<void> }) {
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<SourceError | null>(null);
  const [done, setDone] = React.useState<PullResult | null>(null);
  return (
    <div className="flex flex-col gap-2" data-part="pull-now">
      <div>
        <button type="button" className={btnMain} disabled={busy} onClick={() => void (async () => { setBusy(true); setError(null); setDone(null); const r = (await post({ op: "pull" })) as Done<PullResult>; if (r.ok) { setDone(r.data); await onChanged(); } else setError(r.error); setBusy(false); })()}>
          {busy ? t("lsrc.pulling") : t("lsrc.pull")}
        </button>
      </div>
      {done ? <p className={okBox} role="status">{t("lsrc.pull.done", { fetched: done.fetched, created: done.created, merged: done.merged, invalid: done.invalid, existing: done.existing })}</p> : null}
      {error ? <p className={alertBox} role="alert">{error === "slow" ? t("sc.pull.slow") : sentence(t, error)}</p> : null}
    </div>
  );
}
