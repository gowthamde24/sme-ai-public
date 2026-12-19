"use client";

import dynamic from "next/dynamic";
import { useCallback, useState } from "react";

import type { ProfileNow } from "@/lib/staff/billing-details";
import type { Limits } from "@/lib/staff/controls";

// the dialog is its own chunk, loaded on the first press (control-dialog.tsx)
const ControlDialog = dynamic(() => import("./control-dialog").then((m) => m.ControlDialog), { ssr: false });

type Fields = "limits" | "refs" | "invite" | "cap" | "phone" | "owner" | "profile" | "allowance" | "role" | "release" | "pick" | null;
export type ControlButtonProps = {
  label: string;
  title: string;
  intro?: string;
  /** the request without the parts the dialog asks for (limits, the four references, the invite) */
  request: Record<string, unknown> & { kind: string };
  /** the exact text to type to confirm (the business's name, RESET, DELETE, RENT, a person's name), or none */
  confirm?: string | null;
  fields?: Fields;
  limitsNow?: Limits;
  /** fields "profile": the GSTIN and billing details as the business has them now (C1's #1620): the boxes start from them, and only a change is sent; null = not read, the boxes start empty */
  profileNow?: ProfileNow | null;
  /** fields "pick": the request key the chosen candidate id goes into (pack_fix: "pack", signup_plan: "plan"), and the box's label */
  pickKey?: string;
  pickLabel?: string;
  /** fields "owner": the members who may become the owner (C1's PR-8: already a member, not an owner) */
  candidates?: { id: string; label: string }[];
  /** fields "allowance": the plan's included minutes now (prefilled; messages are typed) */
  minutesNow?: number | null;
  /** fields "role": the roles a staff member can be moved to (never their own role now) */
  roles?: string[];
  /** the number picker's daily cap now (fields "cap": 1 to 50) */
  capNow?: number;
  /** a reason (code + words) is asked for; a status change has none */
  reasoned?: boolean;
  /** the fewest characters of words (archive: 20) */
  minWords?: number;
  danger?: boolean;
  part?: string;
};

/**
 * One button of work order item 2 and its dialog: the reason (a code from the list and ALWAYS words: C1's doc), any extra boxes, the typed confirmation for the dangerous ones.
 * No authenticator code per action (asked at sign-in only, owner 14 Dec 2026). A refusal is a plain sentence. Escape or a click outside closes it; focus goes to the first box.
 */
export function ControlButton(props: ControlButtonProps) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  return (
    <>
      <button type="button" className={`sc-btn${props.danger ? " sc-danger" : ""}`} aria-haspopup="dialog" data-part={props.part} onClick={() => setOpen(true)}>
        {props.label}
      </button>
      {open ? <ControlDialog {...props} onClose={close} /> : null}
    </>
  );
}
