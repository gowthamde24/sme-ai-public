"use client";

import { useTransition } from "react";

import { staffSignOutAction } from "@/app/staff/actions";
import { SIGN_IN_AGAIN, SIGN_OUT_AND_IN } from "@/lib/staff/step-up";

/** Next to a refusal that asks for a fresh sign-in code: ends this browser's session and opens the sign-in page. Any other message: nothing. A plain button (not a form): it also stands inside the dialogs' own forms. */
export function StepUp({ text }: { text: string | null | undefined }) {
  const [busy, start] = useTransition();
  if (text !== SIGN_IN_AGAIN) return null;
  return (
    <>
      {" "}
      <button type="button" className="sc-btn" data-part="step-up" disabled={busy} onClick={() => start(() => staffSignOutAction())}>{SIGN_OUT_AND_IN}</button>
    </>
  );
}
