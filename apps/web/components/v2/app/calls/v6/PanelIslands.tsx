"use client";

import { MessageCircle } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { QuoteOutcome } from "@/components/v2/app/ds/QuoteOutcome";
import { TeachThis, type TeachActions } from "@/components/v2/app/ds/TeachThis";
import type { DecisionResult } from "@/components/v2/app/today/actions-types";
import type { OutcomeCard } from "@/lib/calls/outcome-card";
import { clockShort } from "@/lib/calls/format";

import { makeT, type Words } from "../../words";
import type { LiveControlsProps } from "./LiveControls";
import { LiveControls } from "./LazyLive";
import { ComplaintBox, type ReportComplaint } from "./ComplaintBox";
import { useLiveLines } from "./live-lines";
import { BookThisVisit } from "../BookThisVisit";
import type { BookFromCall } from "../book-from-call-types";
import type { AskConfirmation } from "../../visits/ConfirmationBox";
import type { SlotsResult } from "../../visits/actions-types";
import type { VisitAsked } from "@/lib/calls/visit-asked";

export type Line = { who: "assistant" | "caller"; text: string; textEn: string | null };
export type IslandsProps = {
  words: Words;
  base: string;
  callId: string;
  live: boolean;
  speaker: string;
  language: string | null;
  lines: readonly Line[] | null;
  /** the person may read what is said (Owner, Admin) */
  canRead: boolean;
  /** when the visit or the call-back is, already written in the person's language */
  whenText: string | null;
  outcome: OutcomeCard;
  leadId: string | null;
  /** Owner and Admin: approve the quote the call left. null = the buttons are not drawn. */
  approve: ((quoteId: string, type: string) => Promise<DecisionResult>) | null;
  teach: TeachActions | null;
  /** Owner and Admin: record that someone complained (finished calls only); null = not drawn */
  complaint?: ReportComplaint | null;
  liveControls: Omit<LiveControlsProps, "words"> | null;
  /** "Book this visit" (C1, 22 Dec 2026): the call's `visit_asked`, the caller's name to prefill, and the bound actions (null for a role that may not book). null = the API sent no `visit_asked`: nothing new is drawn. */
  bookVisit?: { asked: VisitAsked; name: string | null; book: BookFromCall | null; slots: ((date: string) => Promise<SlotsResult>) | null; confirmation?: AskConfirmation } | null;
  lang?: string;
  now?: number;
};

const pad = "px-[18px]";
const b2 = "inline-flex min-h-11 grow items-center whitespace-nowrap justify-center gap-1.5 rounded-xl border border-line bg-surface px-3 text-[13px] font-semibold text-ink hover:bg-surface-2 disabled:opacity-60";

/**
 * Everything under a call's summary in the right panel (approved mock), as one chunk of its own: the outcome card (a quote with Change / Approve, a booked visit, a call back), the transcript as bubbles (the assistant's peach on the left, the caller's grey
 * on the right) with "Teach this" under every line the ASSISTANT said, and the buttons (WhatsApp, Open customer); for a live call the live controls. No recording player and no "Call back" button (1 Dec 2026): call sound is not stored,
 * and nothing is called from this panel, so neither could do what it showed. "WhatsApp" opens the customer's chat here (or, for an approved quote, the quote's own "Open in WhatsApp" route): no number is in this file.
 */
export function PanelIslands(p: IslandsProps) {
  const t = makeT(p.words);
  // the transcript stays fresh between the page's own reads (live-lines.ts); a live call shows the last eight lines
  const all = useLiveLines({ base: p.base, callId: p.callId, live: p.live, initial: p.lines, enabled: p.canRead });
  const lines = all && p.live ? all.slice(-8) : all;
  return (
    <div className="flex flex-col" data-part="call-islands">
      {p.live && p.liveControls ? (
        <div className={`${pad} pt-4`}>
          <LiveControls words={p.words} {...p.liveControls} />
        </div>
      ) : null}
      {!p.live ? <Outcome p={p} /> : null}
      {!p.live && p.outcome.kind !== "visit" ? <Book p={p} className={`${pad} pt-3.5`} /> : null}
      <section aria-label={t(p.live ? "calls6.tr.live" : "calls6.tr.title")} className={`${pad} flex flex-col gap-2 py-3`} data-part="call-transcript">
        {p.live ? <h3 className="m-0 text-xs font-bold text-muted">{t("calls6.tr.live")}</h3> : null}
        {lines === null && !p.canRead ? (
          <p className="m-0 text-sm text-muted">{t("ph.captions.hidden")}</p>
        ) : lines === null || lines.length === 0 ? (
          <p className="m-0 text-sm text-muted">{t("ph.captions.none")}</p>
        ) : (
          <ol className="m-0 flex list-none flex-col gap-2 p-0 text-[13px] leading-[1.45]" aria-live={p.live ? "polite" : undefined}>
            {lines.map((l, i) => (
              <li key={i} data-who={l.who} className={`flex flex-col ${l.who === "caller" ? "items-end" : "items-start"}`}>
                <span className="sr-only">{l.who === "assistant" ? t("calls6.tr.assistant") : p.speaker}</span>
                <span lang={l.who === "caller" && p.language ? p.language : undefined} className={`max-w-[86%] px-3 py-[9px] text-ink [overflow-wrap:break-word] ${l.who === "assistant" ? "rounded-[8px_8px_8px_4px] bg-brand-bg" : "rounded-[8px_8px_4px_8px] bg-surface-2"}`}>
                  {l.text}
                </span>
                {l.textEn ? (
                  <span lang="en" className="mt-0.5 max-w-[86%] text-xs text-muted [overflow-wrap:break-word]">
                    {l.textEn}
                  </span>
                ) : null}
                {l.who === "assistant" && !p.live ? <TeachThis words={p.words} source="call" sourceId={p.callId} lineIndex={i} line={l.text} actions={p.teach} /> : null}
              </li>
            ))}
          </ol>
        )}
      </section>
      {!p.live ? <Buttons p={p} /> : null}
      {!p.live && p.complaint ? <ComplaintBox words={p.words} report={p.complaint} /> : null}
    </div>
  );
}

function Outcome({ p }: { p: IslandsProps }) {
  const t = makeT(p.words);
  const o = p.outcome;
  if (o.kind === "none") return null;
  const box = `${pad} pt-3.5`;
  if (o.kind === "visit") {
    const when = p.whenText ?? o.day;
    return (
      <section className={box} data-part="call-outcome" data-outcome="visit" aria-label={t("calls6.outcome.title")}>
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface p-3">
          <p className="m-0 text-[15px] font-bold text-ink">{o.booked ? (when ? t("calls6.outcome.visit.when", { when }) : t("calls6.outcome.visit")) : when ? t("calls6.outcome.asked.when", { when }) : t("calls6.outcome.asked")}</p>
          <Link href={`${p.base}/visits`} className={`${b2} flex-none`}>
            {t("calls6.outcome.visit.open")}
          </Link>
          <Book p={p} className="w-full" />
        </div>
      </section>
    );
  }
  if (o.kind === "callback")
    return (
      <section className={box} data-part="call-outcome" data-outcome="callback" aria-label={t("calls6.outcome.title")}>
        <p className="m-0 rounded-xl border border-line bg-surface p-3 text-[15px] font-bold text-ink">{p.whenText ? t("calls6.outcome.callback.when", { when: p.whenText }) : t("calls6.outcome.callback")}</p>
      </section>
    );
  return (
    <section className={box} data-part="call-outcome" data-outcome="quote" aria-label={t("calls6.outcome.title")}>
      <QuoteOutcome words={p.words} base={p.base} quote={o} approve={p.approve} />
    </section>
  );
}

/** "Book this visit" under the visit the caller asked for: the reason it cannot be booked, the button, or (after the press) the form. */
function Book({ p, className }: { p: IslandsProps; className: string }) {
  const b = p.bookVisit;
  if (!b) return null;
  return <BookThisVisit words={p.words} lang={p.lang ?? "en"} base={p.base} callId={p.callId} asked={b.asked} name={b.name} book={b.book} slots={b.slots} confirmation={b.confirmation} now={p.now} quietBooked className={className} />;
}

function Buttons({ p }: { p: IslandsProps }) {
  const t = makeT(p.words);
  if (!p.leadId) return null; // both buttons are about the saved customer: with none there is nothing to press
  const chat = `${p.base}/chats/${p.leadId}`;
  return (
    <div className={`${pad} flex flex-col gap-2 pb-4`} data-part="call-actions">
      <div className="flex flex-wrap gap-2">
        <Link href={chat} className={b2}>
          <MessageCircle aria-hidden="true" className="size-4" />
          {t("calls6.act.whatsapp")}
        </Link>
        <Link href={`${p.base}/customers/${p.leadId}`} className={b2} data-part="call-customer">
          {t("calls6.act.customer")}
        </Link>
      </div>
    </div>
  );
}
