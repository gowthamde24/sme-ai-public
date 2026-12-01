"use client";

import * as React from "react";

import { FOLLOW_UP_NAME_MAX, followUpName, type FollowUpWith, type SpeaksChange } from "@/lib/talk-training/speaks";

import { alertBox, btnQuiet, checkRow, fieldHelp, fieldInput, fieldLabel } from "../ui";
import type { Say } from "../words";

type Change = NonNullable<SpeaksChange["followUp"]>;

/**
 * "Who should the assistant say it will check with?" (owner, 30 Nov 2026; C1's docs/contracts/follow-up.md): the owner, the team, or a name said as typed. A choice is saved at once; a name is saved with its
 * own button. The Owner's setting (others see it, greyed).
 */
export function FollowUpWithField({ t, value, canEdit, saving, onChange }: { t: Say; value: FollowUpWith; canEdit: boolean; saving: boolean; onChange: (c: Change) => void }) {
  const id = React.useId();
  const [choice, setChoice] = React.useState<FollowUpWith["value"]>(value.value);
  const [name, setName] = React.useState(value.name ?? "");
  const [wrong, setWrong] = React.useState(false);
  const [seen, setSeen] = React.useState(value);
  if (seen !== value) {
    // a saved answer (or a refused save's old one) came back: show what is in force
    setSeen(value);
    setChoice(value.value);
    setName(value.name ?? "");
    setWrong(false);
  }
  const pick = (v: FollowUpWith["value"]) => {
    setChoice(v);
    setWrong(false);
    if (v !== "name") onChange({ value: v });
  };
  const saveName = () => {
    const clean = followUpName(name);
    if (clean === null) return setWrong(true);
    onChange({ value: "name", name: clean });
  };
  return (
    <fieldset className="m-0 min-w-0 border-0 p-0" data-part="vc-follow">
      <legend className="p-0 text-base font-semibold text-ink">{t("vc.follow.t")}</legend>
      <p className={`${fieldHelp} m-0`}>{t("vc.follow.help")}</p>
      <div className="mt-1 flex flex-col">
        {(["owner", "team", "name"] as const).map((v) => (
          <label key={v} className={checkRow}>
            <input type="radio" name="follow-up-with" /* one on the page; a stable name (a useId one made the screen text differ between runs) */ value={v} checked={choice === v} disabled={!canEdit || saving} onChange={() => pick(v)} className="size-5 shrink-0 accent-brand-text" />
            <span>{t(`vc.follow.${v}`)}</span>
          </label>
        ))}
      </div>
      {choice === "name" ? (
        <div className="mt-2 flex flex-col gap-2">
          <label htmlFor={`${id}-name`} className={fieldLabel}>
            {t("vc.follow.name.l")}
          </label>
          <input id={`${id}-name`} value={name} maxLength={FOLLOW_UP_NAME_MAX} disabled={!canEdit || saving} onChange={(e) => (setName(e.target.value), setWrong(false))} aria-invalid={wrong || undefined} className={fieldInput} />
          {wrong ? (
            <p role="alert" className={alertBox}>
              {t("sp.err.follow_up")}
            </p>
          ) : null}
          <button type="button" className={`${btnQuiet} self-start`} disabled={!canEdit || saving || (value.value === "name" && name.trim() === (value.name ?? ""))} onClick={saveName} data-part="vc-follow-save">
            {t("vc.follow.save")}
          </button>
        </div>
      ) : null}
    </fieldset>
  );
}
