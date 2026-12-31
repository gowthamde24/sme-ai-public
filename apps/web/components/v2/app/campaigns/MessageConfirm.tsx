"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import { dayText } from "../date-words";
import { say, type TodayWords } from "../today/today-words";
import { errorLine, primary } from "../visits/styles";
import { clock12, indiaClock, plan, type Fields, type MessageKind, type When } from "./school-message";

type Approve = (campaignId: string, samplesSha256: string) => Promise<{ ok: true } | { ok: false; error: string; mfa?: boolean }>;
const dayWords = (lang: string, d: string) => dayText(lang, Number(d.slice(0, 4)), Number(d.slice(5, 7)), Number(d.slice(8, 10)), { month: "long", year: true });

/**
 * The one page before a message goes (31 Dec 2026): how many parents get it, when, and the message exactly as they read it, then "Send to N parents" (a demo business: "Try it, nothing is really sent"). Only the Owner sends (the API asks for the second code); everyone else reads it.
 * "Change" opens the form again with the answers kept in this browser. Anything that stands in the way is said in plain words and the button waits.
 */
export function MessageConfirm({ base, words, campaignId, kind, lang, parents, bodies, times, sha, issues, demo, canSend, approve }: { base: string; words: TodayWords; campaignId: string; kind: MessageKind; lang: string; parents: number; bodies: readonly string[]; times: readonly string[]; sha: string; issues: readonly string[]; demo: boolean; canSend: boolean; approve: Approve }) {
  const router = useRouter();
  const t = (k: string, v?: Record<string, string | number>) => say(words, k, v);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  // (the India clock is read in the browser after the first paint, so the server and the browser draw the same first page)
  const [clock, setClock] = React.useState<{ day: string; minutes: number } | null>(null);
  const [kept, setKept] = React.useState<{ fields: Fields; when: When; skipped: number; className?: string } | null>(null);
  React.useEffect(() => {
    try {
      const raw = JSON.parse(sessionStorage.getItem(`msg:${campaignId}`) ?? "null") as { fields: Fields; when: When; skipped: number; className?: string } | null;
      // eslint-disable-next-line react-hooks/set-state-in-effect
      if (raw) { setKept(raw); setClock(indiaClock()); } // (what the form kept in this browser: read after the first paint)
    } catch {
      // (nothing kept: the times of the steps are shown)
    }
  }, [campaignId]);
  const kp = kept && clock && kind !== "fee_due" ? plan(kind, kept.fields, kept.when, clock) : null;
  const goes = (() => {
    if (kind === "fee_due") return t("msf.goes.fee", { time: times[times.length - 1] ?? "" });
    if (kp) return kp.firstDay === clock?.day ? t("msf.goes.today", { time: clock12(kp.firstTime) }) : kp.tomorrow ? t("msf.goes.tomorrow", { time: clock12(kp.firstTime) }) : t("msf.goes.day", { day: dayWords(lang, kp.firstDay), time: clock12(kp.firstTime) });
    return times.map((x) => x).join(", ");
  })();
  const once = kind === "fee_due" ? (times.length > 1 ? t("msf.c.once.fee") : "") : kp?.reminderDay ? t("msf.c.once", { day: dayWords(lang, kp.reminderDay) }) : "";
  const to = kind === "fee_due" ? t("msf.who.fee.short") : kept?.className ? kept.className : t("msf.who.all");
  const blocked = issues.length > 0 || parents === 0;
  const send = async () => {
    setBusy(true);
    setError(null);
    const out = await approve(campaignId, sha).catch(() => ({ ok: false as const, error: t("today.err.generic"), mfa: undefined }));
    if (out.ok) return router.push(`${base}/announcements/${campaignId}`);
    setBusy(false);
    setError(out.error);
  };
  return (
    <div data-screen="message-confirm" className="flex flex-col gap-5">
      <h1 className="font-display text-[26px] font-semibold leading-[1.15] md:text-4xl md:leading-[1.1]">{t("msf.c.title")}</h1>
      <p className="text-base text-muted">{t("msf.c.sub")}</p>
      <section className="flex flex-col gap-2 rounded-xl border border-line bg-surface p-4" data-part="summary">
        <p className="m-0 text-lg font-semibold" data-part="parents">{t("msf.c.parents", { n: parents })}</p>
        {kept && kept.skipped > 0 ? <p className="m-0 text-base text-muted" data-part="skipped">{t("msf.c.skipped", { n: kept.skipped })}</p> : null}
        <p className="m-0 text-base" data-part="to"><span className="font-semibold">{t("msf.c.to")}: </span>{to}</p>
        <p className="m-0 text-base" data-part="when"><span className="font-semibold">{t("msf.c.when")}: </span>{goes}{once ? ` ${once}` : ""}</p>
      </section>
      <section aria-labelledby="mc-text" className="flex flex-col gap-2">
        <h2 id="mc-text" className="font-display text-lg font-bold">{t("msf.c.text")}</h2>
        {bodies.map((b, i) => (<div key={i} data-part="msg-bubble" className="max-w-xl p-4 text-base leading-relaxed [overflow-wrap:anywhere]">{b}</div>))}
      </section>
      {issues.length > 0 ? <p role="alert" data-part="issues" className={errorLine}>{t("msf.c.fix", { why: issues.join(" ") })}</p> : null}
      {parents === 0 ? <p role="note" className="text-base">{t("msf.c.none")}</p> : null}
      {error ? <p role="alert" className={errorLine}>{error}</p> : null}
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
