import { withPackGoalWords } from "@/lib/outreach/goals";
import Link from "next/link";

import { CallingRules } from "@/components/v2/app/calls/panel/CallingRules";
import { BatchForm } from "@/components/v2/app/outreach/BatchForm";
import { PageTop } from "@/components/v2/app/parts";
import { backLink, pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { assistantLangOf } from "@/lib/outreach/language";
import { isSourceTag, SOURCE_TAGS, type Goal, type SourceTag } from "@/lib/outreach/types";
import { cardsMode, sourcesApiFor } from "@/lib/sources/server";
import { listDeskLeads } from "@/lib/api/lead-desk";
import { NO_FILTER } from "@/lib/lead-desk/leads";
import { goalNames, languageNames, sourceNames } from "@/lib/outreach/words";
import { outreachScreens } from "@/lib/screens/flag";

import { leadContext } from "../../lead-context";
import { planBatchAction } from "../../outreach-actions";

export const metadata = { title: `Make a plan · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

const pick = (v: string | string[] | undefined): string | undefined => (Array.isArray(v) ? v[0] : v);

/**
 * /app/tenants/[tenantId]/outreach/new?source=<tag>&goal=<goal> (night 4, part A3): the form that makes the PLAN of a batch for the leads of one source (an upload that was just imported, a portal). It sends nothing: the plan card on the next
 * page is approved once by the Owner. The source and the goal come from the address (checked against the closed lists; anything else is the safe default).
 */
export default async function NewPlanPage({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/outreach/new">) {
  const { tenantId } = await params;
  const query = await searchParams;
  const got = await leadContext(tenantId, { roles: ["owner", "admin", "sales"], on: outreachScreens() !== "off" });
  if (!got.ok) return got.page;
  const lang = await getLang();
  const words = withPackGoalWords(wordsFor(lang, ["ol.", "pc.", "ld.goal.", "ld.source."]), got.ctx.pack?.packId);
  const wantedSource = pick(query.source);
  const base0 = `/app/tenants/${tenantId}`;
  // no source in the address: the ONE way in asks first whom to contact (owner's walkthrough, 23 Dec): a file, a Google Sheet or a pasted list; "More" holds the other sources, the connected ones first, no webhook
  if (!isSourceTag(wantedSource)) return <WhomFirst words={words} lang={lang} base={base0} connected={await connectedTags(got.ctx.accessToken, tenantId)} goal={pick(query.goal)} />;
  const source = wantedSource;
  // the people a plan could use: counted BEFORE the form (the database refuses a plan with nobody in it; review of #1720). Up to 100, "100+" beyond; a read that fails lets the form decide as before
  const earlier = await countFrom(got.ctx.accessToken, tenantId, source);
  const isEasy = EASY.includes(source);
  // a count of 0 never blocks (planner, re-check of #1720: the server counts more people than this page): it says so, offers the upload, and "Continue anyway" opens the form
  if (pick(query.use) !== "earlier" && (earlier === 0 || isEasy)) {
    return <EarlierOrNew words={words} lang={lang} base={base0} source={source} sourceLabel={sourceNames(words)[source]} count={earlier} easy={isEasy} goal={pick(query.goal)} />;
  }
  const wantedGoal = pick(query.goal);
  const goal: Goal = (["site_visit", "counselling", "appointment", "qualify", "test_drive", "site_measurement", "quote", "trial", "callback", "general"] as const).find((g) => g === wantedGoal) ?? "general";
  const sn = sourceNames(words);
  const base = `/app/tenants/${tenantId}`;
  const today = new Date().toISOString().slice(0, 10);
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["ol.new.title"] ?? "Make a plan"} sub={words["ol.new.sub"] ?? ""} />
      <p className="mt-3">
        <Link href={`${base}/outreach`} className={backLink}>
          {words["ol.back"]}
        </Link>
      </p>
      <div className="mt-6 max-w-3xl">
        {EASY.includes(source) ? <p data-part="earlier-note" className="mb-3 text-sm text-muted">{words["ol.from.earlier.note"]}</p> : null}
        <div className="mb-4">
          <CallingRules words={wordsFor(lang, ["calling.rules."])} />
        </div>
        <BatchForm words={words} source={source} sourceLabel={sn[source]} defaultName={`${sn[source]}, ${today}`} defaultGoal={goal} defaultLanguage={assistantLangOf(lang)} languageNames={languageNames()} goalNames={goalNames(words)} plan={planBatchAction.bind(null, tenantId)} backHref={`${base}/outreach`} today={today} />
      </div>
    </main>
  );
}

const EASY: readonly SourceTag[] = ["excel_upload", "google_sheet", "pasted_list"];
/** The lead-source cards that are connected, as the plan's source words (best effort: a card that cannot be read orders nothing). */
const CARD_TO_TAG: Readonly<Record<string, SourceTag>> = { meta: "meta_lead_ads", indiamart: "indiamart", email_forward: "email_forward", website: "website_form", google_ads: "google_ads", click_to_whatsapp: "click_to_whatsapp", sheets: "google_sheet" };
async function connectedTags(token: string, tenantId: string): Promise<SourceTag[]> {
  try {
    const mode = cardsMode();
    const api = mode === "off" ? null : sourcesApiFor(mode, token, tenantId);
    const done = api ? await api.cards() : null;
    return done && done.ok ? done.data.filter((c) => c.status === "connected").flatMap((c) => (CARD_TO_TAG[c.kind] ? [CARD_TO_TAG[c.kind]] : [])) : [];
  } catch {
    return [];
  }
}

function WhomFirst({ words, lang, base, connected, goal }: { words: Record<string, string>; lang: string; base: string; connected: readonly SourceTag[]; goal: string | undefined }) {
  const sn = sourceNames(words);
  const href = (s: SourceTag) => `${base}/outreach/new?${new URLSearchParams([["source", s], ...(goal ? [["goal", goal]] : [])])}`;
  const others = SOURCE_TAGS.filter((s) => !EASY.includes(s) && s !== "webhook");
  const more = [...others.filter((s) => connected.includes(s)), ...others.filter((s) => !connected.includes(s))];
  const row = "flex min-h-11 items-center rounded-xl border border-line bg-surface px-4 text-base font-semibold text-ink hover:bg-surface-2";
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["ol.whom.title"] ?? "Whom do you want to contact?"} sub={words["ol.whom.sub"] ?? ""} />
      <p className="mt-3">
        <Link href={`${base}/outreach`} className={backLink}>
          {words["ol.back"]}
        </Link>
      </p>
      <ul data-part="whom" className="m-0 mt-6 flex max-w-xl list-none flex-col gap-2 p-0">
        {EASY.map((s) => (
          <li key={s}>
            <Link href={href(s)} className={row} data-source={s}>
              {words[`ol.whom.${s}`] ?? sn[s]}
            </Link>
          </li>
        ))}
      </ul>
      <details data-part="whom-more" className="mt-4 max-w-xl">
        <summary className="min-h-11 cursor-pointer py-2 text-base font-semibold text-brand-text">{words["ol.whom.more"] ?? "More"}</summary>
        <ul className="m-0 mt-2 flex list-none flex-col gap-2 p-0">
          {more.map((s) => (
            <li key={s}>
              <Link href={href(s)} className={row} data-source={s}>
                {sn[s]}
                {connected.includes(s) ? <span className="ml-2 text-sm font-normal text-green-text">{words["ol.whom.connected"]}</span> : null}
              </Link>
            </li>
          ))}
        </ul>
      </details>
    </main>
  );
}

/** How many leads of this source there are (pages of 25, at most 4 pages: 100 means "100+"); null = could not be read. */
async function countFrom(token: string, tenantId: string, source: SourceTag): Promise<number | null> {
  try {
    let n = 0;
    let cursor: string | null = null;
    for (let page = 0; page < 5; page++) { // up to 125: more than 100 says "100+"
      const r: { leads: unknown[]; nextCursor: string | null } = await listDeskLeads(token, tenantId, cursor, { ...NO_FILTER, source });
      n += r.leads.length;
      if (!r.nextCursor) return n;
      cursor = r.nextCursor;
    }
    return n;
  } catch {
    return null;
  }
}

/** After "A file" (and Google Sheet, pasted list): upload a new one, or use the people from earlier ones (with their number); with nobody from this source yet it says so and leads to the upload (planner, review of #1720). */
function EarlierOrNew({ words, lang, base, source, sourceLabel, count, easy, goal }: { words: Record<string, string>; lang: string; base: string; source: SourceTag; sourceLabel: string; count: number | null; easy: boolean; goal: string | undefined }) {
  const row = "flex min-h-11 items-center rounded-xl border border-line bg-surface px-4 text-base font-semibold text-ink hover:bg-surface-2";
  const use = `${base}/outreach/new?${new URLSearchParams([["source", source], ["use", "earlier"], ...(goal ? [["goal", goal]] : [])])}`;
  const n = count === null ? null : count > 100 ? "100+" : String(count);
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["ol.whom.title"] ?? "Whom do you want to contact?"} sub={sourceLabel} />
      <p className="mt-3">
        <Link href={`${base}/outreach/new`} className={backLink}>
          {words["ol.back"]}
        </Link>
      </p>
      {count === 0 ? <p data-part="from-none" className="mt-6 max-w-xl text-base">{words["ol.from.none"]}</p> : null}
      <ul data-part="earlier-or-new" className="m-0 mt-6 flex max-w-xl list-none flex-col gap-2 p-0">
        <li>
          <Link href={`${base}/import`} className={row} data-choice="new">
            {words[easy ? `ol.from.new.${source}` : "ol.new.nobody.add"] ?? words["ol.new.nobody.add"]}
          </Link>
        </li>
        {count !== 0 ? (
          <li>
            <Link href={use} className={row} data-choice="earlier">
              {n === null ? words["ol.from.earlier"] : (words["ol.from.earlier.n"] ?? "").replace("{n}", n)}
            </Link>
          </li>
        ) : null}
      </ul>
      {count === 0 ? (
        <p className="mt-3">
          <Link href={use} className="inline-flex min-h-11 items-center text-sm font-semibold text-brand-text underline underline-offset-4" data-choice="continue">
            {words["ol.from.continue"]}
          </Link>
        </p>
      ) : null}
    </main>
  );
}
