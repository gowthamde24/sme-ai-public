import { DESK_PAGE } from "@/lib/api/lead-desk";
import type { LeadsPager } from "@/components/v2/app/leads/LeadsPager";
import type { ReactNode } from "react";

import { early, Part, settle } from "@/components/v2/app/ds/Streamed";
import { InlineError } from "@/components/v2/app/ds/InlineError";
import { doorNote } from "@/components/v2/app/door/DoorNote";
import { LeadsV6Body, LeadsV6Shell, type Touch } from "@/components/v2/app/leads/LeadsV6";
import { LeadsPlaceholder } from "@/components/v2/app/leads/LeadsPlaceholder";
import { makeT } from "@/components/v2/app/words";
import { helpTipFor } from "@/components/v2/app/help/help-tip";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { chipCounts, isLeadChip, type LeadChip } from "@/lib/leads-v6/chips";
import { fromSource, searchRows, sourcesOf } from "@/lib/leads-v6/rows";
import { readHandoffs } from "@/lib/outreach/source";
import { sourceNames } from "@/lib/outreach/words";
import { jobsScreens, outreachScreens } from "@/lib/screens/flag";

import { readFinderShown } from "../../../finder-shown";
import type { LeadContext } from "../lead-context";
import { readLeadsV6, readTouches } from "./v6-data";

type Query = Record<string, string | string[] | undefined>;
const one = (v: string | string[] | undefined): string | undefined => (Array.isArray(v) ? v[0] : v);

/**
 * The Leads page of design system v6 (DESIGN_V6): the table with the six chips and the customer's panel. The address keeps the state: `?chip=`, `?q=`, `?open=` (a row), `?after=` (the next page of Lead Desk's leads).
 * The heading goes out at once (it needs no data: it is the first thing read); the leads, the chips and the panel are a part of their own that arrives when the leads are read, under a placeholder of the same size (staging, 19 Nov 2026: the line under
 * the title was the largest paint of the page and arrived with the table). A page that cannot read its leads says the one quiet sentence it always said.
 */
/** The page bar of the Leads list: numbered pages and "1 to 25 of 71" when the API gives the total; else Next / First page and "1 to 25". `partial` = the list has more than this page. */
const MAX_JUMP = 401;
export function pagerOf(o: { total: number | null; leadCount: number; offset: number; nextCursor: string | null; after: string | null; page: number | null; href: (over: { page?: number | null; after?: string | null }) => string }): LeadsPager {
  const from = o.leadCount === 0 ? 0 : o.offset + 1;
  const to = o.offset + o.leadCount;
  if (o.total !== null) {
    const pages = Math.max(1, Math.ceil(o.total / DESK_PAGE));
    const page = Math.min(Math.max(1, o.page ?? 1), pages);
    // Next by the cursor (with the page number as its label); numbers and Previous by offset, which the API takes up to 10000 (page 401): past it only Next
    const next = o.nextCursor ? o.href({ page: page + 1, after: o.nextCursor }) : page < pages && page < MAX_JUMP ? o.href({ page: page + 1, after: null }) : null;
    return { from, to, total: o.total, page, pages, maxJump: MAX_JUMP, pageHref: (n) => o.href({ page: n, after: null }), nextHref: next, prevHref: page > 1 && page - 1 <= MAX_JUMP ? o.href({ page: page - 1, after: null }) : null, firstHref: null, partial: pages > 1 };
  }
  const elsewhere = o.after !== null || (o.page ?? 1) > 1;
  return { from, to, total: null, page: null, pages: null, pageHref: null, nextHref: o.nextCursor ? o.href({ after: o.nextCursor, page: (o.page ?? 1) + 1 }) : null, prevHref: null, firstHref: elsewhere ? o.href({ after: null, page: null }) : null, partial: o.nextCursor !== null || elsewhere };
}

export async function LeadsV6Page({ ctx, query }: { ctx: LeadContext; query: Query }) {
  const { accessToken, userId, tenantId, tenant } = ctx;
  const lang = await getLang();
  const base = `/app/tenants/${tenantId}`;
  const simple = jobsScreens() !== "off";
  const words = wordsFor(lang, ["lv6.", "ld.source.", "lf.v6.", ...(simple ? ["jobs.pg.leads."] : [])]);
  const rawChip = one(query.chip);
  const chip: LeadChip | "all" = isLeadChip(rawChip) ? rawChip : "all";
  const q = (one(query.q) ?? "").trim().slice(0, 80);
  const open = one(query.open) ?? "";
  const cursor = one(query.after);
  // `?page=` is a numbered page (an API with `total` and `offset`); `?after=` the next page of an API without them
  const rawPage = Number(one(query.page) ?? "");
  const pageNo = Number.isInteger(rawPage) && rawPage >= 1 && rawPage <= 401 ? rawPage : null; // the API takes an offset up to 10000 (C1, #1789)
  // Next goes by the cursor (offset pages shift when leads come in), carrying the page number only as its label; a jump to a number goes by offset (planner, 25 Dec 2026)
  const after = typeof cursor === "string" && cursor.length > 0 && cursor.length <= 300 ? cursor : null;
  const lctx = { token: accessToken, tenantId, userId };
  // JOBS: "from [everywhere]" is `?source=` (a place the leads came from); it is read only under JOBS
  const rawSource = (one(query.source) ?? "").trim();
  const source = simple && /^[\w-]{1,40}$/.test(rawSource) ? rawSource : null;
  const href = (over: { chip?: LeadChip | "all"; open?: string | null; after?: string | null; source?: string | null; page?: number | null }): string => {
    const p = new URLSearchParams();
    const c = over.chip ?? chip;
    if (c !== "all") p.set("chip", c);
    if (q) p.set("q", q);
    const src = over.source === undefined ? source : over.source;
    if (src) p.set("source", src);
    const o = over.open === undefined ? open : over.open;
    if (o) p.set("open", o);
    if (over.after) p.set("after", over.after);
    if (over.page && over.page > 1) p.set("page", String(over.page));
    const s = p.toString();
    return `${base}/lead-desk${s ? `?${s}` : ""}`;
  };
  const canAdd = tenant.role !== "viewer";
  // the reads start now; the heading below does not wait for them
  const body = early(
    (async (): Promise<ReactNode> => {
      const handoffs = tenant.role !== "viewer" && outreachScreens() !== "off" ? await readHandoffs(lctx, true) : null;
      const ask = (page: number | null, cur: string | null) => readLeadsV6(lctx, { handoffs, after: cur, q, page: cur ? null : page, source, now: new Date(), newEnquiry: words["lv6.newenquiry"] ?? "New enquiry", unavailable: words["lv6.unavailable"] ?? "Details unavailable" });
      let read = await ask(pageNo, after);
      // the total may fall while somebody pages (junk is sorted out as it goes): a page that no longer exists shows the last one
      if (!after && pageNo && pageNo > 1 && typeof read.total === "number" && read.leadCount === 0 && read.total > 0) read = await ask(Math.min(pageNo, Math.ceil(read.total / DESK_PAGE), 401), null);
      const searched = searchRows(read.rows, q);
      const placed = simple ? fromSource(searched, source) : searched;
      // more than one page: the chips' own numbers would only count this page, so only "all" keeps a number (the API's total) and the others show none (owner, 25 Dec 2026: "all (25)" of 71)
      const shownPage = after ? (pageNo ?? 2) : read.offset ? Math.floor((read.offset ?? 0) / DESK_PAGE) + 1 : 1;
      const pager = pagerOf({ total: read.total ?? null, leadCount: read.leadCount ?? placed.length, offset: (shownPage - 1) * DESK_PAGE, nextCursor: read.nextCursor, after, page: shownPage, href: (o) => href({ open: null, ...o }) });
      const counts = pager.partial ? { ...chipCounts(placed), all: read.total ?? placed.length } : chipCounts(placed);
      const shown = chip === "all" ? placed : placed.filter((r) => r.chip === chip);
      const selected = placed.find((r) => r.key === open) ?? null;
      const touches: Touch[] | null = selected && selected.kind === "lead" ? ((await readTouches(lctx, selected.id))?.items ?? null) : null;
      const finder = placed.length === 0 && !read.unavailable ? await readFinderShown(accessToken, tenantId) : false; // (only the empty page speaks of it)
      return (
        <LeadsV6Body
          finder={finder}
          words={words}
          lang={lang}
          base={base}
          rows={shown}
          counts={counts}
          chip={chip}
          q={q}
          sourceNames={sourceNames(words)}
          selected={selected}
          touches={touches}
          chipHref={(c) => href({ chip: c, open: null })}
          rowHref={(r) => href({ open: r.key })}
          moreHref={null}
          pager={pager}
          canAdd={canAdd}
          unavailable={read.unavailable}
          mock={read.mock}
          simple={
            simple
              ? {
                  source,
                  sources: [...(read.sources ?? sourcesOf(searched)), ...(source && !(read.sources ?? sourcesOf(searched)).includes(source) ? [source] : [])].map((key) => ({ key, label: key === "finder" ? (words["lv6.finder"] ?? key) : key === "none" ? (words["lv6.nosource"] ?? key) : (sourceNames(words)[key] ?? key.replace(/_/g, " ")) })),
                  sourceHref: (s) => href({ source: s, open: null }),
                }
              : undefined
          }
        />
      );
    })(),
  );
  const t = makeT(words);
  return (
    <LeadsV6Shell words={words} lang={lang} base={base} help={helpTipFor(lang, base, "leads", true)} canAdd={canAdd}>
      {/* the real-data door's one line (the Owner only, while the workspace takes only made-up test people): this list is where the Owner looks for the leads that are not coming in (audit, 17 Dec 2026) */}
      <Part of={settle(doorNote({ token: accessToken, tenantId, role: tenant.role, lang }).then((note): ReactNode => (note ? <div className="mt-4">{note}</div> : null)))} fallback={null} />
      <Part of={settle(body)} fallback={<LeadsPlaceholder />} quiet={<InlineError text={t("lv6.na")} retry={t("lv6.retry")} />} />
    </LeadsV6Shell>
  );
}
