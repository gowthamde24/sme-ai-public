"use client";

import * as React from "react";

import type { Done, Employee, EmployeeStatus, Refusal } from "@/lib/employees/types";

import { StatusSwitch } from "../ds/StatusSwitch";
import { alertBox, btnMain, pillNeutral } from "../ui";
import { makeT, type Words } from "../words";

export type EmployeeListActions = { setStatus: (id: string, status: "on" | "paused") => Promise<Done<Employee>> };

/** The top row of one AI employee's card with its switch: Turn on or Pause (never the main assistant: its switch is Go live / Pause on My assistant). `top` and `children` are the rest of the card, drawn by the server; what went wrong stands under all of it, over the whole width (beside the switch it was a narrow column on a phone). */
export function EmployeeSwitch({ id, name, initial, words, actions, top, children }: { top: React.ReactNode; children: React.ReactNode; id: string; name: string; initial: EmployeeStatus; words: Words; actions: EmployeeListActions }) {
  const t = makeT(words);
  const [status, setStatus] = React.useState<EmployeeStatus>(initial);
  const [error, setError] = React.useState<Refusal | null>(null);
  const [busy, start] = React.useTransition();
  const flip = () =>
    start(async () => {
      setError(null);
      const out = await actions.setStatus(id, status === "on" ? "paused" : "on");
      if (out.ok) setStatus(out.data.status);
      else setError(out.error);
    });
  return (
    <>
      <div className="flex items-start gap-3">
        {top}
        <div className="flex shrink-0 flex-col items-end gap-2" data-status={status}>
          {status === "on" || status === "paused" ? (
            <StatusSwitch on={status === "on"} label={name} onText={t("emp.status.on")} offText={t("emp.status.paused")} busy={busy} onChange={flip} />
          ) : (
            <span className={pillNeutral} data-part="emp-status">
              {t(`emp.status.${status}`)}
            </span>
          )}
          {status === "draft" ? (
            <button type="button" disabled={busy} onClick={flip} data-part="emp-switch" className={btnMain}>
              {t("emp.turn_on")}
            </button>
          ) : null}
        </div>
      </div>
      {children}
      {error ? (
        <p role="alert" className={`${alertBox} m-0`}>
          {t(`emp.err.${error}`)}
        </p>
      ) : null}
    </>
  );
}
