import NextLink from "next/link";
import { IntentLink as Link } from "../../NavGroups"; // (no automatic prefetch: this screen refreshes itself while a call is live, and every refresh would ask for every Link in sight again)
import type { ReactNode } from "react";

import { EmptyNext } from "@/components/v2/app/ds/EmptyNext";
import { BeforeYouCall } from "@/components/v2/app/lead-desk/BeforeYouCall";
import { LinkTabs } from "@/components/v2/app/ds/LinkTabs";
import { PageHeader } from "@/components/v2/app/ds/PageHeader";
import type { TeachActions } from "@/components/v2/app/ds/TeachThis";
import type { DecisionResult } from "@/components/v2/app/today/actions-types";
import type { CallCounts, CallDetail, CallRow } from "@/lib/api/calls";
import { CALL_BUCKETS } from "@/lib/calls/buckets";
import type { TimelineItem } from "@/lib/api/customer-timeline";
import { byStatus, callsHref, lineOptions, narrow, type CallsQuery } from "@/lib/calls/filter";
import { statusCounts } from "@/lib/calls/status";
import type { CallStatusWord } from "@/lib/api/calls";
import { refuseWhy } from "@/lib/calls/view";

import { btnQuiet, pageMain } from "../../ui";
import { makeT, type Words } from "../../words";
import { CallPanel, type BookVisitBits } from "./CallPanel";
import { CallClose } from "./CallToggle";
import { CallsFilters } from "./CallsFilters";
import { CallsFiltersSimple } from "./CallsFiltersSimple";
import { CallsSearch } from "./CallsSearch";
import { CallsTable } from "./CallsTable";
import { LiveStrip } from "./Lazy";
import type { ReportComplaint } from "./ComplaintBox";
import type { LiveControlsProps } from "./LiveControls";
import { quietButton } from "@/components/v2/quiet-button";
import type { RefusalProps } from "./RefusalCheck";

export type CallsV6Props = {
  words: Words;
  lang: string;
  base: string;
  query: CallsQuery;
  /** the calls the API sent (null: they could not be read) */
  calls: readonly CallRow[] | null;
  now: number;
  olderHref: string | null;
  /** the calls on this page are only part of them (an Older page exists, or this page was reached through it) */
  partial?: boolean;
  /** the call in the address: opened under its row. null = nothing is open (the page never opens one by itself) */
  selectedId: string | null;
  /** the table's short time: "10:22 pm" today, "12 Nov" before */
  shortWhen: (iso: string) => string;
  /** the open call: the detail, or null when it could not be read */
  selected: { call: CallDetail | null; timeline: readonly TimelineItem[] | null } | null;
  when: (iso: string) => string;
  language: string | null;
  canRead: boolean;
  teach: TeachActions | null;
  complaint?: ReportComplaint | null;
  /** the bound answer for "Did they ask not to be called?" (Owner, Admin) */
  refusal?: RefusalProps["answer"];
  /** "Edit name" for the open call */
  editName?: ReactNode;
  approve: ((quoteId: string, type: string) => Promise<DecisionResult>) | null;
  /** "Book this visit" on a call that asked for one (Owner, Admin, Sales; C1, 22 Dec 2026) and the free times to pick from; absent or null = no button */
  bookVisit?: BookVisitBits | null;
  liveControls: Omit<LiveControlsProps, "words"> | null;
  /** the "?" of the page (design system v6), drawn by the page */
  help: ReactNode;
  /** the Owner's "Place a test call" address; null where there is none */
  testHref: string | null;
  /** the page reads itself again while a call is live */
  repoll: ReactNode;
  /** CALLS_PANEL: "Hear it yourself" and "Before you start calling", drawn by the page between the header and the filters; null = nothing */
  top?: ReactNode;
  /** JOBS (the simplicity pass): the status, the date and the search are one sentence with the choice inside, the number is under "More choices" */
  simple?: boolean;
  /** How many calls are in each tab (`GET /calls/counts`); null = the API has no such route (yet) or it could not be read: no tabs, the plain list as before */
  counts?: CallCounts | null;
  /** CALL_SEARCH_SCREENS, Owner and Admin: the address of "Search inside calls" (the words said on calls); null = no link */
  searchInside?: string | null;
};

/**
 * The Calls page of design system v6 (owner, 13 Nov 2026): the header and search, the live strip when calls are live, the status chips with counts and the date and number dropdowns, and the list over the full width; the call in the address is opened right under its
 * row (owner, 27 Dec 2026), on a phone too. An opened call that the list does not hold (an older one, or one the filters leave out) gets its own row on top. An empty workspace shows its next step ("Make a test call"). Server markup; the live strip and the panel's interactive parts are chunks of their own.
 */
export function CallsV6(p: CallsV6Props) {
  const t = makeT(p.words);
  const why = (reason: string | null) => p.words[`ph.why.${refuseWhy(reason)}`] ?? "";
  const all = p.calls ?? [];
  const narrowed = narrow(all, p.query, p.now, p.words, why);
  // The numbers on the status chips (review, 25 Dec 2026): the whole workspace's numbers from the API while nothing narrows the list; the rows on the page when the page holds every call; else none (they would count this page only)
  const plainList = p.query.bucket === "all" && p.query.when === "any" && p.query.line === null && p.query.q === "";
  const counts: Record<CallStatusWord | "all", number> | null =
    plainList && p.counts ? { ...p.counts.statuses, all: p.counts.buckets.all } : p.partial ? null : statusCounts(narrowed);
  const shown = byStatus(narrowed, p.query.status);
  const live = all.filter((c) => c.live);
  const open = p.selectedId !== null;
  const call = p.selected?.call ?? null;
  const listed = shown.some((c) => c.id === p.selectedId);
  const rows = call && !listed ? [call, ...shown] : shown;
  // the same person only by the saved customer the API names on both calls, never by a name or a number that looks alike
  const others = call?.leadId ? all.filter((c) => c.leadId === call.leadId && c.id !== call.id).slice(0, 5) : [];
  const filtered = p.query.status !== "all" || p.query.when !== "any" || p.query.line !== null || p.query.q !== "" || p.query.bucket !== "all";
  const emptyPage = p.calls !== null && all.length === 0 && !open && p.query.bucket === "all";
  // the tabs All | Incoming | Outgoing | Missed | Test | Other, each a real link to `?bucket=` (the other choices of the address are kept); the counts overlap and are shown as the API sent them
  const tabs = p.counts ? (
    <LinkTabs
      label={t("calls6.tabs.label")}
      part="calls-tabs"
      className="!mt-4"
      // "Other" (calls with no sales or campaign purpose) is no tab: each of them is already under Incoming or Outgoing (owner's walkthrough, 23 Dec); an old ?bucket=other address still lists them
      tabs={CALL_BUCKETS.filter((b) => b !== "other").map((b) => ({ key: b, label: t(`calls6.tab.${b}`), href: callsHref(p.base, { ...p.query, bucket: b }), current: p.query.bucket === b, count: p.counts?.buckets[b] ?? null }))}
    />
  ) : null;
  const header = (
    <PageHeader
      title={t("calls6.title")}
      sub={t("calls6.sub")}
      right={
        emptyPage ? null : (
          <>
            {p.testHref ? (
              <Link href={p.testHref} className="inline-flex min-h-11 items-center rounded-xl bg-brand px-4 text-[13px] font-bold text-on-brand" data-part="test-call-entry">
                {t("calls6.test")}
              </Link>
            ) : null}
            {p.simple ? null : <CallsSearch words={p.words} base={p.base} query={p.query} />}
            {p.searchInside ? (
              <NextLink href={p.searchInside} prefetch={false} data-part="search-inside" className="inline-flex min-h-11 items-center rounded-xl border border-line bg-surface px-4 text-[13px] font-semibold text-ink hover:bg-surface-2">
                {t("cs.open")}
              </NextLink>
            ) : null}
          </>
        )
      }
    />
  );
  if (emptyPage)
    return (
      <main className={pageMain} lang={p.lang} data-screen="calls">
        {p.help}
        {header}
        {p.top ? (
          <div className="mt-4">{p.top}</div>
        ) : (
          <div className="mt-4">
            <BeforeYouCall words={p.words} />
          </div>
        )}
        <div className="mt-8">
          <EmptyNext title={t("calls6.empty.title")} text={t(p.testHref ? "calls6.empty.text" : "calls6.empty.talk.text")} action={{ href: p.testHref ?? `${p.base}/my-assistant`, label: t(p.testHref ? "calls6.empty.action" : "calls6.empty.talk") }} help={p.testHref ? t("calls6.empty.help") : null} />
        </div>
      </main>
    );
  const missing = (
    <div id={`call-open-${p.selectedId}`} className="flex flex-wrap items-center justify-between gap-3 border-t border-line p-4 first:border-t-0" data-part="call-panel-missing">
      <p role="alert" className="m-0 text-sm text-muted">
        {t("calls6.panel.unread")}
      </p>
      <CallClose id={p.selectedId ?? ""} href={callsHref(p.base, p.query)}>
        {t("calls6.close")}
      </CallClose>
    </div>
  );
  const openPart = call ? (
    <CallPanel lang={p.lang} words={p.words} base={p.base} query={p.query} call={call} timeline={p.selected?.timeline ?? null} when={p.when} language={p.language} canRead={p.canRead} teach={p.teach} complaint={p.complaint} approve={p.approve} bookVisit={p.bookVisit ?? null} now={p.now} liveControls={p.liveControls} others={others} editName={p.editName} refusal={p.refusal ?? null} />
  ) : (
    missing
  );
  return (
    <main className={`${pageMain} lg:pb-28`} lang={p.lang} data-screen="calls">
      {p.help}
      {header}
      {tabs}
      {/* the rules are shown once: the panel (`top`) has them open; without it they are folded here */}
      {p.top ? null : (
        <div className="mt-4">
          <BeforeYouCall words={p.words} open={false} />
        </div>
      )}
      <div className="mt-4 flex flex-col gap-4">
        {p.top}
        <div>
          {p.simple ? <CallsFiltersSimple words={p.words} base={p.base} query={p.query} counts={counts} lines={lineOptions(all)} shown={shown.length} total={all.length} /> : <CallsFilters words={p.words} base={p.base} query={p.query} counts={counts} lines={lineOptions(all)} />}
        </div>
        <LiveStrip
          words={p.words}
          calls={live.map((c) => ({ id: c.id, who: c.who || t("ph.dir.inbound"), direction: c.direction, elapsedS: c.elapsedS, answered: c.answeredAt !== null, href: callsHref(p.base, p.query, c.id) }))}
        />
        <div className="flex min-w-0 flex-col gap-3">
          {p.calls === null ? (
            <p role="alert" className="m-0 rounded-xl border border-line bg-surface p-4 text-sm text-muted">
              {t("ph.unread")}
            </p>
          ) : null}
          {open && !call && !listed ? <div className="rounded-xl border border-line bg-surface">{missing}</div> : null}
          {rows.length > 0 ? (
            <CallsTable words={p.words} base={p.base} query={p.query} items={rows} selectedId={p.selectedId} openPart={openPart} when={p.shortWhen} />
          ) : p.calls !== null ? (
            <div className="rounded-xl border border-line bg-surface p-6 text-center" data-part="calls-none">
              <p className="m-0 font-display text-lg font-semibold">{t("calls6.none.title")}</p>
              <p className="m-0 mt-1 text-base text-muted">{t("calls6.none.text")}</p>
              {filtered ? (
                <Link href={callsHref(p.base, {})} className={`${btnQuiet} mt-3`}>
                  {t("calls6.none.clear")}
                </Link>
              ) : null}
            </div>
          ) : null}
          {p.olderHref ? (
            <Link href={p.olderHref} className={`${quietButton} self-start`}>
              {t("ph.older")}
            </Link>
          ) : null}
        </div>
      </div>
      {p.repoll}
    </main>
  );
}
