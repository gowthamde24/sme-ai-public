import { LifeBuoy, MessageCircle, Receipt, ShieldCheck, type LucideIcon } from "lucide-react";

import type { ContactWords } from "@/components/v2/site/ContactForm";
import { EmailAddress } from "@/components/v2/site/EmailAddress";
import { emailWords } from "@/components/v2/site/email-words";
import { ContactForm } from "@/components/v2/site/LazyIslands";
import { turnstileSiteKey } from "@/lib/security/turnstile";
import { Section } from "@/components/v2/site/sections";
import { hasWaitlist, type WaitlistAction } from "@/components/v2/site/WaitlistSection";
import { btnPrimary, btnSecondary, container, lead } from "@/components/v2/site/ui";
import type { PubT } from "@/i18n/public";
import type { SiteT } from "@/i18n/site";
import type { SiteLang } from "@/i18n/lang";
import { ADDRESSES, BUSINESS, BUSINESS_FACTS, CONTACT_FACTS, RESPONSE_DAYS, RESPONSE_HOURS, grievanceKnown, type AddressKey, type BusinessFacts } from "@/lib/site/business";
import type { LeadResult } from "@/lib/site/lead";
import { sitePath } from "@/lib/site/paths";
import { siteWhatsappHref } from "@/lib/site/whatsapp";
import { SITE_PACKS, textIn } from "@/lib/site/packs";

/**
 * Contact (jobs CM, DB): the four public e-mail addresses as selectable text with a Copy button and a mailto: link as an extra (lib/site/business.ts: no phone number and no postal address are published), then WhatsApp click-to-chat and a small form with consent. Both end in OUR WhatsApp number with a message filled in; nothing typed is stored on the site, and when our number is not set up the page says so
 * and shows no button. The button under the title opens a chat with our number (the visitor writes first); the form's own address, with what they typed, comes from the server only after they have ticked consent.
 */
/** The addresses the contact page lists (M4, 16 Dec 2026): support@ is the one address for help on every public page, so the general hello@ row is not drawn (hello@ stays the waiting list's sender). */
const SHOWN_ADDRESSES: readonly AddressKey[] = ["support", "billing", "privacy"];

/**
 * The business facts block (M4, M5): support e-mail, hours and reply time, the GSTIN, and the Grievance Officer. A fact that is not known yet (`null` in lib/site/business.ts) has no line at all: nothing is invented, no placeholder.
 */
export function FactsBlock({ t, facts = BUSINESS_FACTS }: { t: SiteT; facts?: BusinessFacts }) {
  const g = facts.grievanceOfficer;
  return (
    <>
      <dl className="v9 who9" data-part="facts">
        <div>
          <dt>{t("facts.email")}</dt>
          <dd><a href={`mailto:${facts.supportEmail}`}>{facts.supportEmail}</a></dd>
        </div>
        {facts.supportHours ? (
          <div data-fact="hours">
            <dt>{t("facts.hours")}</dt>
            <dd>{t(facts.supportHours)}</dd>
          </div>
        ) : null}
        {facts.replyHours ? (
          <div data-fact="reply">
            <dt>{t("facts.reply")}</dt>
            <dd>{t("facts.reply.hours", { n: facts.replyHours })}</dd>
          </div>
        ) : null}
        {facts.gstin ? (
          <div data-fact="gstin">
            <dt>{t("facts.gstin")}</dt>
            <dd>{facts.gstin}</dd>
          </div>
        ) : null}
      </dl>
      {grievanceKnown(facts) ? (
        <>
          <h3 className="mt-6 text-lg font-bold" data-part="grievance-officer">{t("facts.grievance.title")}</h3>
          <dl className="v9 who9">
            {g.name ? (
              <div data-fact="grievance-name">
                <dt>{t("facts.grievance.name")}</dt>
                <dd>{g.name}</dd>
              </div>
            ) : null}
            {g.email ? (
              <div data-fact="grievance-email">
                <dt>{t("facts.grievance.email")}</dt>
                <dd><a href={`mailto:${g.email}`}>{g.email}</a></dd>
              </div>
            ) : null}
            {g.replyDays ? (
              <div data-fact="grievance-reply">
                <dt>{t("facts.grievance.reply")}</dt>
                <dd>{t("facts.reply.days", { n: g.replyDays })}</dd>
              </div>
            ) : null}
          </dl>
        </>
      ) : null}
    </>
  );
}

/** One icon per address (12 Dec 2026: rows like the home page's, no wall of boxes). */
const ADDRESS_ICON: Record<string, LucideIcon> = { hello: MessageCircle, support: LifeBuoy, billing: Receipt, privacy: ShieldCheck };

export function ContactPage({ t, p, lang, chatAvailable, action, waitlist }: { t: SiteT; p: PubT; lang: SiteLang; chatAvailable: boolean; action: (input: unknown) => Promise<LeadResult>; waitlist?: WaitlistAction }) {
  const words: ContactWords = { name: t("contact.name"), type: t("contact.type"), other: t("contact.type.other"), what: t("contact.what"), consent: t("contact.consent"), privacy: t("contact.privacy"), submit: t("contact.submit"), nosave: t("contact.nosave"), errConsent: t("contact.err.consent"), errName: t("contact.err.name"), errRate: t("contact.err.rate"), errGeneric: t("contact.err.generic"), errCheck: t("contact.err.check"), unavailable: t("contact.unavailable") };
  return (
    <>
      <section aria-labelledby="h1" className={`${container} pb-6 pt-8 sm:pt-12`}>
        <h1 id="h1" className="max-w-3xl font-display text-3xl font-bold leading-hero tracking-tight sm:text-5xl">
          {t("contact.title")}
        </h1>
        <p className={lead}>{t("contact.sub")}</p>
        <p className="mt-3 inline-flex items-center gap-2 text-sm text-muted">
          <MessageCircle className="size-4" aria-hidden="true" />
          {t("contact.hours")}
        </p>
        {/* the button the title promises (site audit, 22 Dec 2026): the visitor's own WhatsApp opens on our number, as on Talk to us; nothing is sent until they press send there */}
        {chatAvailable ? (
          <p className="mt-5">
            <a href={siteWhatsappHref()} target="_blank" rel="noopener noreferrer" className={btnPrimary} data-part="contact-whatsapp">
              <MessageCircle className="size-5" aria-hidden="true" />
              {p("pub.talk.closed.wa")}
            </a>
          </p>
        ) : null}
      </section>
      {/* one form on the page (site check, 11 Dec 2026): the WhatsApp one the title speaks of; early access has its own form on the home page */}
      {hasWaitlist(waitlist) ? (
        <p className={`${container} pb-2`} data-part="early-access-link">
          <a href={`${sitePath(lang, { kind: "home" })}#early-access`} className={btnSecondary}>
            {t("demo.title")}
          </a>
        </p>
      ) : null}
      <Section id="form" title={t("contact.form.title")}>
        <ContactForm lang={lang} types={SITE_PACKS.map((p) => ({ slug: p.slug, name: textIn(p.names, lang) }))} words={words} action={action} privacyHref="/privacy" chatAvailable={chatAvailable} turnstile={turnstileSiteKey()} />
      </Section>
      <Section id="email" title={t("contact.addr.title")}>
        <p className="max-w-2xl text-base text-muted">{t("contact.addr.sub")}</p>
        <dl className="v9 mail9" data-part="addresses">
          {SHOWN_ADDRESSES.map((key) => {
            const Icon = ADDRESS_ICON[key] ?? MessageCircle;
            return (
            <div key={key} className="mail9-row">
              <Icon width="22" height="22" aria-hidden="true" />
              <dt>{t(`contact.addr.${key}`)}</dt>
              <dd>
                <EmailAddress address={ADDRESSES[key]} words={emailWords(t)} />
                {key === "privacy" ? <p className="mt-2 text-sm text-muted">{t("contact.addr.privacy.note", { requests: RESPONSE_DAYS.requests, withdrawal: RESPONSE_HOURS.withdrawal, grievances: RESPONSE_DAYS.grievances })}</p> : null}
              </dd>
            </div>
            );
          })}
        </dl>
      </Section>
      <Section id="support" title={t("facts.title")}>
        <FactsBlock t={t} />
      </Section>
      <Section id="who" title={t("contact.who.title")}>
        <dl className="v9 who9" data-part="who">
          <div>
            <dt>{t("contact.who.legal")}</dt>
            <dd>{CONTACT_FACTS.legalName}</dd>
          </div>
          <div>
            <dt>{t("contact.who.address")}</dt>
            <dd>{CONTACT_FACTS.udyamAddress ?? BUSINESS.address}</dd>
          </div>
          {CONTACT_FACTS.phone ? (
            <div>
              <dt className="text-sm font-semibold text-muted">{t("contact.who.phone")}</dt>
              <dd className="mt-1 text-base">{CONTACT_FACTS.phone}</dd>
            </div>
          ) : null}
        </dl>
      </Section>
    </>
  );
}
