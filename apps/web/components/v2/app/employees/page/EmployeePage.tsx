"use client";

import { ChevronDown } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import type { EmployeeResults } from "@/lib/api/employee-results";
import type { OwnNow } from "@/lib/employees/own";
import type { Done, Employee, EmployeeStatus } from "@/lib/employees/types";

import { pillAmber, pillGreen, pillNeutral } from "../../ui";
import { makeT, type Words } from "../../words";
import { ActivityTab, CallsTab, OverviewTab, OwnTab, PhoneTab, ResponsibilitiesTab, RulesTab, VoiceTab } from "./LazyTabs";
import { EmployeeSwitch } from "../EmployeeSwitch";
import type { WhoAnswers } from "../copy/WhoCard";
import type { OwnThings } from "./OwnTab";
import type { CallActions, CatalogueVoice, LineChoice, PageActions } from "./shared";
import { ResultsCard } from "./ResultsCard";
import { tabsFor, type TabKey } from "./tabs";
import { TellBox } from "./TellBox";

const chip = (s: EmployeeStatus) => (s === "on" ? pillGreen : s === "paused" ? pillAmber : pillNeutral);

const NOTHING: OwnThings = { start: null, save: async () => ({ ok: false, error: "unavailable" }) };

export type EmployeePageProps = {
  employee: Employee;
  words: Words;
  lang: string;
  base: string;
  canEdit: boolean;
  actions: PageActions;
  initialTab: TabKey;
  /** the voices of the catalogue for each language (null = not listed now) and the address of a voice's recorded sample */
  catalogue: readonly CatalogueVoice[] | null;
  sampleEndpoint: string;
  /** the workspace's phone lines and the other employees' names by line id */
  lines: readonly LineChoice[] | null;
  takenBy: Readonly<Record<string, string>>;
  /** "Who answers which number" (EMPLOYEE_COPY): absent = the Phone tab as it was */
  who?: WhoAnswers;
  /** a copy of the main assistant: its own things; absent = nothing of a copy can be changed here */
  own?: OwnThings;
  /** what its calls came to ("unread" = could not be read now); absent = this API does not tell it. `beside` = there can be other employees */
  results?: { of: EmployeeResults | "unread"; beside: boolean };
  /** what it has now and the box "Tell <name> what to change" (Owner and Admin); absent or null = not here */
  now?: OwnNow | null;
  /** "Calls to people": absent = the tab is not there */
  calls?: { actions: CallActions; sample: boolean; isOwner: boolean };
};

/**
 * The page of ONE AI employee, in the order somebody needs it on a phone (25 Dec 2026): its name and switch, its results, what it has now with the box to change it, and the rest: real tabs (Overview, Voice and language, Rules,
 * Responsibilities, Activity, Phone) with the arrow keys; the open tab is in the address (`?tab=`). Where the change box is, the tabs are folded under "More choices"; an address that names a tab, or a number of the results, opens them.
 * Every tab body is a lazy chunk and, once opened, stays (hidden) so a half-written change is not lost when someone looks at another tab. Everyone who may open the workspace reads; only Owner and Admin get the switch and the Save buttons.
 */
export function EmployeePage(props: EmployeePageProps) {
  const { words, base, canEdit, actions, lang } = props;
  const t = makeT(words);
  const [emp, setEmp] = React.useState<Employee>(props.employee);
  // the page was read again (the assistant changed something here): what is saved now is shown, and the forms begin again from it. A page that reads the same as it shows is left alone, with whatever is half written in it
  const [given, setGiven] = React.useState(props.employee);
  const [round, setRound] = React.useState(0);
  if (given !== props.employee) {
    setGiven(props.employee);
    if (JSON.stringify(props.employee) !== JSON.stringify(emp)) {
      setEmp(props.employee);
      setRound(round + 1);
    }
  }
  const keys = tabsFor(emp.copy !== undefined, props.calls !== undefined);
  const first: TabKey = keys.includes(props.initialTab) ? props.initialTab : "overview";
  const [on, setOn] = React.useState<TabKey>(first);
  const [seen, setSeen] = React.useState<ReadonlySet<TabKey>>(() => new Set([first]));
  const refs = React.useRef<(HTMLButtonElement | null)[]>([]);
  // folded only where the change box stands above it; the browser owns it after that (`open` stays what it was at first)
  const fold = React.useRef<HTMLDetailsElement>(null);
  const [asked] = React.useState(first !== "overview");
  const folds = Boolean(props.now);
  React.useEffect(() => {
    if (asked) fold.current?.scrollIntoView?.({ block: "start" });
  }, [asked]);
  const open = (k: TabKey) => {
    setOn(k);
    setSeen((s) => (s.has(k) ? s : new Set([...s, k])));
    try {
      const url = new URL(window.location.href);
      url.searchParams.set("tab", k);
      window.history.replaceState(window.history.state, "", `${url.pathname}${url.search}`);
    } catch {
      /* the address is a convenience */
    }
  };
  const move = (to: number) => {
    const n = (to + keys.length) % keys.length;
    open(keys[n]);
    if (fold.current) fold.current.open = true; // a number of the results leads into the folded part
    refs.current[n]?.focus();
  };
  const roleName = emp.copy ? t("emp.copy.role") : (emp.roleTitle ?? t(`emp.role.${emp.roleCode}`));
  const common = { emp, words, canEdit, actions, onChange: setEmp, base };
  /** the switch of everybody but the main assistant (its own is on My assistant); what it answers is the state of the whole page */
  const switches = canEdit && !emp.isDefault && emp.status !== "archived";
  const look = actions.look;
  const told = (out: Done<Employee>) => {
    if (out.ok) setEmp(out.data);
    return out;
  };
  const who = (
    <>
      <span aria-hidden="true" className="grid size-12 shrink-0 place-items-center rounded-full bg-brand-bg text-xl font-bold text-brand-text">
        {emp.name.trim().charAt(0).toUpperCase()}
      </span>
      <div className="min-w-0 flex-1">
        <h1 className="m-0 break-words font-display text-2xl font-bold leading-tight text-ink sm:text-3xl" data-part="emp-name">
          {emp.name}
          {emp.isDefault ? <span className="font-normal text-muted"> · {t("emp.default")}</span> : null}
        </h1>
        <p className="m-0 text-[15px] text-muted">{emp.isDefault ? t("emp.default.d") : roleName}</p>
      </div>
    </>
  );
  const rest = (
    <>
      <div role="tablist" aria-label={t("emp.page.tabs")} className="-mx-4 flex gap-4 overflow-x-auto overflow-y-hidden border-b border-line px-4 sm:gap-5 md:mx-0 md:px-0">
        {keys.map((k, i) => (
          <button
            key={k}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role="tab"
            id={`emp-tab-${k}`}
            aria-selected={on === k}
            aria-controls={`emp-panel-${k}`}
            tabIndex={on === k ? 0 : -1}
            onClick={() => open(k)}
            onKeyDown={(e) => {
              const to = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? keys.length - 1 : null;
              if (to === null) return;
              e.preventDefault();
              move(to);
            }}
            className={`inline-flex min-h-11 shrink-0 items-center whitespace-nowrap border-b-2 text-[16px] ${on === k ? "border-ink font-semibold text-ink" : "border-transparent font-medium text-muted"}`}
          >
            {t(`emp.page.tab.${k}`)}
          </button>
        ))}
      </div>
      {keys.map((k) => (
        <div key={`${k}-${round}`} role="tabpanel" id={`emp-panel-${k}`} aria-labelledby={`emp-tab-${k}`} hidden={on !== k} className={on === k ? "flex flex-col gap-4" : "hidden"}>
          {seen.has(k) ? (
            k === "overview" ? (
              <OverviewTab {...common} results={props.results !== undefined} />
            ) : k === "own" ? (
              <OwnTab {...common} own={props.own ?? NOTHING} sampleEndpoint={props.sampleEndpoint} />
            ) : k === "voice" ? (
              <VoiceTab {...common} catalogue={props.catalogue} sampleEndpoint={props.sampleEndpoint} />
            ) : k === "rules" ? (
              <RulesTab {...common} />
            ) : k === "responsibilities" ? (
              <ResponsibilitiesTab {...common} />
            ) : k === "activity" ? (
              <ActivityTab {...common} lang={lang} />
            ) : k === "calls" && props.calls ? (
              <CallsTab {...common} calls={props.calls.actions} sample={props.calls.sample} isOwner={props.calls.isOwner} lang={lang} />
            ) : (
              <PhoneTab {...common} lines={props.lines} takenBy={props.takenBy} who={props.who} />
            )
          ) : null}
        </div>
      ))}
    </>
  );
  return (
    <div data-part="emp-page" data-employee={emp.id} lang={lang} className="flex flex-col gap-5">
      <Link href={`${base}/jobs`} prefetch={false} className="inline-flex min-h-11 w-fit items-center text-[15px] font-semibold text-brand-text underline underline-offset-2">
        {t("emp.page.back")}
      </Link>
      <header>
        {switches ? (
          <EmployeeSwitch key={round} id={emp.id} name={emp.name} initial={emp.status} words={words} actions={{ setStatus: async (_, to) => told(await actions.setStatus(to)), look: look && (async () => told(await look())) }} top={who}>
            {null}
          </EmployeeSwitch>
        ) : (
          <div className="flex items-start gap-3">
            {who}
            <span className={chip(emp.status)} data-part="emp-status">
              {t(`emp.status.${emp.status}`)}
            </span>
          </div>
        )}
      </header>
      {!canEdit ? (
        <p data-part="emp-readonly" className="m-0 text-[15px] text-muted">
          {t("emp.only_owner")}
        </p>
      ) : null}
      {props.results ? <ResultsCard results={props.results.of} words={words} main={emp.isDefault && props.results.beside} openCalls={() => move(keys.indexOf("activity"))} /> : null}
      {props.now ? <TellBox id={emp.id} name={emp.name} now={props.now} words={words} /> : null}
      {folds ? (
        <details ref={fold} open={asked} data-part="emp-more" className="group scroll-mt-20">
          <summary className="mb-3 flex min-h-11 cursor-pointer list-none items-center justify-between gap-3 border-b border-line text-lg font-bold text-ink [&::-webkit-details-marker]:hidden">
            {t("jobs.page.more")}
            <ChevronDown aria-hidden="true" className="size-5 shrink-0 text-muted transition-transform group-open:rotate-180" />
          </summary>
          <div className="flex flex-col gap-5">{rest}</div>
        </details>
      ) : (
        rest
      )}
    </div>
  );
}
