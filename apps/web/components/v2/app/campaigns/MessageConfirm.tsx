"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import { dayText } from "../date-words";
import { say, type TodayWords } from "../today/today-words";
import { errorLine, primary } from "../visits/styles";
import { NAME_CHECK_WAIT_MS, NameCheckContext } from "./name-check";
import { addDays, clock12, type MessageKind } from "./school-message";

type Approve = (campaignId: string, samplesSha256: string) => Promise<{ ok: true; past?: number } | { ok: false; error: string; mfa?: boolean }>;
const dayWords = (lang: string, d: string) => dayText(lang, Number(d.slice(0, 4)), Number(d.slice(5, 7)), Number(d.slice(8, 10)), { month: "long", year: true });

/**
 * The one page before a message goes (31 Dec 2026): how many parents get it, when, and the message exactly as they read it, then "Send to N parents" (a demo business: "Try it, nothing is really sent"). Only the Owner sends (the API asks for the second code); everyone else reads it.
 * "Change" opens the form again with the answers kept in this browser. Anything that stands in the way is said in plain words and the button waits.
 */
export function MessageConfirm({ base, words, campaignId, kind, lang, parents, bodies, saved, today, times, sha, issues, demo, sendingOn, toClass, toProblem = null, nameNote, nameCheck = false, realOff, canSend, approve }: { base: string; words: TodayWords; campaignId: string; kind: MessageKind; lang: string; parents: number; bodies: readonly string[]; saved: readonly { day: string; time: string; past: boolean }[]; today: string; times: readonly string[]; sha: string; issues: readonly string[]; demo: boolean; /** the class it goes to, read from what was saved ("" = the whole school) */ toClass: string; /** the saved audience cannot be shown (nothing saved, or a class that is not in the list any more): Send waits */ toProblem?: "gone" | "retry" | null; /** a word of the typed text is a first name of that class (a warning) */ nameCheck?: boolean; /** the page asks for a check of the children's names: Send waits for it (8 seconds at most) */ nameNote?: React.ReactNode; /** (the page's own streamed note: "Is this about one child?", or that the check was not complete) */ /** a real business and sending to real parents is not available yet */ realOff: boolean; /** the API's own answer: real sending is switched on (preview.sending_on) */ sendingOn: boolean; canSend: boolean; approve: Approve }) {
  const router = useRouter();
  const t = (k: string, v?: Record<string, string | number>) => say(words, k, v);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [mfa, setMfa] = React.useState(false);
  // Send waits for the check of the names (the streamed note says when it is done), and opens anyway after 8 seconds
  const [checked, setChecked] = React.useState(!nameCheck);
  const [waited, setWaited] = React.useState(false);
  React.useEffect(() => {
    if (!nameCheck || checked) return;
    const id = setTimeout(() => setWaited(true), NAME_CHECK_WAIT_MS);
    return () => clearTimeout(id);
  }, [nameCheck, checked]);
  const checking = nameCheck && !checked && !waited;
  const unchecked = nameCheck && !checked && waited;
  const nameCtx = React.useMemo(() => ({ done: () => setChecked(true) }), []);
  const [kept, setKept] = React.useState<{ skipped: number } | null>(null);
  React.useEffect(() => {
    try {
      const raw = JSON.parse(sessionStorage.getItem(`msg:${campaignId}`) ?? "null") as { skipped: number } | null;
      // eslint-disable-next-line react-hooks/set-state-in-effect
      if (raw) setKept(raw); // (what the form kept in this browser, read after the first paint: the class name and how many were skipped)
    } catch {
      // (nothing kept: the page still says everything that matters)
    }
  }, [campaignId]);
  // the saved steps, as the server read them just now: the ones whose time has gone by are never sent
  const tomorrow = addDays(today, 1);
  const open = saved.filter((s) => !s.past);
  const first = open[0] ?? null;
  // the first time has gone by but a later one has not (the reminder): said BEFORE the press, so nobody expects the first message
  const firstGone = kind !== "fee_due" && saved.length > 1 && saved[0]?.past && first ? saved[0] : null;
  const goes = (() => {
    if (kind === "fee_due") return t("msf.goes.fee", { time: times[times.length - 1] ?? "" });
    if (!first) return t("msf.c.passed");
    return first.day === today ? t("msf.goes.today", { time: clock12(first.time) }) : first.day === tomorrow ? t("msf.goes.tomorrow", { time: clock12(first.time) }) : t("msf.goes.day", { day: dayWords(lang, first.day), time: clock12(first.time) });
  })();
  const once = kind === "fee_due" ? (times.length > 1 ? t("msf.c.once.fee") : "") : open.length > 1 ? t("msf.c.once", { day: dayWords(lang, open[1].day) }) : "";
  const to = kind === "fee_due" ? t("msf.who.fee.short") : toClass ? toClass : t("msf.who.all");
  const blocked = issues.length > 0 || parents === 0 || toProblem !== null || checking || (kind !== "fee_due" && !first);
  const send = async () => {
    setBusy(true);
    setError(null);
    setMfa(false);
    const out = await approve(campaignId, sha).catch(() => ({ ok: false as const, error: t("today.err.generic"), mfa: undefined }));
    if (out.ok) return router.push(`${base}/announcements/${campaignId}${out.past ? `?past=${out.past}` : ""}`);
    setBusy(false);
    setError(out.error);
    setMfa(out.mfa === true);
  };
  return (
    <div data-screen="message-confirm" className="flex flex-col gap-5">
      <h1 className="font-display text-[26px] font-semibold leading-[1.15] md:text-4xl md:leading-[1.1]">{t("msf.c.title")}</h1>
      <p className="text-base text-muted">{t("msf.c.sub")}</p>
      <section className="flex flex-col gap-2 rounded-xl border border-line bg-surface p-4" data-part="summary">
        <p className="m-0 text-lg font-semibold" data-part="parents">{t("msf.c.parents", { n: parents })}</p>
        {kept && kept.skipped > 0 ? <p className="m-0 text-base text-muted" data-part="skipped">{t("msf.c.skipped", { n: kept.skipped })}</p> : null}
        {kind === "fee_due" ? <p className="m-0 text-base text-muted" data-part="fee-note">{t("msf.c.fee.note")}</p> : null}
        <p className="m-0 text-base" data-part="to"><span className="font-semibold">{t("msf.c.to")}: </span>{toProblem === "retry" ? t("msf.c.class.retry") : toProblem === "gone" ? t("msf.c.class.unknown") : to}</p>
        <p className="m-0 text-base" data-part="when"><span className="font-semibold">{t("msf.c.when")}: </span>{goes}{once ? ` ${once}` : ""}</p>
      </section>
      <section aria-labelledby="mc-text" className="flex flex-col gap-2">
        <h2 id="mc-text" className="font-display text-lg font-bold">{t("msf.c.text")}</h2>
        {bodies.map((b, i) => (<div key={i} data-part="msg-bubble" className="max-w-xl p-4 text-base leading-relaxed [overflow-wrap:anywhere]">{b}</div>))}
      </section>
      {issues.length > 0 ? <p role="alert" data-part="issues" className={errorLine}>{t("msf.c.fix", { why: issues.join(" ") })}</p> : null}
      <NameCheckContext.Provider value={nameCtx}>{nameNote}</NameCheckContext.Provider>
      {checking ? <p role="status" data-part="name-checking" className="m-0 text-base text-muted">{t("msf.c.name.checking")}</p> : null}
      {unchecked ? <p role="note" data-part="name-unchecked" className="rounded-lg border border-line bg-surface-2 p-3 text-base">{t("msf.c.name.partial")}</p> : null}
      {firstGone ? <p role="note" data-part="first-gone" className="rounded-lg border border-line bg-surface-2 p-3 text-base">{t("msf.c.firstgone", { day: dayWords(lang, firstGone.day), time: clock12(firstGone.time), next: dayWords(lang, first?.day ?? firstGone.day), nexttime: clock12(first?.time ?? firstGone.time) })}</p> : null}
      {realOff ? <p role="note" data-part="real-off" className="rounded-lg border border-line bg-surface-2 p-3 text-base">{t("msg.real.off")}</p> : !sendingOn && !demo ? <p role="note" data-part="sending-off" className="rounded-lg border border-line bg-surface-2 p-3 text-base">{t("camp.ap.switchoff.now")}</p> : null}
      {parents === 0 ? <p role="note" className="text-base">{t("msf.c.none")}</p> : null}
      {error ? (
        <p role="alert" className={errorLine}>
          {error}
          {mfa ? <> <Link href="/app/security" className="font-semibold underline">{t("today.err.mfa.link")}</Link></> : null}
        </p>
      ) : null}
      <div className="flex flex-wrap items-center gap-3">
        {canSend ? (
          <button type="button" data-part="send" disabled={busy || blocked} onClick={() => void send()} className={`${primary} min-h-11`}>{demo ? t("msf.c.send.demo") : t("msf.c.send", { n: parents })}</button>
        ) : (
          <p className="m-0 text-base text-muted">{t("msf.c.owner")}</p>
        )}
        <Link href={`${base}/announcements/new?kind=${kind}&from=${campaignId}`} data-part="change" className="inline-flex min-h-11 items-center rounded-md border border-line px-4 text-base font-semibold">{t("msf.c.change")}</Link>
      </div>
    </div>
  );
}
