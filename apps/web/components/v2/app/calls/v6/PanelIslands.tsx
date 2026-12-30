"use client";

import { MessageCircle } from "lucide-react";
import { IntentLink as Link } from "../../NavGroups"; // (no automatic prefetch: this screen refreshes itself while a call is live, and every refresh would ask for every Link in sight again)
import * as React from "react";

import { QuoteOutcome } from "@/components/v2/app/ds/QuoteOutcome";
import { TeachThis, type TeachActions } from "@/components/v2/app/ds/TeachThis";
import type { DecisionResult } from "@/components/v2/app/today/actions-types";
import type { OutcomeCard } from "@/lib/calls/outcome-card";

import { makeT, type Words } from "../../words";
import type { LiveControlsProps } from "./LiveControls";
import { LiveControls } from "./LazyLive";
import { ComplaintBox, type ReportComplaint } from "./ComplaintBox";
import { useLiveLines } from "./live-lines";
import { BookThisVisit } from "../BookThisVisit";
import type { BookFromCall } from "../book-from-call-types";
import type { AskConfirmation } from "../../visits/ConfirmationBox";
import type { SlotsResult } from "../../visits/actions-types";
import { quietButton } from "@/components/v2/quiet-button";
import type { VisitAsked } from "@/lib/calls/visit-asked";
import type { RefusalCheck as RefusalCheckData } from "@/lib/api/calls";
import { RefusalCheck, type RefusalProps } from "./RefusalCheck";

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
  /** "Did they ask not to be called?" (C1, 27 Dec 2026): the call's `refusal_check` and the bound answer (Owner, Admin); null/absent = nothing drawn */
  refusalCheck?: RefusalCheckData | null;
  refusal?: RefusalProps["answer"];
  liveControls: Omit<LiveControlsProps, "words"> | null;
  /** "Book this visit" (C1, 22 Dec 2026): the call's `visit_asked`, the caller's name to prefill, and the bound actions (null for a role that may not book). null = the API sent no `visit_asked`: nothing new is drawn. */
  bookVisit?: { asked: VisitAsked; name: string | null; book: BookFromCall | null; slots: ((date: string) => Promise<SlotsResult>) | null; confirmation?: AskConfirmation } | null;
  lang?: string;
  now?: number;
  /** drawn by the server, placed in the side column: the summary, the caller's number, the other calls of the same person */
  summary?: React.ReactNode;
  number?: React.ReactNode;
  others?: React.ReactNode;
};

const b2 = `${quietButton} grow whitespace-nowrap`;

/**
 * What is inside an opened call, as one chunk of its own (owner, 27 Dec 2026): the side column (for a live call its controls; else the outcome with "Book this visit" first, the summary, the number, WhatsApp and Open customer, a complaint, the other calls) and the
 * conversation. Where the box is wide the conversation is the big area on the left and the column stands on the right; where it is narrow the column comes first (it is first in the markup too). No recording player and no "Call back" button (1 Dec 2026): call
 * sound is not stored, and nothing is called from this place. "WhatsApp" opens the customer's chat here (or, for an approved quote, the quote's own "Open in WhatsApp" route).
 */
export function PanelIslands(p: IslandsProps) {
  return (
    <div className="@container" data-part="call-islands">
      {p.refusalCheck && !p.live ? (
        <div className="px-2 pb-3 md:px-4">
          <RefusalCheck words={p.words} check={p.refusalCheck} answer={p.refusal ?? null} />
        </div>
      ) : null}
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 px-2 pb-4 md:px-4 @4xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="flex min-w-0 flex-col gap-4 @4xl:col-start-2 @4xl:row-start-1" data-part="call-side">
          {p.live && p.liveControls ? <LiveControls words={p.words} {...p.liveControls} /> : null}
          {!p.live ? <Outcome p={p} /> : null}
          {!p.live && p.outcome.kind !== "visit" ? <Book p={p} /> : null}
          {p.summary}
          {p.number}
          {!p.live ? <Buttons p={p} /> : null}
          {!p.live && p.complaint ? <ComplaintBox words={p.words} report={p.complaint} /> : null}
          {p.others}
        </div>
        <Talk p={p} />
      </div>
    </div>
  );
}

/** A conversation longer than this scrolls inside its box and gets "Expand". */
const isLong = (lines: readonly Line[]) => lines.length > 8 || lines.reduce((n, l) => n + l.text.length + (l.textEn?.length ?? 0), 0) > 900;
// the chat colours of the Conversations page (design/chat-colours.css; the dotted area is [data-part="call-lines"] there): the same tokens, so both pages look alike in light and dark

/** The conversation as a chat: the caller white on the left, the assistant green on the right, the English in small text below each line that is not English. */
function Talk({ p }: { p: IslandsProps }) {
  const t = makeT(p.words);
  // the transcript stays fresh between the page's own reads (live-lines.ts); a live call shows the last eight lines
  const all = useLiveLines({ base: p.base, callId: p.callId, live: p.live, initial: p.lines, enabled: p.canRead });
  const lines = all && p.live ? all.slice(-8) : all;
  const [full, setFull] = React.useState(false);
  const [active, setActive] = React.useState<number | null>(null);
  const boxId = React.useId();
  // "Did they ask not to be called?": the line to read is marked and brought into view (the words there may look harmless: it is often the second recogniser that heard it)
  const mark = !p.live && p.refusalCheck?.state === "open" ? p.refusalCheck.line : null;
  React.useEffect(() => {
    if (mark !== null) document.querySelector(`[data-part="call-lines"] [data-line="${mark}"]`)?.scrollIntoView({ block: "center" });
  }, [mark]);
  const has = lines !== null && lines.length > 0;
  const long = has && !p.live && isLong(lines);
  const title = t(p.live ? "calls6.tr.live" : "calls6.tr.title");
  return (
    <section aria-label={title} className="min-w-0 overflow-hidden rounded-lg border @4xl:col-start-1 @4xl:row-start-1 border-(--chat-bar-line)" data-part="call-transcript">
      <div className="flex min-h-11 items-center justify-between gap-3 border-b px-3 py-1 border-(--chat-bar-line) bg-(--chat-bar)">
        <div className="min-w-0">
          <h3 className="m-0 text-sm font-bold text-ink">{title}</h3>
          {has && !p.live && p.teach ? <p className="m-0 text-xs text-(--chat-pill-ink)">{t("calls6.tr.hint")}</p> : null}
        </div>
        {long ? (
          <button type="button" data-part="call-expand" aria-expanded={full} aria-controls={boxId} onClick={() => setFull((v) => !v)} className={`${quietButton} shrink-0`}>
            {t(full ? "calls6.tr.less" : "calls6.tr.expand")}
          </button>
        ) : null}
      </div>
      {/* a box that scrolls can be reached and scrolled with the keyboard */}
      <div id={boxId} role={long && !full ? "group" : undefined} aria-label={long && !full ? title : undefined} tabIndex={long && !full ? 0 : undefined} data-part="call-lines" data-full={full ? "1" : undefined} className={`px-3 py-4 ${long && !full ? "max-h-[min(62vh,560px)] overflow-y-auto" : ""}`}>
        {!has ? (
          <p className="m-0 mx-auto w-fit max-w-prose rounded-xl px-3 py-2 text-sm bg-(--chat-in) text-(--chat-in-ink)">
            {t(lines === null && !p.canRead ? "ph.captions.hidden" : "ph.captions.none")}
          </p>
        ) : (
          <ol className="m-0 flex list-none flex-col gap-2 p-0 text-[14px] leading-[1.45]" aria-live={p.live ? "polite" : undefined}>
            {lines.map((l, i) => {
              const ours = l.who === "assistant";
              const mayTeach = ours && !p.live && p.teach !== null;
              const on = active === i;
              const show = mayTeach ? () => setActive(i) : undefined;
              return (
                <li key={i} data-who={l.who} data-line={i} data-mark={mark === i ? "1" : undefined} onMouseEnter={show} onFocus={show} onClick={show} onMouseLeave={mayTeach ? () => setActive((v) => (v === i ? null : v)) : undefined} className={`flex min-w-0 flex-wrap items-center gap-x-2 ${ours ? "flex-row-reverse" : ""}`}>
                  <div className={`max-w-[86%] rounded-xl px-3 py-2 shadow-[0_1px_0_rgba(0,0,0,0.08)] [overflow-wrap:anywhere] sm:max-w-[72%] ${ours ? "bg-(--chat-out) text-(--chat-out-ink)" : "bg-(--chat-in) text-(--chat-in-ink)"}`}>
                    <span className="sr-only">{ours ? t("calls6.tr.assistant") : p.speaker}: </span>
                    <span lang={!ours && p.language ? p.language : undefined}>{l.text}</span>
                    {l.textEn ? (
                      <span lang="en" className={`mt-1 block text-xs ${ours ? "text-(--chat-time-out)" : "text-(--chat-time-in)"}`}>
                        {l.textEn}
                      </span>
                    ) : null}
                  </div>
                  {mayTeach ? (
                    // "Teach this" shows for the line that is pointed at, focused or tapped (and stays while its form or its "Saved" is open); hidden it is still in the tab order and read out, and it shows itself on focus
                    <div data-part="teach-slot" data-on={on ? "1" : "0"} className={`has-[textarea,[role]]:w-full sm:-my-1.5 ${on ? "" : SLOT_OFF}`}>
                      <TeachThis words={p.words} source="call" sourceId={p.callId} lineIndex={i} line={l.text} actions={p.teach} />
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ol>
        )}
      </div>
    </section>
  );
}
/** Not pointed at: out of the way on a phone (no empty line under each message), see-through beside the message on a wider screen (so nothing moves when it shows). */
const SLOT_OFF = "max-sm:[&:not(:has(textarea,[role]))]:sr-only sm:[&:not(:has(textarea,[role]))]:pointer-events-none sm:[&:not(:has(textarea,[role]))]:opacity-0";

function Outcome({ p }: { p: IslandsProps }) {
  const t = makeT(p.words);
  const o = p.outcome;
  if (o.kind === "none") return null;
  if (o.kind === "visit") {
    const when = p.whenText ?? o.day;
    return (
      <section data-part="call-outcome" data-outcome="visit" aria-label={t("calls6.outcome.title")} className="flex flex-col gap-2.5 rounded-xl border border-line bg-surface-2 p-3">
        <p className="m-0 text-[15px] font-bold text-ink">{o.booked ? (when ? t("calls6.outcome.visit.when", { when }) : t("calls6.outcome.visit")) : when ? t("calls6.outcome.asked.when", { when }) : t("calls6.outcome.asked")}</p>
        <Book p={p} />
        <Link href={`${p.base}/visits`} className={`${quietButton} w-full`}>
          {t("calls6.outcome.visit.open")}
        </Link>
      </section>
    );
  }
  if (o.kind === "callback")
    return (
      <section data-part="call-outcome" data-outcome="callback" aria-label={t("calls6.outcome.title")}>
        <p className="m-0 rounded-xl border border-line bg-surface-2 p-3 text-[15px] font-bold text-ink">{p.whenText ? t("calls6.outcome.callback.when", { when: p.whenText }) : t("calls6.outcome.callback")}</p>
      </section>
    );
  return (
    <section data-part="call-outcome" data-outcome="quote" aria-label={t("calls6.outcome.title")}>
      <QuoteOutcome words={p.words} base={p.base} quote={o} approve={p.approve} />
    </section>
  );
}

/** "Book this visit", the main button of an opened call: the reason it cannot be booked, the button, or (after the press) the form. */
function Book({ p }: { p: IslandsProps }) {
  const b = p.bookVisit;
  if (!b) return null;
  return <BookThisVisit words={p.words} lang={p.lang ?? "en"} base={p.base} callId={p.callId} asked={b.asked} name={b.name} book={b.book} slots={b.slots} confirmation={b.confirmation} now={p.now} quietBooked className="[&>button]:w-full" />;
}

function Buttons({ p }: { p: IslandsProps }) {
  const t = makeT(p.words);
  if (!p.leadId) return null; // both buttons are about the saved customer: with none there is nothing to press
  return (
    <div className="flex flex-wrap gap-2" data-part="call-actions">
      <Link href={`${p.base}/chats/${p.leadId}`} className={b2}>
        <MessageCircle aria-hidden="true" className="size-4" />
        {t("calls6.act.whatsapp")}
      </Link>
      <Link href={`${p.base}/customers/${p.leadId}`} className={`${quietButton} grow whitespace-nowrap`} data-part="call-customer">
        {t("calls6.act.customer")}
      </Link>
    </div>
  );
}
