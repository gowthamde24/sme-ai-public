import { Plus } from "lucide-react";
import Link from "next/link";

import { CALL_LANG_NAMES, type CallLang } from "@/lib/assistant/types";
import { whenIn, type MemberDay } from "@/lib/ai-team/members";
import type { TeamResults } from "@/lib/api/employee-results";
import type { AssistantState, AssistantStatus } from "@/lib/assistant-status/types";
import { callCategoryKey } from "@/lib/calls/category-word";
import type { Employee, EmployeeStatus } from "@/lib/employees/types";
import { employeeCopyScreens } from "@/lib/screens/flag";

import { btnMainLink, pillGreen, pillAmber, pillNeutral, btnQuiet, surface } from "../ui";
import { makeT, type Words } from "../words";
import type { GoLiveAct } from "../my-assistant/GoLiveButton";
import { MainSwitch } from "./MainSwitch";
import { EmployeeSwitch, type EmployeeListActions } from "./EmployeeSwitch";

const chip = (s: EmployeeStatus) => (s === "on" ? pillGreen : s === "paused" ? pillAmber : pillNeutral);

/** The main assistant's switch: what the status says and the Owner's Go live / Pause (null = this person may not). `callsStart` = the language its calls really start in, when it is known. */
export type MainAssistant = { status: AssistantStatus | null; act: GoLiveAct | null; callsStart: string | null };

/** One card for each AI employee: a round initial, the name, the role, the languages, the status, today's calls, and Turn on or Pause. */
function Card({ e, base, words, actions, day = null, lang = "en", assistant, main: mainAssistant = null, only = false, week = null }: { /** its answered calls and their visits in 7 days */ week?: { callsAnswered: number; visitsBooked: number } | null; main?: MainAssistant | null; e: Employee; base: string; words: Words; actions: EmployeeListActions | null; day?: MemberDay | null; lang?: string; assistant?: AssistantState | null; /** the only AI employee: its line does not speak of others */ only?: boolean }) {
  const t = makeT(words);
  const status = e.status;
  const roleName = e.copy ? t("emp.copy.role") : (e.roleTitle ?? t(`emp.role.${e.roleCode}`));
  // the main assistant's languages are not what its calls start in (the card said English while calls start in Telugu): the language of the line, or nothing
  const langs = (e.isDefault ? (mainAssistant?.callsStart ? [mainAssistant.callsStart] : []) : e.languages).map((l) => CALL_LANG_NAMES[l as CallLang] ?? l).join(" · ");
  // the main assistant answers customers only when the assistant is live: until then it says what the menu says, never "On" (one source: assistant/status); a state that could not be read says so
  const main = e.isDefault && status === "on";
  // beside "calls answered" (incoming, no tests) the older number says what it is: every call, tests too; said once, on the line of the day when there is one
  const today = e.callsToday === 0 ? t("emp.no_calls") : week ? (day && day.calls > 0 ? "" : t("emp.res.all", { n: e.callsToday })) : e.callsToday === 1 ? t("emp.calls_today.one") : t("emp.calls_today", { n: e.callsToday });
  const line = [langs, today].filter(Boolean).join(" · ");
  const top = (
    <>
      <span aria-hidden="true" className="grid size-11 shrink-0 place-items-center rounded-full bg-brand-bg text-lg font-bold text-brand-text">
        {e.name.trim().charAt(0).toUpperCase()}
      </span>
      <div className="min-w-0 flex-1">
        <h2 className="m-0 text-[17px] font-semibold leading-snug text-ink">
          <Link href={`${base}/employees/${e.id}`} prefetch={false} className="text-ink no-underline hover:underline">
            {e.name}
          </Link>
        </h2>
        <p className="m-0 text-[15px] text-muted">{e.isDefault ? t("emp.default") : roleName}</p>
      </div>
    </>
  );
  const rest = (
    <>
      {line ? <p className="m-0 text-sm text-muted">{line}</p> : null}
      {week ? (
        <p data-part="emp-week" className="m-0 text-[15px] text-ink">
          {t("emp.res.week", { calls: week.callsAnswered, visits: week.visitsBooked })}
        </p>
      ) : null}
      {day && day.calls > 0 ? (
        <>
          <p data-part="emp-today" className="m-0 text-[15px] font-semibold text-ink">{t(week ? "emp.res.all_day" : "emp.m.today", { calls: day.calls, answered: day.answered, interested: day.interested, minutes: day.minutes })}</p>
          {day.last.length > 0 ? (
            <ul data-part="emp-last" aria-label={t("emp.m.last")} className="m-0 flex list-none flex-col divide-y divide-line p-0 text-[14px]">
              {day.last.map((c, i) => (
                <li key={`${c.at}-${i}`} className="flex items-baseline justify-between gap-3 py-1.5">
                  <span className="min-w-0 text-ink">
                    {t(c.inbound ? "emp.m.in" : "emp.m.out")} · {c.category && words[callCategoryKey(c.category)] ? t(callCategoryKey(c.category)) : t(`emp.m.state.${c.state}`)}
                  </span>
                  <span className="shrink-0 tabular-nums text-muted">{whenIn(c.at, lang)}</span>
                </li>
              ))}
            </ul>
          ) : null}
        </>
      ) : null}
      {/* never "answers every call" under a switch that is off */}
      {e.isDefault && (!main || !assistant || assistant === "live") ? <p className="m-0 text-sm text-muted">{t(only && words[`emp.role.${e.roleCode}.d`] ? `emp.role.${e.roleCode}.d` : "emp.default.d")}</p> : null}
      <div className="flex flex-wrap items-center gap-2">
        <Link href={`${base}/employees/${e.id}`} prefetch={false} className={btnQuiet}>
          {t("emp.open")}
        </Link>
      </div>
    </>
  );
  const held = main && mainAssistant?.status?.heldBySupport === true && mainAssistant.status.state !== "live";
  return (
    <li data-part="emp-card" data-employee={e.id} className={`${surface} flex flex-col gap-3`}>
      {actions && !e.isDefault ? (
        <EmployeeSwitch id={e.id} name={e.name} initial={status} words={words} actions={actions} top={top}>
          {rest}
        </EmployeeSwitch>
      ) : main && mainAssistant?.status && mainAssistant.act && !held ? (
        <MainSwitch name={e.name} status={mainAssistant.status} words={words} base={base} act={mainAssistant.act} top={top}>
          {rest}
        </MainSwitch>
      ) : (
        <>
          <div className="flex items-start gap-3">
            {top}
            {!main ? (
              <span className={chip(status)} data-part="emp-status">{t(`emp.status.${status}`)}</span>
            ) : assistant === undefined ? null : assistant === null ? (
              <span className={`${pillNeutral} max-w-[9rem] whitespace-normal text-left`} data-part="emp-status">{t("emp.status.unread")}</span>
            ) : (
              <span className={assistant === "live" ? pillGreen : pillAmber} data-part="emp-status">{assistant === "live" ? t("emp.status.on") : t(`nav.assistant.${assistant}`)}</span>
            )}
          </div>
          {held ? <p data-part="emp-held" className="m-0 text-[15px] text-ink">{t("mya.g.sub.held")}</p> : null}
          {rest}
        </>
      )}
    </li>
  );
}

/**
 * The top of the AI Team page (owner, 23 Dec 2026: ONE page, the assistant first, its jobs below): a card for the assistant and for each further AI employee. A shop with one employee sees just its card: no count, no "You have 1 AI employee". With room for more, "New AI employee"
 * and the count are there; at a plan's limit of more than one, the plan's own sentence.
 */
export function EmployeeList({ employees, limit, words, base, actions, canAdd, days = null, lang = "en", assistant, main = null, results = null }: { /** what each employee's calls came to, by its id; null = not known: no line */ results?: TeamResults | null; main?: MainAssistant | null; /** the assistant's state, as the menu shows it; null = could not be read, undefined = not asked (its screens are off): no pill */ assistant?: AssistantState | null; /** what each member did today (C1's /ai-team/members), by the employee's id; null = not known */ days?: Record<string, MemberDay> | null; lang?: string; employees: readonly Employee[]; limit: number; words: Words; base: string; actions: EmployeeListActions | null; canAdd: boolean }) {
  const t = makeT(words);
  const full = employees.length >= limit;
  const copies = employeeCopyScreens(); // EMPLOYEE_COPY: no limit on how many, so no count and no limit is spoken of
  return (
    <div data-part="emp-list" className="flex flex-col gap-4">
      {copies && canAdd ? (
        <Link href={`${base}/employees/new`} prefetch={false} data-part="emp-new" className={`${btnMainLink} w-full justify-center gap-2 sm:w-auto sm:self-start`}>
          <Plus aria-hidden="true" className="size-4" />
          {t("emp.new")}
        </Link>
      ) : null}
      {limit > 1 && !copies ? (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="m-0 text-sm font-semibold text-muted" data-part="emp-count">
            {t("emp.count", { n: employees.length, limit })}
          </p>
          {canAdd && !full ? (
            <Link href={`${base}/employees/new`} prefetch={false} data-part="emp-new" className={btnQuiet}>
              {t("emp.new")}
            </Link>
          ) : null}
        </div>
      ) : null}
      {limit > 1 && !copies && canAdd && full ? (
        <p data-part="emp-limit" className="m-0 rounded-xl border border-line bg-surface-2 p-3 text-[15px] text-ink">
          {t("emp.limit.full", { limit })}
        </p>
      ) : null}
      <ul className={`m-0 grid list-none gap-4 p-0 ${employees.length > 1 ? "md:grid-cols-2" : ""}`}>
        {employees.map((e) => (
          <Card key={e.id} e={e} base={base} words={words} actions={actions} day={days?.[e.id] ?? null} lang={lang} assistant={assistant} main={main} only={employees.length === 1} week={copies || e.isDefault ? (results?.[e.id]?.days_7 ?? null) : null} />
        ))}
      </ul>
    </div>
  );
}
