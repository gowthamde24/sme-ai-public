import type { ReactNode } from "react";

import { Orb } from "@/components/v2/Orb";
import { StatusPill } from "@/components/v2/app/ds/StatusPill";
import type { TeachActions } from "@/components/v2/app/ds/TeachThis";
import type { DecisionResult } from "@/components/v2/app/today/actions-types";
import type { CallDetail } from "@/lib/api/calls";
import type { TimelineItem } from "@/lib/api/customer-timeline";
import { callsHref, type CallsQuery } from "@/lib/calls/filter";
import { clockShort } from "@/lib/calls/format";
import { outcomeCard } from "@/lib/calls/outcome-card";
import { callSentence, callStatus, pillTone, resultTone, sentenceText } from "@/lib/calls/status";
import { callerNamed, refuseWhy } from "@/lib/calls/view";

import { makeT, type Words } from "../../words";
import { CallBackBox } from "../CallBackBox";
import { CallClose, CallJump } from "./CallToggle";
import { PanelIslands } from "./Lazy";
import type { ReportComplaint } from "./ComplaintBox";
import type { LiveControlsProps } from "./LiveControls";
import type { BookFromCall } from "../book-from-call-types";
import type { AskConfirmation } from "../../visits/ConfirmationBox";
import type { SlotsResult } from "../../visits/actions-types";
import type { RefusalProps } from "./RefusalCheck";

/** "Book this visit" (C1, 22 Dec 2026): the bound server actions, given only to the roles that may book (Owner, Admin, Sales). */
export type BookVisitBits = { book: BookFromCall; slots: (date: string) => Promise<SlotsResult>; confirmation?: AskConfirmation };

export type CallPanelProps = {
  /** the person's language (the date of the number's expiry is written in it) */
  lang?: string;
  words: Words;
  base: string;
  query: CallsQuery;
  call: CallDetail;
  timeline: readonly TimelineItem[] | null;
  when: (iso: string) => string;
  language: string | null;
  canRead: boolean;
  teach: TeachActions | null;
  complaint?: ReportComplaint | null;
  /** the bound answer for "Did they ask not to be called?" (Owner, Admin); null = no buttons */
  refusal?: RefusalProps["answer"];
  approve: ((quoteId: string, type: string) => Promise<DecisionResult>) | null;
  /** null or absent: no "Book this visit" button */
  bookVisit?: BookVisitBits | null;
  /** the moment the page was drawn (the first day a visit can be booked on) */
  now?: number;
  liveControls: Omit<LiveControlsProps, "words"> | null;
  /** "Edit name" for the roles that may change it; absent on a live or a test call */
  editName?: ReactNode;
  /** the other calls on this page with the SAME saved customer (the API's `lead_id`, never a guess from a name); empty = no line */
  others?: readonly { id: string; createdAt: string }[];
};

/**
 * One opened call, drawn under its row over the full width (owner, 27 Dec 2026; it was a narrow panel on the right). On top the call's facts ("Incoming · 9:42 · 4:12 · Telugu"), the result pills and Close. Below, in one lazy chunk (PanelIslands), two areas: the
 * conversation as a chat, and a compact column with the outcome (a visit, a quote, a call back), the summary (the owner's correction first), the caller's number, the other actions and the other calls of the same person. On a phone the column comes first. A live call
 * gets the circle, the clock and Whisper, Take over and End. The transcript is the Owner's and Admin's (Sales sees a sentence saying so). The name is the row's own; it is repeated here only for screen readers.
 */
export function CallPanel({ lang = "en", words, base, query, call, timeline, when, language, canRead, teach, approve, liveControls, complaint = null, refusal = null, bookVisit = null, now, others = [], editName = null }: CallPanelProps) {
  const t = makeT(words);
  const name = call.who || t("ph.dir.inbound");
  const status = callStatus(call);
  const why = (reason: string | null) => words[`ph.why.${refuseWhy(reason)}`] ?? "";
  const sentence = sentenceText(callSentence(call), words, why);
  const named = callerNamed(call.who);
  const speaker = named || /^(?:caller|customer) ending\b/i.test(call.who) ? name : t("ph.caller");
  const card = outcomeCard(call, timeline);
  const visitAt = card.kind === "visit" || card.kind === "callback" ? card.at : null;
  const lines = call.transcript ? call.transcript.map((l) => ({ who: l.who, text: l.text, textEn: l.textEn })) : null;
  const summary = call.correction?.summary ?? call.summary ?? call.summaryShort;
  const meta = [t(call.direction === "inbound" ? "calls6.meta.in" : "calls6.meta.out"), when(call.createdAt), call.live ? null : call.elapsedS > 0 ? clockShort(call.durationS ?? call.elapsedS) : null, language, call.sandbox || call.simulated || call.testCall ? t("ph.test") : null].filter(Boolean).join(" · ");
  const summaryPart = call.live ? null : (
    <section aria-label={t("calls6.panel.summary")} className="flex flex-col gap-1.5 text-[13.5px] leading-[1.55]" data-part="call-summary">
      {summary || sentence ? (
        <p className="m-0 text-ink [overflow-wrap:anywhere]">
          <b>{t("calls6.panel.summary_label")}:</b> {summary ?? sentence}
        </p>
      ) : (
        <p className="m-0 text-muted">{t("ph.summary.none")}</p>
      )}
      {/* the result in one line, unless a card above already says it */}
      {card.kind === "none" && summary && sentence && summary !== sentence ? <p className="m-0 font-semibold text-ink">{sentence}</p> : null}
      {call.answersLabelled && call.answersLabelled.length > 0 ? (
        <dl data-part="call-answers" aria-label={t("calls6.panel.answers")} className="m-0 mt-1 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
          {call.answersLabelled.map((a) => (
            <div key={a.key} className="contents">
              <dt className="m-0 text-muted">{a.text}</dt>
              <dd className="m-0 font-semibold text-ink [overflow-wrap:anywhere]">{typeof a.value === "boolean" ? t(a.value ? "calls6.answer.yes" : "calls6.answer.no") : `${a.value}${a.unit ? ` ${a.unit}` : ""}`}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      {call.correction?.summary ? <p className="m-0 text-xs font-bold text-brand-text">{t("ph.yours")}</p> : null}
    </section>
  );
  const numberPart =
    !call.live && call.callBack !== undefined ? (
      <section aria-label={t("cb.t")} className="empty:hidden" data-part="call-callback">
        <CallBackBox compact held={call.refusalCheck?.state === "open"} words={words} value={call.callBack} todo={call.direction === "inbound" && status === "asked_person" && call.outcomeCode !== "asked_person_done"} lang={lang} />
      </section>
    ) : null;
  const othersPart =
    others.length > 0 ? (
      <section aria-label={t("calls6.others")} className="flex flex-col gap-2" data-part="call-others">
        <p className="m-0 text-sm text-muted">{t("calls6.others")}</p>
        <div className="flex flex-wrap gap-2">
          {others.map((o) => (
            <CallJump key={o.id} id={o.id} href={callsHref(base, query, o.id)}>
              {when(o.createdAt)}
            </CallJump>
          ))}
        </div>
      </section>
    ) : null;
  return (
    <section id={`call-open-${call.id}`} aria-label={name} data-part="call-panel" data-live={call.live ? "1" : "0"} className="min-w-0 border-t border-line bg-surface">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2 px-2 py-2.5 md:px-4">
        {call.live ? <Orb px={44} state="listen" /> : null}
        <h2 className="sr-only">{name}</h2>
        {call.live ? (
          <p className="m-0 font-display text-3xl font-bold tabular-nums text-ink" data-part="call-clock">
            {call.answeredAt ? clockShort(call.elapsedS) : t(`ph.state.${call.state}`)}
          </p>
        ) : null}
        <p className="m-0 min-w-0 text-[13px] text-muted">{meta}</p>
        <span className="flex flex-wrap items-center gap-1.5">
          <StatusPill status={pillTone(status, call.outcomeCode)}>{t(`calls6.st.${status}`)}</StatusPill>
          {call.qualification ? (
            <StatusPill status={resultTone(call.qualification)}>
              <span data-qualification={call.qualification}>{t(`calls6.q.${call.qualification}`)}</span>
            </StatusPill>
          ) : null}
        </span>
        {editName ? <div className="min-w-0 has-[form]:order-last has-[form]:w-full">{editName}</div> : null}
        <span className="ml-auto">
          <CallClose id={call.id} href={callsHref(base, query)}>
            {t("calls6.close")}
          </CallClose>
        </span>
      </header>
      <PanelIslands
        words={words}
        base={base}
        callId={call.id}
        live={call.live}
        speaker={speaker}
        language={call.language}
        lines={lines}
        canRead={canRead}
        whenText={visitAt ? when(visitAt) : null}
        outcome={card}
        leadId={call.leadId}
        approve={approve}
        lang={lang}
        now={now}
        bookVisit={!call.live && call.visitAsked ? { asked: call.visitAsked, name: call.name ?? null, book: bookVisit?.book ?? null, slots: bookVisit?.slots ?? null, confirmation: bookVisit?.confirmation } : null}
        teach={teach}
        complaint={complaint}
        // a corrected name shows in the question: the API's saved people win, else the caller's own (edited) name
        refusalCheck={call.refusalCheck ? { ...call.refusalCheck, people: call.refusalCheck.people.length > 0 || !named ? call.refusalCheck.people : [call.who] } : null}
        refusal={refusal}
        liveControls={liveControls}
        summary={summaryPart}
        number={numberPart}
        others={othersPart}
      />
    </section>
  );
}
