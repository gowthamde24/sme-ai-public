"use client";

import * as React from "react";

import type { Assignable } from "@/lib/employees/assign";

import { alertBox, btnQuiet, fieldHelp, fieldInput, fieldLabel, okBox, surfaceFlat } from "../ui";
import { makeT, type Words } from "../words";

export type AssignOut = { ok: true; employeeId: string | null } | { ok: false; error: string };
export type Assign = (employeeId: string | null) => Promise<AssignOut>;

const MAIN = "main";

/**
 * "Who does it" on a task or a job (owner, 2 Dec 2026; C1's POST /employees/assign, docs/contracts/employees.md). Owner and Admin only (the page does not draw it for anybody else). The API does not say who has the task or
 * the job now: with `current` (C1, 2 Dec: the employee id, null = the main assistant) the page says who has it and preselects it; without it (an older API) this only WRITES, nothing is preselected and the line under it says so. Choices: the main assistant (the default: no employee), then every AI employee that is on. One press sends ONE choice; the same
 * choice again changes nothing, so after a failure the answer says it may or may not have been saved and that pressing again is safe. Its own chunk (the task and job pages have almost no room for more).
 */
export function AssignPicker({ words, employees, assign, current }: { words: Words; employees: readonly Assignable[]; assign: Assign; current?: string | null | undefined }) {
  const t = makeT(words);
  const nameOf = (id: string | null): string => (id === null ? t("asg.main") : (employees.find((e) => e.id === id)?.name ?? ""));
  // what the page knows of who has it: undefined = not known; an id that is not in the list = an employee that is paused or gone (the main assistant answers in its place)
  const [now, setNow] = React.useState<string | null | undefined>(current);
  const [pick, setPick] = React.useState(current === null ? MAIN : current !== undefined && employees.some((e) => e.id === current) ? current : "");
  const [busy, startBusy] = React.useTransition();
  const [said, setSaid] = React.useState<{ name: string } | { error: string } | null>(null);
  const save = () => {
    if (!pick || busy) return;
    const who = pick === MAIN ? null : pick;
    setSaid(null);
    startBusy(async () => {
      const out = await assign(who).catch(() => ({ ok: false as const, error: "unconfirmed" }));
      if (out.ok) setNow(who);
      setSaid(out.ok ? { name: nameOf(who) } : { error: out.error });
    });
  };
  return (
    <section aria-labelledby="asg-h" data-part="assign" className={surfaceFlat}>
      <h2 id="asg-h" className="m-0 text-lg font-semibold">
        {t("asg.title")}
      </h2>
      <p className={fieldHelp}>{t("asg.sub")}</p>
      <label htmlFor="asg-pick" className={`${fieldLabel} mt-3`}>
        {t("asg.label")}
      </label>
      <div className="flex flex-wrap items-center gap-3">
        <select id="asg-pick" className={`${fieldInput} !w-auto min-w-48 max-w-full`} value={pick} disabled={busy} onChange={(e) => setPick(e.target.value)}>
          <option value="">{t("asg.choose")}</option>
          <option value={MAIN}>{t("asg.main")}</option>
          {employees.map((e) => (
            <option key={e.id} value={e.id}>
              {e.roleTitle ? `${e.name} · ${e.roleTitle}` : e.name}
            </option>
          ))}
        </select>
        <button type="button" className={btnQuiet} disabled={busy || !pick} onClick={save}>
          {busy ? t("asg.saving") : t("asg.save")}
        </button>
      </div>
      {now === undefined ? <p className={fieldHelp}>{t("asg.unknown")}</p> : null}
      {now !== undefined ? (
        <p className={fieldHelp} data-part="assign-now">
          {now === null || employees.some((e) => e.id === now) ? t("asg.now", { name: nameOf(now) }) : t("asg.now.gone")}
        </p>
      ) : null}
      {said && "name" in said ? (
        <p role="status" className={`${okBox} m-0 !mt-3`} data-part="assign-saved">
          {t("asg.saved", { name: said.name })}
        </p>
      ) : null}
      {said && "error" in said ? (
        <p role="alert" className={`${alertBox} m-0 !mt-3`} data-part="assign-error">
          {t(words[`asg.err.${said.error}`] ? `asg.err.${said.error}` : "asg.err.unconfirmed")}
        </p>
      ) : null}
    </section>
  );
}
