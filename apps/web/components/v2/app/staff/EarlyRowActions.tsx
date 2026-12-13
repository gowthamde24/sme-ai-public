"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { controlAction } from "@/app/staff/control-actions";
import { CTL } from "@/lib/staff/control-words";
import { EARLY_STATUSES } from "@/lib/staff/controls";

import { ControlButton } from "./ControlButton";
import { leaveIfSignedOut } from "./outcome";

/**
 * One early-access entry's buttons (work order item 2, C1's doc): its status (owner, support; saved at once, no reason: it feeds "Reached by phone" and "Set up" on Sign-ups) and, for the owner, delete on request (type DELETE,
 * fresh authenticator code; the dialog handles that step).
 */
export function EarlyRowActions({ id, status, owner, name }: { id: string; status: string | null; owner: boolean; name: string }) {
  const router = useRouter();
  const [value, setValue] = useState(status ?? "");
  const [note, setNote] = useState<string | null>(null);
  const [pending, start] = useTransition();
  function change(next: string) {
    setValue(next);
    setNote(null);
    start(async () => {
      const out = await controlAction({ kind: "early_status", id, status: next }, "", "", null);
      if (out.ok) {
        setNote(CTL.saved);
        router.refresh();
        return;
      }
      if (leaveIfSignedOut(out.failure)) return;
      setValue(status ?? "");
      setNote(CTL.fail[out.failure] ?? CTL.fail.unavailable!);
    });
  }
  return (
    <div className="sc-rowtags" data-part="early-actions">
      <label className="sc-sr" htmlFor={`st-${id}`}>{`${CTL.statusLabel}: ${name}`}</label>
      <select id={`st-${id}`} className="sc-input sc-select" value={value} disabled={pending} onChange={(e) => change(e.target.value)} data-part="early-status">
        {value === "" ? <option value="">{CTL.setStatus}</option> : null}
        {EARLY_STATUSES.map((s) => (
          <option key={s} value={s}>{CTL.statusNames[s]}</option>
        ))}
      </select>
      {note ? <span role="status" className="sc-mut">{note}</span> : null}
      {owner ? <ControlButton label={CTL.deleteEntry} title={`${CTL.deleteEntry}: ${name}`} intro={CTL.deleteIntro} request={{ kind: "early_delete", id }} confirm="DELETE" danger part="early-delete" /> : null}
    </div>
  );
}
