import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { fetchCompany, fetchContact, fetchLead, isCanonicalUuid } from "@/lib/api/crm";
import { appT } from "@/i18n/app";
import { indiaDayText } from "@/components/v2/app/visits/dates";
import { type ClaimSuggestionOut, fetchClaims } from "@/lib/api/agents";
import { type Enquiry, fetchLeadEnquiries } from "@/lib/api/enquiries";
import { type EvidencePage, fetchEvidencePage } from "@/lib/api/evidence";
import { fetchLeadContactId } from "@/lib/api/lead-contact";
import { markLeadSeen } from "@/lib/api/lead-desk";
import { take } from "@/lib/api/settled";
import { requireUser } from "@/lib/auth/session";
import { ContactLead } from "@/components/v2/app/contact/ContactLead";
import { OutcomesPanel } from "@/components/v2/app/outcomes/OutcomesPanel";
import { readCustomerOutcomes } from "@/lib/outcomes/source";
import { LeadTimeline } from "@/components/v2/app/lead-desk/LeadTimeline";
import { leadTitle, looksLikeId } from "@/lib/lead-desk/leads";
import { readLeadProfile, readTouches } from "@/lib/lead-desk/leads-source";
import { LeadProfileCard } from "@/components/v2/app/lead-desk/LeadProfileCard";
import { fixLeadFieldAction } from "../../lead-desk-actions";
import { sourceNames } from "@/lib/outreach/words";
import { leadsScreens } from "@/lib/screens/flag";
import { getLang } from "@/i18n/get-lang";
import { hasModule } from "@/lib/packs/has";
import { readPackCached } from "@/lib/packs/read";
import { wordsFor } from "@/i18n/app-words";
import { leadOrigin, sourceName } from "@/lib/outreach/lead-origin";
import { readLeadConsent } from "@/lib/api/lead-consent";

import { EnquiriesPanel } from "../../enquiries/enquiries-panel";
import { indiaNowLocal } from "../../followups/followup-logic";
import { EvidencePanel } from "../../evidence-panel";
import { SuggestionsPanel } from "../../suggestions-panel";
import { correctOutcomeAction } from "../../outcome-actions";
import { contactWhatsAppAction, requestCallAction } from "./contact-actions";
import { TestLeadBar } from "@/components/v2/app/lead-desk/LazyTestLeadBar";
import { removeTestLeadAction } from "./test-lead-actions";
import { contactWords } from "./contact-words";
import { recordSentMessageAction } from "./sent-message-actions";
import { SentMessageForm } from "./LazySentMessageForm";
import { foldBody, foldCard, foldSummary, kvList, link, mutedText, pageH1, pageMain, pageSub } from "@/components/v2/app/ui";
import { ApiDownV2, BackLink, SectionTabs } from "@/components/v2/app/parts";
import { partsWords } from "@/i18n/app-words";
import { BRAND_NAME } from "@/design/brand";
import { Card } from "@/components/v2/app/Card";
import { EditName } from "@/components/v2/app/name/EditName";
import { nameToEdit } from "@/lib/names/edit-name";
import { mayEditName } from "@/lib/names/may-edit";
import { editContactNameAction } from "../../edit-name-actions";

export const metadata = { title: `Lead · ${BRAND_NAME}` };
// Per-user data from the API: never statically rendered or cached.
export const dynamic = "force-dynamic";

const WRITE_ROLES = ["owner", "admin", "sales"];
const REVIEW_ROLES = ["owner", "admin"];
const MAX_CURSOR = 300;

function pick(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

/**
 * /app/tenants/[tenantId]/leads/[leadId]: a short read-only summary plus the lead's
 * evidence (plain text, see EvidencePanel). Server-side only; requireUser() runs FIRST and every
 * data call goes to OUR API with the user's own token. A tenant or lead that does not exist, is
 * malformed, or belongs to someone else produces the SAME not-found page (the API answers 404 for
 * all of them and this page never says which).
 */
export default async function LeadPage({
  params,
  searchParams,
}: PageProps<"/app/tenants/[tenantId]/leads/[leadId]">) {
  const user = await requireUser();
  const { tenantId, leadId } = await params;
  const query = await searchParams;
  // the workspace's business type: the "Send a saree" button belongs to a catalogue (textiles, building materials), not to every type; a pack that could not be read leaves the button as it was
  const pack = await readPackCached(user.accessToken, tenantId).catch(() => null);

  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(leadId)) notFound();

  let tenant;
  let lead;
  try {
    tenant = await fetchTenant(user.accessToken, tenantId);
    lead = await fetchLead(user.accessToken, tenantId, leadId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    return (
      <ApiDownV2 words={await partsWords()} />
    );
  }

  // The workspace and the lead are read first, one after the other: nothing else is asked about a workspace or a lead the person cannot see (pinned by page.test.tsx). Everything after them does not depend on
  // anything else, so it is asked at the same time (job CH), and each failure is handled below where it was when they ran one after another. Before: six reads in a row; now three steps.
  void markLeadSeen(user.accessToken, tenantId, leadId).catch(() => undefined); // opened: no longer "new" for this person
  const rawCursor = pick(query.cursor);
  const cursor = rawCursor && rawCursor.length <= MAX_CURSOR ? rawCursor : null;
  const [evidenceRead, claimsRead, enquiriesRead, contactRead, companyRead] = await Promise.allSettled([
    fetchEvidencePage(user.accessToken, tenantId, "leads", leadId, cursor),
    fetchClaims(user.accessToken, tenantId, "leads", leadId),
    fetchLeadEnquiries(user.accessToken, tenantId, leadId),
    // the contact is asked only for a role that writes (known from the workspace read); the customer's name needs the lead
    WRITE_ROLES.includes(tenant.role) ? fetchLeadContactId(user.accessToken, tenantId, leadId) : Promise.resolve(undefined),
    lead.company_id ? fetchCompany(user.accessToken, tenantId, lead.company_id) : Promise.resolve(null),
  ]);
  let page: EvidencePage | null = null;
  try {
    page = take(evidenceRead);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    // anything else: the evidence section shows an error, never placeholder data
  }

  // Agent suggestions: a failure here shows an error in that section only, never placeholder data.
  let claims: ClaimSuggestionOut[] | null = null;
  try {
    claims = take(claimsRead);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
  }
  // Enquiries pasted onto this lead: a failure shows an error in that section only.
  let enquiries: Enquiry[] | null = null;
  try {
    enquiries = take(enquiriesRead);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
  }
  // The contact this lead is linked to (only to point at its consent page): null = none, undefined = could not be read (the form is still offered; the database decides).
  let contactId: string | null | undefined;
  try {
    contactId = take(contactRead);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
  }
  // The lead's own name for the title: the contact's name and phone (when the contact could be read), else the customer's name; never an id
  const contact = contactId && isCanonicalUuid(contactId) ? await fetchContact(user.accessToken, tenantId, contactId).catch(() => null) : null;
  // One part of the screen at a time (Job X): the summary with what to do next, the evidence, the suggestions. A paged evidence list opens on the evidence.
  const wanted = pick(query.section);
  // `?section=all` draws every part on one page (the screen as it was before it was split: for printing, and for the tests that pin the whole screen).
  const section: "all" | "overview" | "evidence" | "suggestions" = wanted === "evidence" || wanted === "suggestions" || wanted === "overview" || wanted === "all" ? wanted : cursor ? "evidence" : "overview";
  const here = `/app/tenants/${tenantId}/leads/${leadId}`;
  const lang = await getLang();
  const t = appT(lang);
  const words = wordsFor(lang, ["lead.", "ag.", "enq.", "fu.", "ws."], ["rows.left_out"]);
  const parts = [
    { key: "overview", label: t("lead.tab.overview"), href: `${here}?section=overview`, current: section === "overview" },
    { key: "evidence", label: t("lead.tab.evidence"), href: `${here}?section=evidence`, current: section === "evidence" },
    { key: "suggestions", label: claims && claims.length > 0 ? `${t("lead.tab.suggestions")} (${claims.length})` : t("lead.tab.suggestions"), href: `${here}?section=suggestions`, current: section === "suggestions" },
  ];
  // The customer's name is the page's title ("Lead" says nothing to the person); a read that fails falls back to the plain word.
  let company: { name: string; city: string | null } | null = null;
  try {
    company = take(companyRead);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
  }
  const statusKey = `lead.status.${lead.status}` as "lead.status.new";
  // how this person may be contacted (C1, 22 Dec 2026): read only; the words exactly as the person read them, never translated; left out when the API cannot say
  const consent = await readLeadConsent(user.accessToken, tenantId, leadId);
  const statusText = lead.status in { new: 1, in_review: 1, qualified: 1, disqualified: 1 } ? t(statusKey) : lead.status;
  const originText = leadOrigin(t as (k: string, v?: Record<string, string | number>) => string, lead.created_via, lead.source);
  // what happened after each call and follow-up (job DM): drawn only when the flag is on (OUTCOME_SCREENS); the owner and an Admin may correct a result
  const outcomesRead = await readCustomerOutcomes({ token: user.accessToken, tenantId }, leadId);
  // night 4 (Lead Desk): every time this person arrived, with the source (only while LEADS_SCREENS is on)
  const touches = leadsScreens() === "off" ? null : await readTouches({ token: user.accessToken, tenantId, userId: user.id }, leadId);
  // what the assistant understood this lead wants (guessed parts carry a marker and a one-tap fix); only from the API, and only while LEADS_SCREENS is on
  const profile = leadsScreens() === "off" ? null : await readLeadProfile({ token: user.accessToken, tenantId, userId: user.id }, leadId);
  const sentId = crypto.randomUUID(); // one id per render: a second press of "Record this" is a retry
  const reviewIds = Object.fromEntries(
    (claims ?? []).map((c) => [c.id, { accept: crypto.randomUUID(), reject: crypto.randomUUID() }]),
  );

  return (
    <main className={pageMain} lang={lang}>
      <BackLink href={`/app/tenants/${tenantId}/${leadsScreens() === "off" ? "review" : "lead-desk"}`} label={t("lead.back")} />
      <h1 className={pageH1}>{leadTitle([contact?.full_name, company?.name].find((n) => n && !looksLikeId(n)), contact?.phone, t("ld.desk.newenquiry"))}</h1>
      {contact && mayEditName(tenant.role) ? <div className="mb-3"><EditName words={wordsFor(lang, ["ename."])} name={nameToEdit(contact.full_name)} save={editContactNameAction.bind(null, tenantId, contact.id)} /></div> : null}
      <p className={pageSub}>
        {company?.city ? `${company.city} · ` : ""}
        {statusText}
      </p>
      {lead.is_test ? <TestLeadBar words={wordsFor(lang, ["tl."])} canRemove={REVIEW_ROLES.includes(tenant.role)} remove={removeTestLeadAction.bind(null, tenantId, leadId)} backHref={`/app/tenants/${tenantId}/${leadsScreens() === "off" ? "review" : "lead-desk"}`} /> : null}
      {WRITE_ROLES.includes(tenant.role) ? (
        <p>
          <Link href={`/app/tenants/${tenantId}/leads/${leadId}/followup`} className={link}>
            {t("lead.followup")} →
          </Link>
        </p>
      ) : null}

      {section !== "all" ? <SectionTabs label={t("lead.tabs")} items={parts} /> : null}
      {section === "overview" || section === "all" ? (
        <>
        {WRITE_ROLES.includes(tenant.role) ? (
          <ContactLead
            words={contactWords(await getLang(), pack)}
            actions={{ whatsapp: contactWhatsAppAction.bind(null, tenantId, leadId), call: requestCallAction.bind(null, tenantId, leadId) }}
            bookHref={`/app/tenants/${tenantId}/visits?lead=${leadId}#book`}
            sareeHref={pack === null || hasModule(pack, "catalogue") ? `/app/tenants/${tenantId}/catalogue?lead=${leadId}` : undefined}
            todayHref={`/app/tenants/${tenantId}#needs-you`}
            addCustomerHref={`/app/tenants/${tenantId}/customers/new`}
            noContact={contactId === null}
          />
        ) : null}
        <Card aria-labelledby="summary-heading" className="mt-6" headingId="summary-heading" title={t("lead.about")}>
          <dl className={kvList}>
            <dt>{t("lead.status")}</dt>
            <dd>{statusText}</dd>
            <dt>{t("lead.source")}</dt>
            <dd>{sourceName(t as (k: string, v?: Record<string, string | number>) => string, lead.source) ?? "—"}</dd>
            <dt>{t("lead.added")}</dt>
            <dd>{indiaDayText(lead.created_at, lang)}</dd>
            <dt>{t("lead.origin")}</dt>
            <dd>{originText}</dd>
            {consent ? (
              <>
                <dt>{t("lead.consent.t")}</dt>
                <dd data-part="lead-consent">
                  {[t(`lead.consent.phone.${consent.phone}` as "lead.consent.phone.granted"), t(`lead.consent.whatsapp.${consent.whatsapp}` as "lead.consent.whatsapp.granted"), consent.changedAt ? indiaDayText(consent.changedAt, lang) : null, consent.via ? t(`lead.consent.via.${consent.via}` as "lead.consent.via.other") : null].filter(Boolean).join(" · ")}
                  {consent.words ? (
                    <span className="mt-1 block text-sm text-muted">
                      {t("lead.consent.words")} <q dir="auto">{consent.words}</q>
                    </span>
                  ) : null}
                </dd>
              </>
            ) : null}
          </dl>
        </Card>

        {profile ? <LeadProfileCard words={wordsFor(lang, ["lp."])} leadId={leadId} profile={profile} canEdit={WRITE_ROLES.includes(tenant.role)} fix={fixLeadFieldAction.bind(null, tenantId)} /> : null}

        {outcomesRead.mode === "off" ? null : (
          <OutcomesPanel
            words={wordsFor(lang, ["outcome."], ["frame.notyet"])}
            lang={lang}
            outcomes={outcomesRead.mode === "ok" ? outcomesRead.data : null}
            correct={tenant.role === "owner" || tenant.role === "admin" ? correctOutcomeAction.bind(null, tenantId) : null}
          />
        )}
        {touches ? <LeadTimeline words={wordsFor(lang, ["ld.tl.", "ld.source."])} touches={touches.items} flags={touches.flags} lang={lang} sourceNames={sourceNames(wordsFor(lang, ["ld.source."]))} /> : null}

        <EnquiriesPanel
          words={words}
          tenantId={tenantId}
          leadId={leadId}
          enquiries={enquiries}
          canWrite={WRITE_ROLES.includes(tenant.role)}
          formId={crypto.randomUUID()}
        />

        {!WRITE_ROLES.includes(tenant.role) || contactId === null ? null : (
          <details data-part="sent-by-hand" className={foldCard}>
            <summary className={foldSummary}>{t("lead.sent.title")}</summary>
            <div className={foldBody}>
              <p className={mutedText}>{t("lead.sent.hint")}</p>
            <SentMessageForm
              words={words}
              key={sentId}
              action={recordSentMessageAction.bind(null, tenantId, leadId)}
              tenantId={tenantId}
              touchId={sentId}
              maxNow={indiaNowLocal(new Date())}
              contactId={contactId ?? null}
            />
            </div>
          </details>
        )}

        </>
      ) : null}
      {section === "evidence" || section === "all" ? (
        <>
        <EvidencePanel
          words={words}
          tenantId={tenantId}
          target="leads"
          targetId={leadId}
          page={page}
          cursor={cursor}
          canWrite={WRITE_ROLES.includes(tenant.role)}
          formId={crypto.randomUUID()}
        />
        </>
      ) : null}
      {section === "suggestions" || section === "all" ? (
        <>
        <SuggestionsPanel
          words={words}
          tenantId={tenantId}
          target="leads"
          targetId={leadId}
          claims={claims}
          canReview={REVIEW_ROLES.includes(tenant.role)}
          reviewIds={reviewIds}
        />
        </>
      ) : null}
    </main>
  );
}

