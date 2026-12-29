import { Mail, MessageCircle } from "lucide-react";
import Link from "next/link";

import { MinutesBilled } from "@/components/v2/site/PlanDetails";
import { EmailAddress } from "@/components/v2/site/EmailAddress";
import { JsonLd, faqLd } from "@/components/v2/site/JsonLd";
import { emailWords } from "@/components/v2/site/email-words";
import { HelpSearch, type HelpItem } from "@/components/v2/site/public/HelpSearch";
import { Dot, PubBody, PubHead, Steps, subHead } from "@/components/v2/site/public/parts";
import { TalkForm } from "@/components/v2/site/public/LazyTalkForm";
import type { TalkWords } from "@/components/v2/site/public/TalkForm";
import { btnPrimary, btnSecondary } from "@/components/v2/site/ui";
import { PriceCards } from "@/components/v2/site/v9/price-cards";
import { FaqClient } from "@/components/v2/site/v9/lazy";
import type { PubKey, PubT } from "@/i18n/public";
import { fillPlain } from "@/i18n/fill";
import type { SiteLang } from "@/i18n/lang";
import type { SiteT } from "@/i18n/site";
import { turnstileSiteKey } from "@/lib/security/turnstile";
import { articleBySlug, articleKeys, HELP_ARTICLES, INCIDENTS, pubVars, TALK_TIMES, TALK_TYPES } from "@/lib/public/data";
import type { TalkAction } from "@/lib/public/demo";
import { overall, type Health } from "@/lib/public/health";
import { startEntry } from "@/lib/site/entry";
import { ADDRESSES } from "@/lib/site/business";
import { siteReplyPrice } from "@/lib/screens/flag";
import { siteWhatsappHref } from "@/lib/site/whatsapp";
import { talkMode } from "@/lib/public/talk-mode";
import { sitePath } from "@/lib/site/paths";
import { plansLd } from "@/lib/site/plans-ld";
import { PUBLIC_URL } from "@/lib/seo/site";
import { quietBtn } from "../ui";

type Props = { t: SiteT; p: PubT; lang: SiteLang };

/** The pricing question's key: question 1 ("when free early access ends") becomes "How do I pay?" after LAUNCH. */
const faqKey = (n: 1 | 2 | 3 | 4 | 5 | 6 | 7, launched: boolean, part: "q" | "a"): PubKey => (launched && n === 1 ? `pub.price.faq.1l.${part}` : `pub.price.faq.${n}.${part}`) as PubKey;

/** What costs something besides calls and the first number: an extra line and another number; with SITE_REPLY_PRICE also the automatic WhatsApp replies, own replies (free) and WhatsApp's own fees (to Meta, no rate named). The numbers are PLAN_FACTS. */
function OtherPrices({ p }: { p: PubT }) {
  const v = pubVars();
  const rows: [PubKey, PubKey][] = [
    ["pub.price.more.line.t", "pub.price.more.line.v"],
    ["pub.price.use.number.t", "pub.price.use.number.v"],
    ...(siteReplyPrice() ? ([["pub.price.more.reply.t", "pub.price.more.reply.v"], ["pub.price.more.own.t", "pub.price.use.testing.v"], ["pub.price.more.meta.t", "pub.price.more.meta.v"]] as [PubKey, PubKey][]) : []),
  ];
  return (
    <section aria-labelledby="more-h" data-part="other-prices">
      <h2 id="more-h" className={subHead}>{p("pub.price.more.h")}</h2>
      <dl className="mt-3 border-t border-line">
        {rows.map(([name, value]) => (
          <div key={name} data-row={name} className="flex flex-wrap justify-between gap-x-4 gap-y-1 border-b border-line py-3">
            <dt className="font-semibold">{p(name)}</dt>
            <dd className="m-0 text-muted">{p(value, v)}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

/** Pricing (approved mock; the two cards since 11 Dec 2026, the same as the home page's): free early access (no free-credit offer while sign-up is closed), how minutes are billed, five questions. */
/** `launched` (the LAUNCH switch, as the page is served): after it, pay per use is open, so the early-access line and question give way to how paying works (15 Dec 2026). */
export function PricingPublic({ t, p, lang, launched = false }: Props & { launched?: boolean }) {
  const v = pubVars();
  const start = startEntry(t, lang, p("pub.c.start"));
  const asked = siteReplyPrice() ? ([1, 2, 3, 4, 5, 6, 7] as const) : ([1, 2, 3, 4, 5, 6] as const);
  return (
    <>
      <PubHead title={p("pub.price.title")} sub={p("pub.price.sub")} />
      <PubBody wide>
        <div className="v9 v9-chrome">
          <PriceCards t={t} as="h2" start={start} talk={sitePath(lang, { kind: "page", page: "contact" })} />
        </div>
        <p className="mx-auto mt-3 max-w-3xl text-center text-sm text-muted" data-part={launched ? "pay-per-use" : "early-access"}>{p(launched ? "pub.price.paid" : "pub.price.early")}</p>
        <OtherPrices p={p} />
        <MinutesBilled t={t} lang={lang} />
        {/* the questions in the home page's own accordion (12 Dec 2026) */}
        <div className="v9 faq9-page">
          <h2 className={subHead}>{p("pub.price.faq.h")}</h2>
          <FaqClient items={asked.map((n) => ({ q: p(faqKey(n, launched, "q")), a: p(faqKey(n, launched, "a"), v) }))} />
        </div>
      </PubBody>
      <JsonLd data={faqLd(asked.map((n) => ({ q: fillPlain(p(faqKey(n, launched, "q"))), a: fillPlain(p(faqKey(n, launched, "a"), v)) })))} />
      <JsonLd data={plansLd(PUBLIC_URL + sitePath(lang, { kind: "page", page: "pricing" }), launched)} />
    </>
  );
}

function StillStuck({ t, p, lang }: Props) {
  return (
    <section aria-labelledby="stuck" className="mt-10" data-part="still-stuck">
      <h2 id="stuck" className={subHead.replace("mt-9", "mt-0")}>{p("pub.help.still.h")}</h2>
      <p className="mt-1 text-base text-muted">{p("pub.help.still.d")}</p>
      <div className="mt-3"><EmailAddress address={ADDRESSES.support} words={emailWords(t)} /></div>
      <p className="mt-3">
        <Link href={sitePath(lang, { kind: "page", page: "talk-to-us" })} className={btnSecondary}>{p("pub.c.talk")}</Link>
      </p>
      {/* the support facts (hours, reply time, the Grievance Officer) live on the contact page (M4, 16 Dec 2026) */}
      <p className="mt-3">
        <Link href={`${sitePath(lang, { kind: "page", page: "contact" })}#support`} data-part="help-facts" className={quietBtn}>{t("help.facts.link")}</Link>
      </p>
    </section>
  );
}

const textOf = (p: PubT, a: (typeof HELP_ARTICLES)[number]): string => articleKeys(a).body.map((k) => p(k, pubVars())).join(" ");

/** The help center (approved mock): search, the ten articles as open rows, and the contact entry. */
export function HelpCenter({ t, p, lang }: Props) {
  const items: HelpItem[] = HELP_ARTICLES.map((a) => {
    const k = articleKeys(a);
    return { slug: a.slug, href: sitePath(lang, { kind: "article", slug: a.slug }), title: p(k.title), summary: p(k.summary), text: textOf(p, a), draft: a.draft ? p("pub.c.draft") : undefined };
  });
  return (
    <>
      <PubHead title={p("pub.help.title")} sub={p("pub.help.sub")} />
      <PubBody>
        <HelpSearch items={items} words={{ label: p("pub.help.search.label"), button: p("pub.help.search.btn"), none: p("pub.help.search.none") }} />
        <StillStuck t={t} p={p} lang={lang} />
      </PubBody>
    </>
  );
}

/** One help article: the title, one line, three plain steps, and the way to reach us. */
export function HelpArticlePage({ t, p, lang, slug }: Props & { slug: string }) {
  const a = articleBySlug(slug);
  if (!a) return null;
  const k = articleKeys(a);
  const v = pubVars();
  return (
    <>
      <PubHead title={p(k.title)} sub={p(k.summary)} draft={a.draft ? p("pub.c.draft") : undefined} />
      <PubBody>
        <Steps items={k.body.map((key) => ({ text: p(key, v) }))} />
        <p className="mt-6">
          <Link href={sitePath(lang, { kind: "page", page: "help" })} className={quietBtn}>← {p("pub.help.back")}</Link>
        </p>
        <StillStuck t={t} p={p} lang={lang} />
      </PubBody>
    </>
  );
}

const when = (iso: string): string => new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true, timeZone: "Asia/Kolkata" }).format(new Date(iso));

/** Status (approved mock): one top line (dot and sentence), the rows we can really measure, the last 7 days (a static note area) and how it works. */
export function StatusPublic({ p, health }: { p: PubT; health?: Health }) {
  const state = health ? overall(health) : "unknown";
  const row = (label: string, tone: "ok" | "bad" | "idle", value: string) => (
    <li className="flex items-center gap-3 border-b border-line py-3.5">
      <Dot tone={tone}><span>{label}</span></Dot>
      <span className="ml-auto text-sm text-muted">{value}</span>
    </li>
  );
  return (
    <>
      <PubHead title={p("pub.status.title")} sub={p("pub.status.sub")} />
      <PubBody>
        <p role="status" data-part="status-top" data-state={state} className="mt-4 border-y border-line py-4 text-lg font-bold [border-top-color:var(--v2-ink)]">
          <Dot tone={state === "ok" ? "ok" : state === "down" ? "bad" : "idle"}>{p(state === "ok" ? "pub.status.ok" : state === "down" ? "pub.status.down" : "pub.status.unknown")}</Dot>
        </p>
        <ul data-part="status-rows">
          {row(p("pub.status.r.site"), "ok", p("pub.status.working"))}
          {row(p("pub.status.r.api"), health?.api === "up" ? "ok" : health?.api === "down" ? "bad" : "idle", p(health?.api === "up" ? "pub.status.working" : health?.api === "down" ? "pub.status.notworking" : "pub.status.unchecked"))}
        </ul>
        {health ? <p className="mt-2 text-sm text-muted">{p("pub.status.checked", { time: when(health.checkedAt) })}</p> : null}
        <h2 className={subHead}>{p("pub.status.past.h")}</h2>
        {INCIDENTS.length === 0 ? (
          <p className="text-base text-muted" data-part="incidents-none">{p("pub.status.past.none")}</p>
        ) : (
          <ul className="border-t border-ink" data-part="incidents">
            {INCIDENTS.map((i) => (
              <li key={i.started} className="border-b border-line py-4">
                <p className="font-semibold"><Dot tone={i.fixed ? "ok" : "bad"}>{i.title}</Dot></p>
                <p className="mt-1 text-sm text-muted">{when(i.started)} · {p(i.fixed ? "pub.status.fixed" : "pub.status.ongoing")}</p>
                <p className="mt-1 text-base text-muted">{i.text}</p>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-6 text-sm text-muted">{p("pub.status.note")}</p>
      </PubBody>
    </>
  );
}

/** Refunds (owner, 16 Dec 2026: no refund once the wallet is recharged; a mistake (double payment, credits not added, a wrong charge by us) is put right, checked against the payment record): the rule, the four cases in which a payment is refunded, how to ask, and that the law's rights stay. */
function RefundPage({ t, p }: { t: SiteT; p: PubT }) {
  const v = pubVars();
  return (
    <>
      <PubHead title={p("pub.refund.title")} />
      <PubBody>
        <div data-part="refund-policy" className="mt-4 flex flex-col gap-4 text-base leading-relaxed">
          <p className="m-0 font-semibold text-ink">{p("pub.refund.lead")}</p>
          <p className="m-0">{p("pub.refund.used")}</p>
          <p className="m-0" data-part="refund-noexpiry">{p("pub.refund.noexpiry")} {p("pub.refund.close")}</p>
          <div>
            <p className="m-0">{p("pub.refund.when")}</p>
            <ul className="m-0 mt-2 list-disc space-y-1.5 pl-6">
              {([1, 2, 3] as const).map((i) => (
                <li key={i}>{p(`pub.refund.when.${i}` as PubKey)}</li>
              ))}
            </ul>
            <p className="m-0 mt-2">{p("pub.refund.check")}</p>
          </div>
          <p className="m-0">{p("pub.refund.end", v)}</p>
          <p className="m-0">{p("pub.refund.bank")}</p>
          <p className="m-0">{p("pub.refund.rights")}</p>
          <div>
            <EmailAddress address={ADDRESSES.support} words={emailWords(t)} />
          </div>
        </div>
      </PubBody>
    </>
  );
}

/** Acceptable use (the owner approved these words, 30 Nov 2026): numbered plain rules, the business's duties, one closing line and the contact address. Refunds is the page above. */
export function RulesPage({ t, p, kind }: { t: SiteT; p: PubT; kind: "aup" | "refund" }) {
  if (kind === "refund") return <RefundPage t={t} p={p} />;
  const v = pubVars();
  const n = 5;
  const items = Array.from({ length: n }, (_, i) => ({ head: p(`pub.${kind}.${i + 1}.h` as PubKey), text: p(`pub.${kind}.${i + 1}.t` as PubKey, v) }));
  return (
    <>
      <PubHead title={p(`pub.${kind}.title` as PubKey)} sub={p(`pub.${kind}.sub` as PubKey)} />
      <PubBody>
        <Steps items={items} />
        {(
          <section className="mt-8" data-part="aup-duties" aria-labelledby="pub-aup-duty">
            <h2 id="pub-aup-duty" className="m-0 text-xl font-semibold">{p("pub.aup.duty.h")}</h2>
            <ul className="mt-3 list-disc space-y-2 pl-6 text-base">
              {[1, 2, 3, 4].map((i) => <li key={i}>{p(`pub.aup.duty.${i}` as PubKey)}</li>)}
            </ul>
          </section>
        )}
        <p className="mt-6 text-base">{p("pub.aup.end", v)}</p>
        <p className="mt-2 text-base text-muted">{p("pub.aup.ask", v)}</p>
        <p className="mt-2 text-base">
          {/* one address in every language: the full policy is English, like the Terms it is part of */}
          <Link data-part="aup-full" href="/acceptable-use/policy" prefetch={false} className={quietBtn}>
            {p("pub.aup.full")}
          </Link>
        </p>
        <div className="mt-3"><EmailAddress address={ADDRESSES.support} words={emailWords(t)} /></div>
      </PubBody>
    </>
  );
}

/**
 * Talk to us / Book a demo (approved mock). The form is shown only where what it takes is stored (or in `mock` mode, for review): with its switch off (`TALK_FORM`, lib/public/talk-mode.ts) the page says so in plain words and gives the two
 * ways that do reach us, WhatsApp and e-mail. No "thank you" and no reply time is promised there.
 */
export function TalkPage({ t, p, lang, action }: { t: SiteT; p: PubT; lang: SiteLang; action: TalkAction | undefined }) {
  const v = pubVars();
  const open = action !== undefined && talkMode() !== "off";
  const words: TalkWords = {
    name: p("pub.talk.name"), contact: p("pub.talk.contact"), type: p("pub.talk.type"), choose: p("pub.talk.type.choose"), time: p("pub.talk.time"), what: p("pub.talk.what"), consent: p("pub.talk.consent"), callOk: p("pub.talk.callok"), privacy: p("pub.talk.privacy"), submit: p("pub.talk.submit"), note: p("pub.talk.note"),
    okTitle: p("pub.talk.ok.t"), okBody: p("pub.talk.ok.d", v), errName: p("pub.talk.err.name"), errContact: p("pub.talk.err.contact"), errConsent: p("pub.talk.err.consent"), errRate: p("pub.talk.err.rate"), errCheck: p("pub.talk.err.check"), errGeneric: p("pub.talk.err.generic", v), errBusy: p("pub.talk.err.busy", v), okRef: p("pub.talk.ok.ref"),
    types: TALK_TYPES.map((id) => ({ id, label: p(`pub.talk.t.${id}` as PubKey) })), times: TALK_TIMES.map((id) => ({ id, label: p(`pub.talk.time.${id}` as PubKey) })),
  };
  return (
    <>
      <PubHead title={p("pub.talk.title")} sub={p("pub.talk.sub")} />
      <PubBody>
        <div className="mt-6">
          {open ? (
            <TalkForm lang={lang} words={words} action={action} privacyHref="/privacy" turnstile={turnstileSiteKey()} />
          ) : (
            // the two ways to reach us as icon rows, like the contact page's (12 Dec 2026)
            <div data-part="talk-closed">
              <p className="m-0 max-w-2xl text-base text-muted">{p("pub.talk.closed.d")}</p>
              <div className="v9 mail9">
                <div className="mail9-row">
                  <MessageCircle width="22" height="22" aria-hidden="true" />
                  <p className="mail9-t">WhatsApp</p>
                  <div className="mail9-d">
                    <a href={siteWhatsappHref()} target="_blank" rel="noopener noreferrer" className={btnPrimary}>
                      {p("pub.talk.closed.wa")}
                    </a>
                  </div>
                </div>
                <div className="mail9-row">
                  <Mail width="22" height="22" aria-hidden="true" />
                  <p className="mail9-t">{t("contact.addr.support")}</p>
                  <div className="mail9-d">
                    <EmailAddress address={ADDRESSES.support} words={emailWords(t)} />
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      </PubBody>
    </>
  );
}
