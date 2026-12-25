"use client";

import { Check, CheckCheck, MessageCircle } from "lucide-react";
import * as React from "react";

import type { MessageCard as Card } from "@/lib/assistant-work/types";

import { btnSmall, cardBox, type WorkEnv } from "./work-env";

const POLL_MS = 4000;
const MAX_POLLS = 45; // about three minutes: a receipt that never comes is not waited for forever

type Phase = "held" | "night" | "morning" | "window" | "queued" | "sent" | "failed" | "undone" | "manual";

/** "today" or "tomorrow" and the time, in India (Asia/Kolkata), of the moment a waiting message goes */
export function whenInIndia(goesAt: string, now: number): { day: "today" | "tomorrow"; time: string } {
  const day = (ms: number) => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(ms);
  const at = Date.parse(goesAt);
  const time = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", hour: "numeric", minute: "2-digit", hour12: false }).format(at);
  return { day: day(at) === day(now) ? "today" : "tomorrow", time };
}

const secondsLeft = (until: string | null, now: number): number => (until === null ? 0 : Math.max(0, Math.ceil((Date.parse(until) - now) / 1000)));

/**
 * A message the assistant sent on the owner's own words ("send Kalyani: how are you?" IS the approval, owner 14 Nov): who, the exact words, and where it is: held for a moment with Undo and the seconds left, on its way, sent
 * (then the receipts: delivered, read), failed, taken back, or "manual": WhatsApp can only reach the test numbers until App Review, nothing was submitted, with "Open in your WhatsApp" when the message has an approved copy to open.
 * It never says "sent" before the outbox does: while held the line is "Sending to Kalyani in 24 s".
 */
/**
 * The messages taken back in this browser, by message id. The same card is drawn in two places (the floating assistant and Today): an Undo pressed in one must stop the other from offering it (it stayed for up to 30 seconds, 9 Dec 2026).
 * Module-wide on purpose, like the client-action card's register.
 */
const UNDONE = new Set<string>();
const undoneSubs = new Set<() => void>();
const markUndone = (id: string) => {
  UNDONE.add(id);
  undoneSubs.forEach((f) => f());
};
const watchUndone = (f: () => void) => {
  undoneSubs.add(f);
  return () => void undoneSubs.delete(f);
};
/** For tests: the register is module-wide, so a test starts from nothing. */
export function forgetUndoneMessages(): void {
  UNDONE.clear();
}

export function MessageCard({ card, env }: { card: Card; env: WorkEnv }) {
  const { t, transport } = env;
  const [now, setNow] = React.useState(() => Date.now());
  const undone = React.useSyncExternalStore(watchUndone, () => card.messageId !== null && UNDONE.has(card.messageId), () => false);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [seen, setSeen] = React.useState<{ status: "queued" | "sent" | "blocked" | "failed" | "waiting"; delivery: "sent" | "delivered" | "read" | null; goesAt?: string | null; quiet?: boolean; windowClosed?: boolean } | null>(null);
  const left = secondsLeft(card.undoUntil, now);
  // waiting for the end of the shop's quiet hours (C1, 25 Dec 2026): when it goes, Undo until then, no countdown and no "On its way"
  const [goesLocal, setGoesLocal] = React.useState<string | null>(null);
  const [sentNow, setSentNow] = React.useState(false);
  const [noSendNow, setNoSendNow] = React.useState(false);
  const goesAt = goesLocal ?? seen?.goesAt ?? card.goesAt ?? null;
  const night = !undone && goesAt !== null && Date.parse(goesAt) > now && card.state === "queued" && seen?.status !== "sent";
  const morning = !undone && !night && card.state === "queued" && (seen?.quiet ?? card.quiet) === true && seen?.status !== "sent";
  // WhatsApp will not take it in the morning (the customer last wrote more than 24 hours ago): it does NOT go by itself (hold_reason window_closed, also on a message already closed as failed)
  const windowClosed = !undone && !night && (seen?.windowClosed ?? card.windowClosed) === true && seen?.status !== "sent";
  const held = card.state === "queued" && card.undoUntil !== null && left > 0 && !undone && !night && !sentNow;

  // the seconds tick only while the hold runs
  React.useEffect(() => {
    if (!held) return;
    const id = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(id);
  }, [held]);

  // after the hold: ask the outbox where it is, until it is sent and received, failed, or too long
  const watching = !undone && card.messageId !== null && (card.state === "queued" || card.state === "sent") && !held;
  React.useEffect(() => {
    if (!watching || !card.messageId) return;
    let alive = true;
    let n = 0;
    const tick = async () => {
      n++;
      const got = await transport.messageStatus(card.messageId as string);
      if (!alive) return;
      if (got.ok) {
        setSeen({ status: got.status, delivery: got.delivery, goesAt: got.goesAt ?? null, quiet: got.quiet === true });
        if (got.status === "failed" || got.status === "blocked" || got.delivery === "read") return;
      }
      if (n < MAX_POLLS) timer = setTimeout(tick, POLL_MS);
    };
    let timer = setTimeout(tick, 600);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [watching, card.messageId, transport]);

  const phase: Phase = undone ? "undone" : card.state === "manual" ? "manual" : windowClosed ? "window" : card.state === "failed" || seen?.status === "failed" || seen?.status === "blocked" ? "failed" : card.state === "sent" || seen?.status === "sent" ? "sent" : night ? "night" : held ? "held" : morning ? "morning" : "queued";
  // "Press Send now" is said only while that button is really there (queued, undo set, no goes_at, the route exists)
  const sendNowThere = card.state === "queued" && card.undoUntil !== null && left > 0 && goesAt === null && !!transport.messageSendNow && !noSendNow && !sentNow;
  const when = night && goesAt ? whenInIndia(goesAt, now) : null;
  const delivery = seen?.delivery ?? card.delivery;

  const undo = async () => {
    if (!card.messageId || busy) return;
    setBusy(true);
    setProblem(null);
    const out = await transport.messageUndo(card.messageId);
    setBusy(false);
    if (out.ok) return markUndone(card.messageId);
    setProblem(t(out.error === "late" ? "bv.work.msg.err.late" : out.error === "forbidden" ? "bv.chat.err.forbidden" : "bv.work.msg.err.down"));
  };

  // "Send now" (C1, 25 Dec 2026): only during the hold, never at night; an API without the route hides it
  const sendNow = async () => {
    if (!card.messageId || busy || !transport.messageSendNow) return;
    setBusy(true);
    setProblem(null);
    const out = await transport.messageSendNow(card.messageId);
    setBusy(false);
    if (!out.ok) {
      if (out.error === "missing") return setNoSendNow(true);
      return setProblem(t(out.error === "late" ? "bv.work.msg.err.late" : out.error === "forbidden" ? "bv.chat.err.forbidden" : "bv.work.msg.err.down"));
    }
    if (out.result === "waiting" && out.goesAt) return setGoesLocal(out.goesAt);
    // waiting with no time and no reason (the billing stop): it has not gone, and nothing is promised
    if (out.result === "waiting") return setProblem(t("bv.work.msg.waiting"));
    if (out.result === "not_sent") return setSeen({ status: "failed", delivery: null });
    setSentNow(true);
    setSeen(out.result === "sent" ? { status: "sent", delivery: "sent" } : { status: "queued", delivery: null });
  };

  const line =
    phase === "window" ? t(sendNowThere ? "bv.work.msg.window.now" : "bv.work.msg.window", { name: card.recipient })
    : phase === "night" && when ? t(when.day === "today" ? "bv.work.msg.night.today" : "bv.work.msg.night.tomorrow", { name: card.recipient, time: when.time })
    : phase === "morning" ? t("bv.work.msg.morning", { name: card.recipient })
    : phase === "held" ? t("bv.work.msg.sending", { name: card.recipient, n: left })
    : phase === "queued" ? t("bv.work.msg.queued", { name: card.recipient })
    : phase === "sent" ? t("bv.work.msg.sent", { name: card.recipient })
    : phase === "failed" ? t("bv.work.msg.failed", { name: card.recipient })
    : phase === "undone" ? t("bv.work.msg.undone", { name: card.recipient })
    : t("bv.work.msg.manual.test");

  return (
    <article data-work="message" data-phase={phase} aria-label={t("bv.work.msg.to", { name: card.recipient })} className={cardBox}>
      <p className="flex items-start gap-2 text-sm font-semibold">
        <MessageCircle className="mt-0.5 size-4 shrink-0 text-brand-text" aria-hidden="true" />
        <span>{t("bv.work.msg.to", { name: card.recipient })}</span>
      </p>
      <blockquote data-work="message-text" className="mt-1.5 rounded-lg border border-line bg-surface-2 px-3 py-2 text-base [overflow-wrap:anywhere] whitespace-pre-wrap">
        {card.text}
      </blockquote>
      <p data-work="message-line" role="status" className={`mt-2 flex flex-wrap items-center gap-x-2 text-sm font-semibold ${phase === "failed" ? "text-red-text" : phase === "sent" ? "text-green-text" : "text-ink"}`}>
        {phase === "sent" ? (delivery === "delivered" || delivery === "read" ? <CheckCheck className="size-4" aria-hidden="true" /> : <Check className="size-4" aria-hidden="true" />) : null}
        <span>{line}</span>
        {phase === "sent" && delivery === "delivered" ? <span className="text-muted">{t("bv.work.msg.delivered")}</span> : null}
        {phase === "sent" && delivery === "read" ? <span className="text-muted">{t("bv.work.msg.read")}</span> : null}
      </p>
      {(phase === "held" || phase === "night" || (phase === "window" && sendNowThere)) && card.messageId ? (
        <div className="mt-2 flex flex-wrap gap-2">
          <button type="button" data-work="message-undo" disabled={busy} onClick={() => void undo()} className={btnSmall}>
            {t("bv.work.msg.undo")}
          </button>
          {(phase === "held" || phase === "window") && sendNowThere ? (
            <button type="button" data-work="message-send-now" disabled={busy} onClick={() => void sendNow()} className={btnSmall}>
              {t("bv.work.msg.sendnow")}
            </button>
          ) : null}
        </div>
      ) : null}
      {phase === "manual" && card.messageId && env.base ? (
        <a data-work="message-open" href={`${env.base}/outbox/${card.messageId}/whatsapp`} className={`${btnSmall} mt-2`}>
          {t("bv.work.msg.manual.open")}
        </a>
      ) : null}
      {problem ? (
        <p role="alert" className="mt-1 text-sm font-semibold text-red-text">
          {problem}
        </p>
      ) : null}
    </article>
  );
}
