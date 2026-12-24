import { redirect } from "next/navigation";

import { EmployeeList } from "@/components/v2/app/employees/EmployeeList";
import { InlineError } from "@/components/v2/app/ds/InlineError";
import { wordsFor } from "@/i18n/app-words";
import type { Lang } from "@/i18n/lang";
import { getMembers } from "@/lib/ai-team/members";
import { ApiAuthError } from "@/lib/api/client";
import { getEmployees } from "@/lib/api/employees";
import { readAssistantStatus } from "@/lib/assistant-status/source";
import { assistantStatusScreens } from "@/lib/screens/flag";

import { loadEmployeeAction, setEmployeeStatusAction } from "../employees/actions";

/** The top of the AI Team page (EMPLOYEES): the assistant, and any further AI employee, with what each did today. A list that cannot be read says so, with "Try again": the jobs below still show. Called, not drawn as a tag: it reads. */
export async function assistantTop({ token, tenantId, base, lang, owns }: { token: string; tenantId: string; base: string; lang: Lang; owns: boolean }) {
  const words = wordsFor(lang, ["emp.", "outcome.cat.", "nav.assistant."]);
  const orNull = (error: unknown) => {
    if (error instanceof ApiAuthError) redirect("/login");
    return null;
  };
  const [data, days, assistant] = await Promise.all([
    getEmployees(token, tenantId).catch(orNull),
    // what each member did today (C1's /ai-team/members): optional, a read that fails draws no numbers
    getMembers(token, tenantId).catch(orNull),
    // the same state the menu shows beside "My assistant"
    readAssistantStatus(token, tenantId),
  ]);
  if (!data)
    return (
      <div data-part="emp-na">
        <InlineError text={words["emp.unread"]} retry={words["emp.calls.retry"]} />
      </div>
    );
  return <EmployeeList employees={data.employees} limit={data.limit} words={words} base={base} canAdd={owns} days={days} lang={lang} assistant={assistantStatusScreens() === "off" ? undefined : (assistant?.state ?? null)} actions={owns ? { setStatus: setEmployeeStatusAction.bind(null, tenantId), look: loadEmployeeAction.bind(null, tenantId) } : null} />;
}
