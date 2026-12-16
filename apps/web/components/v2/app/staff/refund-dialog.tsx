"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState, useTransition } from "react";

import { refundAction } from "@/app/staff/money-actions";
import { NOTE_MAX, REASONS, newCreditKey } from "@/lib/staff/reasons";

import { leaveIfSignedOut } from "./outcome";

/**
 * Refund a top-up (owner, finance; C1's admin-topups-refund.md): the amount that goes back is shown before the press (the unused credits of this top-up, GST included), a reason and words are needed, one key per attempt.
 * Three clear ends: refunded (with the credit note), with the bank (pending: no credit note yet), or not made. "Could not confirm" closes the door: it must NOT be tried again before the payment is checked at Cashfree.
 */
const FAIL: Record<string, string> = {
  reason_required: "Choose a reason and say why, in 3 to 300 characters.",
  no_access: "Only the owner and finance roles can refund.",
  refund_declined: "The refund was not made. Nothing changed. You can try again.",
  refund_unconfirmed: "We could not confirm the refund. Do NOT try again. Check this payment in the Cashfree dashboard first; the unused credits stay taken out until someone settles it.",
  refund_nothing_unused: "Nothing of this top-up is left unused, so there is nothing to refund.",
  refund_already_done: "This top-up already has a refund (done or with the bank).",
  refund_not_a_topup: "This is not a paid top-up of this business.",
  invalid: "That could not be sent. Close this and open it again.",
  second_confirm_required: "Sign in to the console again, then try once more.",
  unavailable: "That did not go through. Nothing changed. Try again in a minute.",
};

export function RefundDialog({ tenantId, orderId, amountText, invoice, name, onClose }: { tenantId: string; orderId: string; amountText: string; invoice: string | null; name: string; onClose: () => void }) {
  const id = useId();
  const router = useRouter();
  const [code, setCode] = useState("");
  const [note, setNote] = useState("");
  const [result, setResult] = useState<{ status: "done" | "pending"; text: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [locked, setLocked] = useState(false);
  const [pending, start] = useTransition();
  const key = useRef<string | null>(null);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    box.current?.querySelector<HTMLElement>("input")?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function send(): Promise<void> {
    setError(null);
    key.current ??= `rf-${newCreditKey().slice(3)}`;
    const out = await refundAction(tenantId, orderId, { code, text: note, key: key.current });
    if (out.ok) {
      setResult({ status: out.status, text: out.text });
      key.current = null;
      router.refresh();
      return;
    }
    if (leaveIfSignedOut(out.failure)) return;
    if (out.failure === "refund_unconfirmed") setLocked(true); // never pressed again from here
    else if (out.failure !== "unavailable") key.current = null; // declined and the rest: a new attempt gets a new key; a lost answer keeps the key, so a retry is the same refund
    setError(FAIL[out.failure] ?? FAIL.unavailable!);
  }

  return (
    <div className="sc-veil" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={box} className="sc-dialog" role="dialog" aria-modal="true" aria-labelledby={`${id}-t`} data-part="refund-dialog">
        <h2 id={`${id}-t`}>Refund a top-up of {name}</h2>
        {result ? (
          <>
            <p role="status" data-refund={result.status}>{result.text}</p>
            <div className="sc-actions"><button type="button" className="sc-btn sc-primary" onClick={onClose}>OK</button></div>
          </>
        ) : (
          <form onSubmit={(e) => { e.preventDefault(); if (!locked) start(send); }} noValidate>
            <p>
              Sends <b>{amountText}</b> back to the customer through Cashfree{invoice ? <> for invoice {invoice}</> : null}: the credits of this top-up that are still unused, with their GST. Those credits leave the balance now; a credit note is made when the bank finishes. A bank refund can take a few days.
            </p>
            <fieldset disabled={locked}>
              <legend>Why?</legend>
              {REASONS.map((r) => (
                <label key={r.code} className="sc-radio"><input type="radio" name={`${id}-r`} value={r.code} checked={code === r.code} onChange={() => { setCode(r.code); setError(null); }} /><span>{r.label}</span></label>
              ))}
            </fieldset>
            <label className="sc-field">Say what happened (always needed)<textarea value={note} maxLength={NOTE_MAX} disabled={locked} onChange={(e) => { setNote(e.target.value); setError(null); }} /></label>
            {error ? <p role="alert" className="sc-err">{error}</p> : null}
            <div className="sc-actions">
              <button type="button" className="sc-btn" onClick={onClose}>{locked ? "Close" : "Cancel"}</button>
              {locked ? null : <button type="submit" className="sc-btn sc-primary sc-danger" disabled={pending}>Refund {amountText}</button>}
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
