import { ALL_SETTINGS } from "@/lib/jobs/redirect";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { ChevronRight } from "lucide-react";
import { cache } from "react";

import { JobPage } from "@/components/v2/app/jobs/detail/JobPage";
import { AssignPicker } from "@/components/v2/app/employees/LazyAssignPicker";
import { SampleChip } from "@/components/v2/app/jobs/SampleChip";
import type { JobPageActions, WhoExtra } from "@/components/v2/app/jobs/detail/types";
import { mutedText, pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { whenIn } from "@/lib/ai-team/members";
import { listCalls } from "@/lib/api/calls";
import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { getSchedulerSettings } from "@/lib/api/scheduler";
import { isCanonicalUuid } from "@/lib/api/crm";
import { readWhoTarget, readWhoVoices } from "@/lib/api/job-who";
import { getJob } from "@/lib/api/jobs";
import { requireUser } from "@/lib/auth/session";
import { readAssignable } from "@/lib/employees/assign";
import { detailForScreen } from "@/lib/jobs/test-call";
import { setupPlace } from "@/lib/jobs/ok-place";
import { agoOf } from "@/lib/jobs/detail";
import { jobNameKey } from "@/lib/jobs/types";
import { designV6, jobsScreens, talkTrainingScreens, voicePickerScreens } from "@/lib/screens/flag";

import { assignEmployeeAction } from "../../assign-actions";
import { readJobSwitchAction, setJobEnabledAction } from "../actions";
import { addJobFaqAction, removeJobFaqAction, renameJobAction, setJobFindsOutAction, setJobFollowUpNameAction, setJobQualificationAction, setJobSettingAction, setJobSpeaksAction, testJobAction } from "./actions";

export const dynamic = "force-dynamic";
const clock = (): number => Date.now();

/** The page and its title ask for the same job: one request. */
const load = cache(async (tenantId: string, jobId: string) => {
  const user = await requireUser();
  let role: string;
  try {
    role = (await fetchTenant(user.accessToken, tenantId)).role;
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    notFound();
  }
  const detail = await getJob(user.accessToken, tenantId, jobId);
  return { role, detail, token: user.accessToken };
});

/** The tab's title is the job's name (the one the owner gave it, else the plain name). */
export async function generateMetadata({ params }: PageProps<"/app/tenants/[tenantId]/jobs/[jobId]">): Promise<Metadata> {
  if (jobsScreens() === "off") return { title: `AI Team · ${BRAND_NAME}` };
  const { tenantId, jobId } = await params;
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(jobId)) return { title: `AI Team · ${BRAND_NAME}` };
  const { detail } = await load(tenantId, jobId);
  const name = detail ? (detail.job.customName ?? wordsFor(await getLang(), ["jobs.kind."])[jobNameKey(detail.job.kind)] ?? "AI Team") : "AI Team";
  return { title: `${name} · ${BRAND_NAME}` };
}

/** /app/tenants/[tenantId]/jobs/[jobId] (JOBS, owner decision 19 Nov): ONE job's page. Not there (404) while JOBS is off. Everyone who may open the workspace reads it; Owner and Admin change it. */
export default async function JobRoute({ params }: PageProps<"/app/tenants/[tenantId]/jobs/[jobId]">) {
  if (jobsScreens() === "off") notFound();
  const { tenantId, jobId } = await params;
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(jobId)) notFound();
  const { role, detail, token } = await load(tenantId, jobId);
  if (!detail) notFound();
  const lang = await getLang();
  const words = wordsFor(lang, ["jobs."]);
  const base = `/app/tenants/${tenantId}`;
  const decides = role === "owner" || role === "admin";
  const actions: JobPageActions | null = decides
    ? {
        setEnabled: setJobEnabledAction.bind(null, tenantId, jobId),
        look: readJobSwitchAction.bind(null, tenantId, jobId),
        rename: renameJobAction.bind(null, tenantId, jobId),
        setSetting: setJobSettingAction.bind(null, tenantId, jobId),
        setFollowUpName: setJobFollowUpNameAction.bind(null, tenantId, jobId),
        setFindsOut: setJobFindsOutAction.bind(null, tenantId, jobId),
        addFaq: addJobFaqAction.bind(null, tenantId, jobId),
        removeFaq: removeJobFaqAction.bind(null, tenantId, jobId),
        test: testJobAction.bind(null, tenantId, jobId),
        setSpeaks: setJobSpeaksAction.bind(null, tenantId, jobId),
        setQualification: setJobQualificationAction.bind(null, tenantId, jobId),
      }
    : null;
  // Who talks: the play buttons use the voice-pick route (the recorded sample of one catalogue voice) when it is on; the command offers the visits job (a read of the jobs list)
  const whoExtra: WhoExtra | null =
    decides && detail.who
      ? { sampleEndpoint: voicePickerScreens() === "off" ? null : `${base}/voice-pick`, target: await readWhoTarget(token, tenantId, detail), changeJob: setJobSpeaksAction.bind(null, tenantId), voices: await readWhoVoices(token, tenantId) }
      : null;
  const name = detail.job.customName ?? words[jobNameKey(detail.job.kind)] ?? "";
  const answers = detail.job.kind === "answer_calls";
  // the API keeps no run time for this member: its last run is the shop's last incoming call (tests left out). A read that fails says nothing.
  const lastAt = answers && !detail.job.lastRunAt ? await listCalls(token, tenantId, null, "incoming").then((p) => p.items.find((c) => c.direction === "inbound" && !c.testCall && !c.sandbox && !c.simulated)?.createdAt ?? null, (error) => (error instanceof ApiAuthError ? redirect("/login") : null)) : null;
  // an incoming call opens with the greeting of My assistant (app/telephony/call_opening.py): the Owner changes it there and comes back here
  const greetingHref = answers && role === "owner" && designV6() && talkTrainingScreens() ? `${base}/ai-team/training?section=voice&from=${jobId}` : null;
  // the visits job's example uses the shop's own reminder time (Settings, reminders); one that cannot be read leaves the usual two hours
  const reminder =
    detail.job.kind === "store_visits" && detail.effectInputs
      ? await getSchedulerSettings(token, tenantId).then(
          (s): Record<string, number> => (s.reminder_heads_up_enabled ? { remind_min: s.reminder_heads_up_minutes } : { remind_off: 1 }),
          (error) => (error instanceof ApiAuthError ? Promise.reject(error) : null),
        )
      : null;
  // Who does it: only the Owner or an Admin, only when the workspace has an AI employee besides the main assistant that is on
  const assignable = decides ? await readAssignable(token, tenantId) : null;
  return (
    <main className={pageMain} lang={lang}>
      <nav aria-label={words["jobs.page.title"]} className="mb-4 flex items-center gap-1.5 text-sm text-muted">
        <Link href={`${base}/jobs`} prefetch={false} className="inline-flex min-h-11 items-center text-muted no-underline">
          {words["jobs.page.title"] ?? "Your AI team"}
        </Link>
        <ChevronRight aria-hidden="true" className="size-4" />
        <span aria-current="page" className="font-semibold text-ink">
          {name}
        </span>
        {detail.job.sample ? <SampleChip words={words} note className="ml-2" /> : null}
      </nav>
      <JobPage detail={reminder ? { ...detailForScreen(detail), effectInputs: { ...detail.effectInputs, ...reminder } } : detailForScreen(detail)} words={words} base={base} lang={lang} ago={agoOf(detail.job.lastRunAt, clock())} actions={actions} allSettingsHref={ALL_SETTINGS[detail.job.kind] ? `${base}${ALL_SETTINGS[detail.job.kind]}` : null} setupHref={setupPlace(base, detail.job.kind)} whoExtra={whoExtra} greetingHref={greetingHref} lastCall={lastAt ? whenIn(lastAt, lang) : null} />
      {assignable && detail.job.assignId ? (
        <div className="mt-6 max-w-3xl">
          <AssignPicker words={wordsFor(lang, ["asg."])} employees={assignable} assign={assignEmployeeAction.bind(null, tenantId, "job", detail.job.assignId)} current={detail.job.employeeId} />
        </div>
      ) : null}
      {assignable && detail.job.assignId === null ? <p className={`${mutedText} mt-6 max-w-3xl`}>{wordsFor(lang, ["asg.job.first"])["asg.job.first"]}</p> : null}
    </main>
  );
}
