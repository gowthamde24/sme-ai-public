import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { InlineError } from "@/components/v2/app/ds/InlineError";
import { CallListLink, JobsList, type JobsSheet } from "@/components/v2/app/jobs/JobsList";
import { TellAssistant } from "@/components/v2/app/jobs/tell/LazyTellAssistant";
import { SampleChip } from "@/components/v2/app/jobs/SampleChip";
import { PageTop } from "@/components/v2/app/parts";
import { pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { listSuggestions, readJobs } from "@/lib/api/jobs";
import { getCallList } from "@/lib/api/campaigns";
import { requireUser } from "@/lib/auth/session";
import { withTruth } from "@/lib/jobs/truth";
import { JOB_FILTERS, shownJobs, type JobFilter } from "@/lib/jobs/types";
import { readPackCached } from "@/lib/packs/read";
import { employeeScreens, jobsScreens, tellScreens } from "@/lib/screens/flag";

import { readJobSwitchAction, setJobEnabledAction } from "./actions";
import { assistantTop } from "./assistant-top";
import { changeSearchAction, planJobAction, startPlanAction, startSuggestionAction, testPlanAction } from "./new/actions";
import { loadNewJobSheetAction } from "./sheet-actions";
import { readSheetLoad } from "./sheet-load";
import { describeAction, turnOnAction } from "./tell-actions";

export const metadata = { title: `AI Team · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/** /app/tenants/[tenantId]/jobs (JOBS, owner decision 19 Nov): the ONE AI Team page (owner, 23 Dec 2026): the assistant on top (EMPLOYEES), below it every job it runs for the shop, one plain line and a switch each, and "Start a job". Not there (404) while JOBS is off. Everyone who may open the workspace reads it; Owner and Admin switch. */
export default async function JobsRoute({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/jobs">) {
  if (jobsScreens() === "off") notFound();
  const { tenantId } = await params;
  if (!isCanonicalUuid(tenantId)) notFound();
  const { filter, new: openNew, tell } = await searchParams;
  const user = await requireUser();
  let role: string;
  try {
    role = (await fetchTenant(user.accessToken, tenantId)).role;
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    notFound();
  }
  const lang = await getLang();
  const words = wordsFor(lang, ["jobs."], ["nav.item.calllist", "camp.cl.sub", "emp.calls.retry"]);
  const owns = role === "owner" || role === "admin";
  const base = `/app/tenants/${tenantId}`;
  // "Tell your assistant what to do" (TELL_SCREENS; `?tell=1`): the job in your own words, a draft as plain fields, Turn it on. Owner and Admin; with the flag off the address is the plain Jobs page.
  if (tell === "1" && tellScreens() !== "off" && owns) {
    return (
      <main className={pageMain} lang={lang}>
        <Link href={`${base}/jobs`} prefetch={false} className="mb-2 inline-flex min-h-11 items-center text-[15px] font-semibold text-muted no-underline">
          {words["jobs.tell.back"]}
        </Link>
        <PageTop title={words["jobs.tell.title"] ?? "Tell your assistant what to do"} sub={words["jobs.tell.sub"]} />
        <div className="mt-5">
          <TellAssistant words={words} base={base} actions={{ describe: describeAction.bind(null, tenantId), turnOn: turnOnAction.bind(null, tenantId) }} />
        </div>
      </main>
    );
  }
  const modules = async () => (await readPackCached(user.accessToken, tenantId).catch(() => null))?.modules ?? null;
  const [read, top, calls] = await Promise.all([
    readJobs(user.accessToken, tenantId).then((l) => l && Promise.all(l.map((j) => withTruth(user.accessToken, tenantId, j)))),
    employeeScreens() !== "off" ? assistantTop({ token: user.accessToken, tenantId, base, lang, owns }) : null,
    // the call list is a full row only when somebody is on it (owner, 23 Dec 2026); else a small link, which also says when it could not be read
    role !== "viewer" && (await modules())?.includes("campaigns") ? getCallList(user.accessToken, tenantId, { limit: 1 }).then((r) => (r.items.length > 0 ? "open" : "empty"), () => "unread") : null,
  ]);
  const callList = calls ? { title: words["nav.item.calllist"], sub: calls === "open" ? words["camp.cl.sub"] : calls === "unread" ? words["jobs.page.calllist.unread"] : null } : null;
  const jobs = read && shownJobs(read);
  // the empty page offers the business type's suggested jobs (Owner and Admin start them; the others see no empty-state offer)
  const suggestions = jobs && jobs.length === 0 && owns ? ((await listSuggestions(user.accessToken, tenantId, await modules()))?.items ?? []).filter((x) => x.kind !== "researcher") : [];
  // the New job sheet (Owner and Admin): its ideas are read here only when the page needs them at once (no jobs yet: three live cards; `?new=1`: the sheet is open); otherwise the sheet asks when it is opened
  const sheet: JobsSheet | null = owns
    ? {
        actions: { plan: planJobAction.bind(null, tenantId), start: startPlanAction.bind(null, tenantId), test: testPlanAction.bind(null, tenantId), search: changeSearchAction.bind(null, tenantId), load: loadNewJobSheetAction.bind(null, tenantId) },
        load: jobs && (jobs.length === 0 || openNew === "1") ? await readSheetLoad(user.accessToken, tenantId).catch((error) => (error instanceof ApiAuthError ? redirect("/login") : null)) : null,
        open: openNew === "1",
      }
    : null;
  const f: JobFilter = typeof filter === "string" && (JOB_FILTERS as readonly string[]).includes(filter) ? (filter as JobFilter) : "all";
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["jobs.page.title"] ?? "Your AI team"} sub={words["jobs.page.sub"]} />
      {top ? <div className="mt-5 mb-8">{top}</div> : null}
      {jobs?.some((j) => j.sample) ? (
        <p data-part="sample-jobs" className="m-0 mb-3">
          <SampleChip words={words} note />
        </p>
      ) : null}
      {jobs ? (
        <JobsList jobs={jobs} filter={f} words={words} base={base} actions={owns ? { setEnabled: setJobEnabledAction.bind(null, tenantId), look: readJobSwitchAction.bind(null, tenantId) } : null} suggestions={suggestions} suggestionActions={owns ? { start: startSuggestionAction.bind(null, tenantId) } : null} sheet={sheet ?? { actions: null, load: null, open: false }} tellHref={owns && tellScreens() !== "off" ? `${base}/jobs?tell=1` : null} callList={callList} />
      ) : (
        <>
          <div data-part="jobs-na">
            <InlineError text={words["jobs.page.unread"]} retry={words["emp.calls.retry"]} />
          </div>
          {callList ? <CallListLink {...callList} base={base} /> : null}
        </>
      )}
    </main>
  );
}
