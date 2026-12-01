"use client";

import * as React from "react";

import { CALLER_ADDRESSES, type CallerAddressChoice } from "@/lib/talk-training/speaks";

import { checkRow, fieldHelp } from "../ui";
import type { Say } from "../words";

/**
 * "How should the assistant address callers?" (C1's docs/contracts/how-assistant-speaks.md, 1 Dec 2026): సార్ / మేడం once it is clear with అండీ until then, or always అండీ. There is deliberately no "always sir" or "always madam".
 * Telugu calls only. Drawn only where the API sends the setting. Saving it is the Owner's (the save action and the API refuse anyone else); greyed where the screen is read-only.
 */
export function CallerAddressField({ t, value, canEdit, saving = false, onChange }: { t: Say; value: CallerAddressChoice; canEdit: boolean; saving?: boolean; onChange: (v: CallerAddressChoice) => void }) {
  const help = React.useId();
  return (
    <fieldset className="m-0 min-w-0 border-0 p-0" data-part="vc-address" aria-describedby={help}>
      <legend className="p-0 text-base font-semibold text-ink">{t("vc.addr.t")}</legend>
      <p id={help} className={`${fieldHelp} m-0`}>{t("vc.addr.help")}</p>
      <div className="mt-1 flex flex-col">
        {CALLER_ADDRESSES.map((v) => (
          <label key={v} className={checkRow}>
            <input type="radio" name="caller-address" value={v} checked={value === v} disabled={!canEdit || saving} onChange={() => value !== v && onChange(v)} className="size-5 shrink-0 accent-brand-text" />
            <span>{t(`vc.addr.${v}`)}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
