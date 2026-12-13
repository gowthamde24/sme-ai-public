import { ChevronLeft } from "lucide-react";
import Link from "next/link";

import { pageH1, pageSub, pillBrand, pillNeutral, surface } from "@/components/v2/app/ui";
import type { AppKey, AppT } from "@/i18n/app";
import type { Lang } from "@/i18n/lang";
import { HELP_TOPICS, type HelpItem, type HelpTicket } from "@/lib/api/help-tickets";

import { HelpReplyForm, NewHelpForm, type HelpFormWords } from "./help-forms";

/**
 * "Get help" (docs/contracts/help-tickets.md): the shop's questions to us and our answers, inside the app. The list (newest activity first) with a form for a new question; one question with its messages and
 * "Write again" (not on a closed one). The shop's words are "You", ours are the team's, never a staff member's name; internal notes never arrive here.
 */
const k = (s: string) => s as AppKey;
const day = (iso: string, lang: Lang) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : new Intl.DateTimeFormat(`${lang}-IN`, { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }).format(d);
};

export function helpFormWords(t: AppT): HelpFormWords {
  const errors: Record<string, string> = {};
  for (const e of ["invalid", "forbidden", "closed", "too_many", "sensitive", "rate_limited", "unavailable", "down"]) errors[e] = t(k(`help.req.err.${e}`));
  return { topic: t("help.req.topic"), topics: HELP_TOPICS.map((x) => ({ value: x, label: t(k(`help.req.topic.${x}`)) })), message: t("help.req.message"), hint: t("help.req.hint"), send: t("help.req.send"), sending: t("help.req.sending"), sent: t("help.req.sent"), errors };
}

const statePill = (s: HelpItem["state"]) => (s === "answered" ? pillBrand : pillNeutral);

export function HelpRequestList({ items, t, lang, base, action }: { items: HelpItem[]; t: AppT; lang: Lang; base: string; action: (topic: string, message: string) => Promise<import("@/app/app/tenants/[tenantId]/help/help-actions").HelpAnswer> }) {
  return (
    <div data-screen="help-requests" className="mx-auto flex max-w-3xl flex-col gap-6">
      <Link href={`${base}/help`} className="inline-flex min-h-11 items-center gap-1 text-base font-semibold text-brand-text">
        <ChevronLeft className="size-5" aria-hidden="true" />
        {t("help.back")}
      </Link>
      <header>
        <h1 className={`${pageH1} mt-0`}>{t("help.req.title")}</h1>
        <p className={pageSub}>{t("help.req.card.d")}</p>
      </header>
      <section aria-labelledby="help-new-h" className={surface}>
        <h2 id="help-new-h" className="m-0 mb-3 text-lg font-bold text-ink">{t("help.req.new")}</h2>
        <NewHelpForm words={helpFormWords(t)} action={action} base={base} />
      </section>
      {items.length === 0 ? (
        <p className="m-0 text-base text-muted" data-part="help-none">{t("help.req.none")}</p>
      ) : (
        <ul className="m-0 grid list-none gap-3 p-0" data-part="help-list">
          {items.map((x) => (
            <li key={x.id}>
              <Link href={`${base}/help/requests/${x.id}`} className={`${surface} flex flex-wrap items-center justify-between gap-2 hover:bg-surface-2`}>
                <span className="text-base font-semibold text-ink">{t(k(`help.req.topic.${x.topic}`))}</span>
                <span className={statePill(x.state)}>{t(k(`help.req.state.${x.state}`))}</span>
                <span className="basis-full text-sm text-muted">{t("help.req.last", { date: day(x.lastMessageAt, lang) })}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function HelpThread({ ticket, t, lang, base, action }: { ticket: HelpTicket; t: AppT; lang: Lang; base: string; action: (message: string) => Promise<import("@/app/app/tenants/[tenantId]/help/help-actions").HelpAnswer> }) {
  return (
    <article data-screen="help-request" className="mx-auto flex max-w-3xl flex-col gap-6">
      <Link href={`${base}/help/requests`} className="inline-flex min-h-11 items-center gap-1 text-base font-semibold text-brand-text">
        <ChevronLeft className="size-5" aria-hidden="true" />
        {t("help.req.back")}
      </Link>
      <header className="flex flex-wrap items-center gap-3">
        <h1 className={`${pageH1} m-0`}>{t(k(`help.req.topic.${ticket.topic}`))}</h1>
        <span className={statePill(ticket.state)}>{t(k(`help.req.state.${ticket.state}`))}</span>
      </header>
      <ol className="m-0 grid list-none gap-3 p-0" data-part="help-messages">
        {ticket.messages.map((m) => (
          <li key={m.id} data-from={m.from} className={`${surface} ${m.from === "shop" ? "sm:ml-12" : "sm:mr-12 border-brand-edge"}`}>
            <p className="m-0 flex flex-wrap items-baseline justify-between gap-2 text-sm">
              <b className="text-ink">{m.from === "shop" ? t("help.req.you") : t("help.req.us")}</b>
              <span className="text-muted">{day(m.at, lang)}</span>
            </p>
            <p className="m-0 mt-2 whitespace-pre-line text-base text-ink">{m.body}</p>
          </li>
        ))}
      </ol>
      {ticket.state === "closed" ? (
        <p className="m-0 text-base text-muted" data-part="help-closed">
          {t("help.req.closedNote")} <Link href={`${base}/help/requests`} className="font-semibold text-brand-text underline underline-offset-4">{t("help.req.new")}</Link>
        </p>
      ) : (
        <section aria-labelledby="help-again-h" className={surface}>
          <h2 id="help-again-h" className="m-0 mb-3 text-lg font-bold text-ink">{t("help.req.again")}</h2>
          <HelpReplyForm words={helpFormWords(t)} action={action} />
        </section>
      )}
    </article>
  );
}
