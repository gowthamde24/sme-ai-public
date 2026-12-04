"use client";

import { useId, useState } from "react";

import { followUpName } from "@/lib/talk-training/speaks";

import { alertBox, btnQuiet, fieldInput, fieldLabel } from "../../ui";
import type { Say } from "../../words";

/**
 * "A name" for who the assistant says it will check with (follow-up.md, `follow_up_name`): a typed name of 1 to `max` characters with its Save button. A name the API would refuse is said to be wrong here.
 * What was typed stays when a save fails. A chunk of its own: only the job page draws it, once "A name" is chosen.
 */
export function NameLine({ t, value, max, disabled, invalid, onSave }: { t: Say; /** what is saved (or being saved) */ value: string; max: number; disabled: boolean; invalid: boolean; onSave: (name: string) => void }) {
  const id = useId();
  const [text, setText] = useState(value);
  const [wrong, setWrong] = useState(false);
  return (
    <div className="flex flex-col gap-2" data-setting-line="follow_up_name">
      <label htmlFor={id} className={fieldLabel}>
        {t("jobs.f.follow_up_name")}
      </label>
      <input id={id} value={text} maxLength={max} disabled={disabled} aria-invalid={wrong || invalid || undefined} onChange={(e) => (setText(e.target.value), setWrong(false))} className={fieldInput} />
      {wrong ? <p role="alert" className={alertBox}>{t("jobs.followname.err")}</p> : null}
      <button type="button" className={`${btnQuiet} self-start`} disabled={disabled || (value !== "" && text.trim() === value)} onClick={() => {
          const name = followUpName(text);
          if (name === null) setWrong(true);
          else onSave(name);
        }}>
        {t("jobs.followname.save")}
      </button>
    </div>
  );
}
