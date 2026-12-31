"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import type { ProgrammeOut } from "@contracts/education";

import { dayText } from "../date-words";
import { say, type TodayWords } from "../today/today-words";
import { errorLine, label, primary } from "../visits/styles";
import { EMPTY, INFO_MAX, QUESTIONS, bubble, check, clock12, compose, plan, type Fields, type Lang, type MessageKind, type Problems, type When } from "./school-message";

type Prepared = { ok: true; campaignId: string; added: number; skipped: number } | { ok: false; error: string; field?: keyof Fields };
export type PrepareAction = (campaignId: string, input: { kind: MessageKind; fields: Fields; when: When; audience: { mode: "all" | "class"; programmeId: string; groupId: string } }) => Promise<Prepared>;
export const LANG_NAMES: Record<Lang, string> = { en: "English", te: "తెలుగు", hi: "हिन्दी", kn: "ಕನ್ನಡ" };
const REMIND_KINDS: readonly MessageKind[] = ["exam", "event", "ptm", "fee_due"];
const box = "w-full min-h-11 rounded-md border border-line bg-surface px-3 text-base";

/** India today and the minutes since midnight, read in the browser (the schedule sentence is about the person's own clock). */
function indiaNow(): { day: string; minutes: number } {
  const p = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(new Date());
  const g = (t: string) => p.find((x) => x.type === t)?.value ?? "0";
  return { day: `${g("year")}-${g("month")}-${g("day")}`, minutes: Number(g("hour")) * 60 + Number(g("minute")) };
}
const dayWords = (lang: string, d: string) => dayText(lang, Number(d.slice(0, 4)), Number(d.slice(5, 7)), Number(d.slice(8, 10)), { month: "long", year: true });

/**
 * One simple form for a school's message (31 Dec 2026): what to tell (only the questions of that kind), who gets it, when it goes, and, beside it (below on a phone), the message exactly as a parent reads it. Nothing technical: no template, no steps, no name (it is made here).
 * "Check and send" makes the message on the server from these answers and opens the page where the Owner reads it once more and sends it. Nothing is sent from this page.
 */
export function SchoolMessageForm({ base, words, kind, programmes, school, lang, campaignId, action, fromId = null }: { base: string; words: TodayWords; kind: MessageKind; programmes: readonly ProgrammeOut[]; school: string; lang: Lang; campaignId: string; action: PrepareAction; /** "Change" from the confirm page: the answers kept in this browser under that message are put back */ fromId?: string | null }) {
  const router = useRouter();
  const [f, setF] = React.useState<Fields>(EMPTY);
  const [when, setWhen] = React.useState<When>({ mode: "day", day: "", time: "10:00", remind: false });
  const [aud, setAud] = React.useState({ mode: "all" as "all" | "class", programmeId: programmes[0]?.id ?? "", groupId: "" });
  const [shown, setShown] = React.useState<Lang>(lang);
  const [errors, setErrors] = React.useState<Problems>({});
  const [failed, setFailed] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [now, setNow] = React.useState<{ day: string; minutes: number } | null>(null);
  // (the clock is read in the browser after the first paint, so the server and the browser draw the same first page)
  // eslint-disable-next-line react-hooks/set-state-in-effect
  React.useEffect(() => setNow(indiaNow()), []);
  React.useEffect(() => {
    if (!fromId) return;
    try {
      const kept = JSON.parse(sessionStorage.getItem(`msg:${fromId}`) ?? "null") as { kind: MessageKind; fields: Fields; when: When; audience: typeof aud } | null;
      if (kept && kept.kind === kind) {
        // (the answers kept in this browser by the page before are put back after the first paint)
        // eslint-disable-next-line react-hooks/set-state-in-effect
        setF({ ...EMPTY, ...kept.fields });
        setWhen(kept.when);
        setAud(kept.audience);
      }
    } catch {
      // (nothing kept: an empty form)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fromId]);
  const set = (k: keyof Fields) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF((x) => ({ ...x, [k]: e.target.value }));
  const fee = kind === "fee_due";
  const prog = programmes.find((p) => p.id === aud.programmeId);
  const group = prog?.groups.find((g) => g.id === aud.groupId);
  const className = fee || aud.mode === "all" ? "" : group ? `${prog?.name} ${group.label}` : (prog?.name ?? "");
  const students = aud.mode === "all" ? programmes.reduce((n, p) => n + p.students, 0) : (group?.students ?? prog?.students ?? 0);
  const t = (k: string, v?: Record<string, string | number>) => say(words, k, v);
  const labelOf = (k: keyof Fields) => words[`msf.f.${k}.${kind}`] ?? (k === "last" && kind === "holiday" ? t("msf.f.last.holiday") : t(`msf.f.${k}`));

  const p = React.useMemo(() => (now ? plan(kind, f, { ...when, mode: fee ? "day" : when.mode }, now) : null), [now, kind, f, when, fee]);
  const goes = (() => {
    if (fee) return t("msf.goes.fee", { time: clock12(p?.firstTime ?? when.time) });
    if (!p || !now) return "";
    if (p.firstDay === now.day) return t("msf.goes.today", { time: clock12(p.firstTime) });
    if (p.tomorrow) return t("msf.goes.tomorrow", { time: clock12(p.firstTime) });
    return t("msf.goes.day", { day: dayWords(lang, p.firstDay), time: clock12(p.firstTime) });
  })();
  const ready = Object.keys(check(kind, f)).length === 0;
  const text = ready || kind === "fee_due" ? bubble(compose(kind, f, shown, className), school, fee ? { amount: "₹4,500", due: dayWords(shown, "2027-01-10") } : undefined) : null;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const problems = check(kind, f);
    if (!fee && when.mode === "day" && !/^\d{4}-\d{2}-\d{2}$/.test(when.day)) (problems as Record<string, string>).first = problems.first ?? "day";
    setErrors(problems);
    if (Object.keys(problems).length > 0 || (!fee && when.mode === "day" && when.day === "")) return setFailed(t("msf.f.err"));
    setBusy(true);
    setFailed(null);
    const out = await action(campaignId, { kind, fields: f, when, audience: aud }).catch(() => ({ ok: false as const, error: t("today.err.generic"), field: undefined }));
    if (!out.ok) {
      setBusy(false);
      if (out.field) setErrors({ [out.field]: "required" });
      return setFailed(out.error);
    }
    try {
      sessionStorage.setItem(`msg:${out.campaignId}`, JSON.stringify({ kind, fields: f, when, audience: aud, added: out.added, skipped: out.skipped }));
    } catch {
      // (a browser that keeps nothing: the confirm page still works)
    }
    router.push(`${base}/announcements/${out.campaignId}/send`);
  };
  const bad = (k: keyof Fields) => (errors[k] ? <p role="alert" className={errorLine}>{t(`msf.err.${errors[k]}`)}</p> : null);

  return (
    <form onSubmit={submit} noValidate data-screen="school-message" className="flex flex-col gap-5">
      <p><Link href={`${base}/announcements`} className="inline-flex min-h-11 items-center text-base font-semibold text-brand-text hover:underline">{t("msg.title")}</Link></p>
      <h1 className="font-display text-[26px] font-semibold leading-[1.15] md:text-4xl md:leading-[1.1]">{t(`msf.title.${kind}`)}</h1>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,24rem)]">
        <div className="flex flex-col gap-6">
          {QUESTIONS[kind].length > 0 ? (
            <section aria-labelledby="msf-p1" className="flex flex-col gap-3">
              <h2 id="msf-p1" className="font-display text-lg font-bold">{t("msf.p1")}</h2>
              {QUESTIONS[kind].map((k) => (
                <div key={k} className="flex flex-col gap-1">
                  <label htmlFor={`msf-${k}`} className={label}>{labelOf(k)}</label>
                  {k === "note" && kind === "info" ? (
                    <>
                      <textarea id={`msf-${k}`} value={f.note} onChange={set(k)} rows={4} aria-invalid={!!errors[k]} className={`${box} py-2`} />
                      <p className="text-sm text-muted" data-part="count">{t("msf.f.count", { n: f.note.length, max: INFO_MAX })}</p>
                    </>
                  ) : (
                    <input id={`msf-${k}`} type={k === "first" || k === "last" ? "date" : k === "time" ? "time" : "text"} value={f[k]} onChange={set(k)} placeholder={k === "title" ? words[`msf.f.ph.${kind}`] : undefined} aria-invalid={!!errors[k]} className={box} />
                  )}
                  {bad(k)}
                </div>
              ))}
            </section>
          ) : null}

          <section aria-labelledby="msf-p2" className="flex flex-col gap-3">
            <h2 id="msf-p2" className="font-display text-lg font-bold">{t("msf.p2")}</h2>
            {fee ? (
              <p className="text-base" data-part="who-fee">{t("msf.who.fee")}</p>
            ) : (
              <>
                <fieldset className="flex flex-wrap gap-3">
                  {(["all", "class"] as const).map((m) => (
                    <label key={m} className={`inline-flex min-h-11 items-center gap-2 rounded-md border px-4 text-base font-semibold ${aud.mode === m ? "border-brand-text text-brand-text" : "border-line"}`}>
                      <input type="radio" name="msf-who" checked={aud.mode === m} onChange={() => setAud((a) => ({ ...a, mode: m }))} />
                      {t(`msf.who.${m}`)}
                    </label>
                  ))}
                </fieldset>
                {aud.mode === "class" ? (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div className="flex flex-col gap-1">
                      <label htmlFor="msf-class" className={label}>{t("msf.who.pick")}</label>
                      <select id="msf-class" value={aud.programmeId} onChange={(e) => setAud({ mode: "class", programmeId: e.target.value, groupId: "" })} className={box}>
                        {programmes.map((x) => (<option key={x.id} value={x.id}>{x.name}</option>))}
                      </select>
                    </div>
                    {prog && prog.groups.length > 0 ? (
                      <div className="flex flex-col gap-1">
                        <label htmlFor="msf-section" className={label}>{t("msf.who.section")}</label>
                        <select id="msf-section" value={aud.groupId} onChange={(e) => setAud((a) => ({ ...a, groupId: e.target.value }))} className={box}>
                          <option value="">{t("msf.who.section.all")}</option>
                          {prog.groups.map((g) => (<option key={g.id} value={g.id}>{g.label}</option>))}
                        </select>
                      </div>
                    ) : null}
                  </div>
                ) : null}
                <p className="text-base text-muted" data-part="who-count">{t("msf.who.count", { n: students })}</p>
              </>
            )}
          </section>

          <section aria-labelledby="msf-p3" className="flex flex-col gap-3">
            <h2 id="msf-p3" className="font-display text-lg font-bold">{t("msf.p3")}</h2>
            {fee ? null : (
              <fieldset className="flex flex-wrap gap-3">
                {(["now", "day"] as const).map((m) => (
                  <label key={m} className={`inline-flex min-h-11 items-center gap-2 rounded-md border px-4 text-base font-semibold ${when.mode === m ? "border-brand-text text-brand-text" : "border-line"}`}>
                    <input type="radio" name="msf-when" checked={when.mode === m} onChange={() => setWhen((w) => ({ ...w, mode: m }))} />
                    {t(`msf.when.${m}`)}
                  </label>
                ))}
              </fieldset>
            )}
            {fee || when.mode === "day" ? (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {fee ? null : (
                  <div className="flex flex-col gap-1">
                    <label htmlFor="msf-day" className={label}>{t("msf.when.day.label")}</label>
                    <input id="msf-day" type="date" value={when.day} onChange={(e) => setWhen((w) => ({ ...w, day: e.target.value }))} className={box} />
                  </div>
                )}
                <div className="flex flex-col gap-1">
                  <label htmlFor="msf-when-time" className={label}>{t("msf.when.time")}</label>
                  <input id="msf-when-time" type="time" value={when.time} onChange={(e) => setWhen((w) => ({ ...w, time: e.target.value }))} className={box} />
                </div>
              </div>
            ) : null}
            {REMIND_KINDS.includes(kind) ? (
              <label className="inline-flex min-h-11 items-center gap-2 text-base">
                <input type="checkbox" checked={when.remind} onChange={(e) => setWhen((w) => ({ ...w, remind: e.target.checked }))} className="size-5" />
                {t("msf.when.remind")}
              </label>
            ) : null}
            {goes ? <p className="text-base font-semibold" data-part="goes">{goes}</p> : null}
            {when.remind && p?.reminderDay ? <p className="text-base text-muted" data-part="goes-remind">{t("msf.goes.remind", { day: dayWords(lang, p.reminderDay) })}</p> : null}
            {when.remind && fee ? <p className="text-base text-muted" data-part="goes-remind">{t("msf.goes.remind.fee")}</p> : null}
          </section>

          {failed ? <p role="alert" className={errorLine}>{failed}</p> : null}
          <div><button type="submit" disabled={busy} className={`${primary} min-h-11`}>{busy ? t("msf.working") : t("msf.check")}</button></div>
        </div>

        <aside aria-labelledby="msf-bubble" className="flex flex-col gap-3 lg:sticky lg:top-4 lg:self-start" data-part="bubble-card">
          <h2 id="msf-bubble" className="font-display text-lg font-bold">{t("msf.bubble.title")}</h2>
          <div role="tablist" aria-label={t("msf.bubble.title")} className="flex flex-wrap gap-2">
            {(lang === "en" ? ["en"] : [lang, "en"]).map((l) => (
              <button key={l} type="button" role="tab" aria-selected={shown === l} onClick={() => setShown(l as Lang)} className={`min-h-11 rounded-md border px-4 text-base font-semibold ${shown === l ? "border-brand-text text-brand-text" : "border-line"}`}>{LANG_NAMES[l as Lang]}</button>
            ))}
          </div>
          <div data-part="bubble" className="rounded-2xl rounded-tl-sm bg-green-bg p-4 text-base leading-relaxed text-ink [overflow-wrap:anywhere]">
            {text ?? <span className="text-muted">{t("msf.bubble.fill")}</span>}
          </div>
        </aside>
      </div>
    </form>
  );
}
