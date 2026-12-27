import Link from "next/link";

import type { BlockerRef, Morning, NumberKey } from "@/lib/today-morning/types";

import { cardBox } from "../../Card";
import { btnQuiet } from "../../ui";
import { makeT, type Words } from "../../words";

const LOCALE: Record<string, string> = { en: "en-IN", te: "te-IN", hi: "hi-IN", kn: "kn-IN" };
/** A time of today in India time, in the person's language: "10:30 am". */
export function clockOf(iso: string, lang: string): string {
  return new Intl.DateTimeFormat(LOCALE[lang] ?? "en-IN", { timeZone: "Asia/Kolkata", hour: "numeric", minute: "2-digit", hour12: true }).format(new Date(iso));
}

const SHOWN: readonly NumberKey[] = ["calls_answered", "calls_missed", "new_enquiries", "visits_booked"];
const REF_PATH: Record<BlockerRef, string> = { ai_team: "/ai-team", phone_numbers: "/phone-number", whatsapp: "/lead-sources?tool=whatsapp" };
const HEADS_PATH = { credits_low: "/billing", tool_disconnected: "/connectors", template_needs_change: "/chats/templates", quiet_hours: null } as const;

/**
 * Today, the morning part (C1's today-morning.md): what stands in the way (each with the button that opens the page that fixes it), the numbers of the day with yesterday's beside each, what is coming up today, the credits.
 * WhatsApp numbers are drawn only when there is something to say (WhatsApp is set up with you, so a row of zeros would suggest it is running). A value the API does not send is not drawn; nothing is estimated. Server markup, no script.
 */
export function MorningSection({ morning, words, base, lang }: { morning: Morning; words: Words; base: string; lang: string }) {
  const t = makeT(words);
  const whatsapp = morning.numbers.whatsapp_sent;
  const waiting = morning.whatsappWaiting ?? 0;
  const keys: NumberKey[] = [...SHOWN.filter((k) => morning.numbers[k]), ...(whatsapp && (whatsapp.today > 0 || whatsapp.yesterday > 0) ? (["whatsapp_sent"] as const) : [])];
  const notes = [
    ...morning.blockers.map((b) => ({ id: `b-${b.key}`, text: t(`tm.b.${b.key}`), href: b.ref ? `${base}${REF_PATH[b.ref]}` : null, go: b.ref ? t(`tm.go.${b.ref}`) : null })),
    ...morning.headsUp.map((h) => ({ id: `h-${h.kind}`, text: t(`tm.h.${h.kind}`), href: HEADS_PATH[h.kind] ? `${base}${HEADS_PATH[h.kind]}` : null, go: h.kind === "credits_low" ? t("tm.go.credits") : HEADS_PATH[h.kind] ? t("tm.go.look") : null })),
  ];
  if (notes.length === 0 && keys.length === 0 && morning.comingUp.length === 0 && morning.credits === null) return null;
  return (
    <section data-part="morning" aria-labelledby="tm-h" className="order-1 mt-4 flex min-w-0 flex-col gap-4">
      <h2 id="tm-h" className="sr-only">{t("tm.title")}</h2>
      {notes.length > 0 ? (
        <ul data-part="morning-notes" className="m-0 flex list-none flex-col gap-2 p-0">
          {notes.map((n) => (
            <li key={n.id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-xl border border-line bg-surface-2 px-4 py-2.5 text-[15px] text-ink">
              <span className="min-w-0 flex-1">{n.text}</span>
              {n.href && n.go ? <Link href={n.href} className={btnQuiet}>{n.go}</Link> : null}
            </li>
          ))}
        </ul>
      ) : null}
      <div className="grid min-w-0 gap-4 lg:grid-cols-[1.25fr_1fr]">
        {keys.length > 0 ? (
          <section aria-label={t("tm.numbers")} className={`${cardBox} flex flex-col gap-3`}>
            <h3 className="m-0 text-[17px] font-bold text-ink">{t("tm.numbers")}</h3>
            <ul data-part="morning-numbers" className="m-0 grid list-none grid-cols-2 gap-3 p-0 sm:grid-cols-4">
              {keys.map((k) => {
                const p = morning.numbers[k] as { today: number; yesterday: number };
                return (
                  <li key={k} data-number={k} className="flex flex-col rounded-lg border border-line bg-surface px-3 py-2.5">
                    <span className="font-display text-3xl font-extrabold leading-none tabular-nums text-ink">{p.today}</span>
                    <span className="mt-1 text-[14px] font-semibold text-ink">{t(`tm.n.${k}`)}</span>
                    <span className="text-[13px] text-muted">{t("tm.yesterday", { n: p.yesterday })}</span>
                  </li>
                );
              })}
            </ul>
            {waiting > 0 ? <p data-part="morning-waiting" className="m-0 text-[15px] font-semibold text-ink">{t("tm.waiting", { n: waiting })}</p> : null}
            {morning.credits !== null ? (
              <p data-part="morning-credits" className="m-0 flex flex-wrap items-center gap-x-3 gap-y-1 text-[15px] text-muted">
                <span>{t("tm.credits", { n: morning.credits })}</span>
                <Link href={`${base}/billing`} className="inline-flex min-h-9 max-md:min-h-11 items-center rounded-md border border-edge bg-surface px-3 text-[13px] font-semibold text-ink no-underline hover:bg-surface-2">{t("tm.go.credits")}</Link>
              </p>
            ) : null}
          </section>
        ) : null}
        <section aria-label={t("tm.coming")} data-part="morning-coming" className={`${cardBox} flex flex-col gap-2`}>
          <h3 className="m-0 text-[17px] font-bold text-ink">{t("tm.coming")}</h3>
          {morning.comingUp.length === 0 ? (
            <p className="m-0 text-[15px] text-muted">{t("tm.coming.none")}</p>
          ) : (
            <ul className="m-0 flex list-none flex-col divide-y divide-line p-0">
              {morning.comingUp.map((c, i) => (
                <li key={`${c.at}-${i}`} data-coming={c.kind} className="flex items-baseline justify-between gap-3 py-2 text-[15px]">
                  <span className="min-w-0 text-ink">
                    <b className="font-semibold">{t(`tm.k.${c.kind}`)}</b>
                    {c.who ? ` · ${c.who}` : ""}
                  </span>
                  <span className="shrink-0 tabular-nums text-muted">{clockOf(c.at, lang)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </section>
  );
}
