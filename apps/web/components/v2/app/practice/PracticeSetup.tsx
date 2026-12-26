"use client";

import * as React from "react";

import type { PracticeEmployee } from "@/lib/employees/practice-types";

import { fieldInput, fieldLabel } from "../ui";
import { makeT, type Words } from "../words";

/** Above every practice call: what practice means ("nothing is saved") and, only when the workspace has more than one AI employee, which of them answers. */
export function PracticeSetup({ words, employees = [], value, onChange, disabled = false }: { /** an answer is on its way */ disabled?: boolean; words?: Words; employees?: readonly PracticeEmployee[]; value: string | null; onChange: (id: string) => void }) {
  const t = makeT(words);
  const id = React.useId();
  return (
    <div className="flex min-w-0 flex-col gap-2" data-part="practice-setup">
      {employees.length > 1 ? (
        <div className="min-w-0 max-w-sm">
          <label htmlFor={id} className={fieldLabel}>
            {t("pr.employee")}
          </label>
          <select id={id} className={fieldInput} value={value ?? ""} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
            {employees.map((e) => (
              <option key={e.id} value={e.id}>
                {e.isDefault ? t("pr.main", { name: e.name }) : e.name}
              </option>
            ))}
          </select>
        </div>
      ) : null}
      <p className="m-0 text-sm font-semibold text-ink" data-part="practice-nothing">
        {t("pr.nothing")}
      </p>
    </div>
  );
}
