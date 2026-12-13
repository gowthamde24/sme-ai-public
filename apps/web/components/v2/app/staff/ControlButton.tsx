"use client";

import dynamic from "next/dynamic";
import { useCallback, useState } from "react";

import type { Limits } from "@/lib/staff/controls";

// the dialog is its own chunk, loaded on the first press (control-dialog.tsx)
const ControlDialog = dynamic(() => import("./control-dialog").then((m) => m.ControlDialog), { ssr: false });

type Fields = "limits" | "refs" | "invite" | null;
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
  /** a reason (code + words) is asked for; a status change has none */
  reasoned?: boolean;
  /** the fewest characters of words (archive: 20) */
  minWords?: number;
  danger?: boolean;
  part?: string;
};

/**
 * One button of work order item 2 and its dialog: the reason (a code from the list and ALWAYS words: C1's doc), any extra boxes, the typed confirmation for the dangerous ones, then the authenticator code when the API asks for a
 * fresh one (403 second_confirm_required), sending the SAME request again. A refusal is a plain sentence. Escape or a click outside closes it; focus goes to the first box and to the code box at that step.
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
