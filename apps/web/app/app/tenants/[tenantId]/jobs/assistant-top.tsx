import { redirect } from "next/navigation";

import { EmployeeList } from "@/components/v2/app/employees/EmployeeList";
import { InlineError } from "@/components/v2/app/ds/InlineError";
import { wordsFor } from "@/i18n/app-words";
import type { Lang } from "@/i18n/lang";
import { getMembers } from "@/lib/ai-team/members";
import { ApiAuthError } from "@/lib/api/client";
import { readEmployeeResults } from "@/lib/api/employee-results";
import { getEmployees } from "@/lib/api/employees";
import { getTalkTraining } from "@/lib/api/talk-training";
import { readAssistantStatus } from "@/lib/assistant-status/source";
import { assistantStatusScreens, talkTrainingScreens } from "@/lib/screens/flag";

import { loadEmployeeAction, setEmployeeStatusAction } from "../employees/actions";
import { goLiveOrPauseAction } from "../my-assistant-actions";

/** The top of the AI Team page (EMPLOYEES): the assistant, and any further AI employee, with what each did today. A list that cannot be read says so, with "Try again": the jobs below still show. Called, not drawn as a tag: it reads. */
export async function assistantTop({ token, tenantId, base, lang, owns, owner }: { /** the Owner alone has Go live / Pause */ owner: boolean; token: string; tenantId: string; base: string; lang: Lang; owns: boolean }) {
  const words = wordsFor(lang, ["emp.", "outcome.cat.", "nav.assistant.", "mya.pause", "mya.live", "mya.err.", "mya.missing."], ["mya.g.sub.held"]);
  const orNull = (error: unknown) => {
    if (error instanceof ApiAuthError) redirect("/login");
    return null;
  };
  const [data, days, assistant, callsStart, results] = await Promise.all([
    getEmployees(token, tenantId).catch(orNull),
    // what each member did today (C1's /ai-team/members): optional, a read that fails draws no numbers
    getMembers(token, tenantId).catch(orNull),
    // the same state the menu shows beside "My assistant"
    readAssistantStatus(token, tenantId),
    // the language a real call starts in (Owner and Admin may read it); not known = the card names no language
    owns && talkTrainingScreens() ? getTalkTraining(token, tenantId).then((s) => s.lineLanguage ?? null, orNull) : null,
    // what each employee's calls came to in 7 days: optional, not read = no line (the employee's own page says so)
    readEmployeeResults(token, tenantId).catch(orNull),
  ]);
  if (!data)
    return (
      <div data-part="emp-na">
        <InlineError text={words["emp.unread"]} retry={words["emp.calls.retry"]} />
      </div>
    );
  return <EmployeeList employees={data.employees} limit={data.limit} words={words} base={base} canAdd={owns} days={days} results={results === "unread" ? null : results} lang={lang} assistant={assistantStatusScreens() === "off" ? undefined : (assistant?.state ?? null)} main={{ status: assistant, act: owner ? goLiveOrPauseAction.bind(null, tenantId) : null, callsStart }} actions={owns ? { setStatus: setEmployeeStatusAction.bind(null, tenantId), look: loadEmployeeAction.bind(null, tenantId) } : null} />;
}
