import { redirect } from "next/navigation";

import { getAiUsage, type AiUsage } from "@/lib/api/ai-usage";
import { ApiAuthError } from "@/lib/api/client";
import { escalate } from "@/lib/api/failure";
import { getUsageByEmployee, type UsageByEmployee } from "@/lib/api/usage-by-employee";

/** A read that may fail: null then (the screen says so or leaves the part out); only a rejected session leaves the page. */
async function soft<T>(run: () => Promise<T>): Promise<T | null> {
  try {
    return await run();
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    escalate(error);
    return null;
  }
}

/** How much of the limit for help inside the app is used; null when it cannot be read (then nothing is shown). */
export const readAiLimit = (token: string, tenantId: string): Promise<AiUsage | null> => soft(() => getAiUsage(token, tenantId));

const SAMPLE_AI: AiUsage = { today_percent: 42, month_percent: 18, resets_at_today: "2026-12-05T18:30:00Z", resets_at_month: "2027-01-01T18:30:00Z", state: "ok" };
const person = (employeeId: string, name: string, role: string, isDefault: boolean, calls: number, minutes: number) => ({ employeeId, name, role, isDefault, status: "active", spentPaise: 0, spentText: "", calls, minutes, avgPaisePerCall: null, avgPerCallText: null, avgCallSeconds: null, share: null });
const SAMPLE_PEOPLE: UsageByEmployee = {
  days: 30, totalSpentPaise: 0, totalSpentText: "", employees: [person("e1", "Reception", "assistant", true, 58, 144.4), person("e2", "Lead follow-up", "follow_up", false, 21, 36.2)],
  searches: { spentPaise: 0, spentText: "", searches: 0, share: null }, balancePaise: 0, balanceText: "", dailySpendPaise: null, runwayDays: null, runwayText: null, spent24hPaise: 0, spent24hText: "", calls30d: 79, lastTopUp: null,
};

/** The limit, and the calls and minutes of the last 30 days, for the pages without money (`mock` = invented numbers). `charged` false = a shop whose calls are free: its calls are shown only when the API says that it counted the calls themselves (`realCalls`); an older API knows charged calls only and would say "none", so the part is left out then, when it cannot be read, and when none was answered (missed calls are not counted here, so "no calls" could be false). */
export async function readUsed(token: string, tenantId: string, mock: boolean, charged: boolean): Promise<{ ai: AiUsage | null; people?: UsageByEmployee | null }> {
  if (mock) return { ai: SAMPLE_AI, people: SAMPLE_PEOPLE };
  const [ai, people] = await Promise.all([readAiLimit(token, tenantId), soft(() => getUsageByEmployee(token, tenantId, 30))]);
  return charged || (people?.realCalls && people.employees.some((e) => e.calls > 0)) ? { ai, people } : { ai };
}
