"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useRef, useState, useTransition } from "react";

import { confirmCodeAction, creditNoteAction } from "@/app/staff/actions";
import { creditNoteKey, paise, parseAmount } from "@/lib/staff/invoices";
import { NOTE_MAX, REASONS, wordsProblem } from "@/lib/staff/reasons";
import { MONEY, SUP, TEXT } from "@/lib/staff/words";

import { leaveIfSignedOut } from "./outcome";

/**
 * "Credit note" on one invoice of the register (owner, finance; C1's contract): the amount with GST (never more than can still be credited), a reason and words, and ONE key per opened box, kept for every retry so a
 * note is never raised twice (a refund already made at Cashfree is keyed by its refund id). When the API asks for a fresh authenticator code, the box takes the 6 digits and sends the SAME note with the SAME key.
 */
export function CreditNote({ tenantId, number, business, creditablePaise }: { tenantId: string; number: string; business: string; creditablePaise: number }) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  return (
    <>
      <button type="button" className="sc-btn" aria-haspopup="dialog" data-part="credit-note" aria-label={`${MONEY.raise}: ${number}`} onClick={() => setOpen(true)}>
        {MONEY.raise}
      </button>
      {open ? <Box tenantId={tenantId} number={number} business={business} creditablePaise={creditablePaise} onClose={close} /> : null}
    </>
  );
}

function Box({ tenantId, number, business, creditablePaise, onClose }: { tenantId: string; number: string; business: string; creditablePaise: number; onClose: () => void }) {
  const id = useId();
  const router = useRouter();
  const [amount, setAmount] = useState("");
  const [code, setCode] = useState("");
  const [note, setNote] = useState("");
  const [refund, setRefund] = useState("");
  const [step, setStep] = useState<"form" | "code" | "done">("form");
  const [digits, setDigits] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const [opened] = useState(() => crypto.randomUUID()); // this box's own key
  const first = useRef<HTMLInputElement>(null);
  const codeField = useRef<HTMLInputElement>(null);

  useEffect(() => {
    first.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);
  useEffect(() => {
    if (step === "code") codeField.current?.focus();
  }, [step]);

  async function send(): Promise<void> {
    const total = parseAmount(amount);
    if (total === null) return void setError(MONEY.errAmount);
    if (total > creditablePaise) return void setError(MONEY.errTooLarge);
    if (wordsProblem(code, note) !== null) return void setError(MONEY.errReason);
    const key = creditNoteKey(refund, () => opened);
    if (key === null) return void setError(MONEY.errRefundId);
    setError(null);
    const out = await creditNoteAction(tenantId, number, { totalPaise: total, code, text: note.trim(), key }).catch(() => ({ ok: false as const, failure: "unavailable" as const }));
    if (out.ok) {
      setDone(out.data.replayed ? MONEY.replayed(out.data.number) : MONEY.done(out.data.number, paise(out.data.totalPaise), out.data.againstNumber));
      setStep("done");
      router.refresh();
      return;
    }
    if (leaveIfSignedOut(out.failure)) return;
    if (out.failure === "second_confirm_required") return void setStep("code");
    setStep("form");
    setError(out.failure === "credit_note_too_large" ? MONEY.errTooLarge : out.failure === "refund_in_progress" ? MONEY.errBusy : out.failure === "reason_required" ? MONEY.errReason : out.failure === "invalid" ? MONEY.errAmount : out.failure === "no_access" ? MONEY.errAccess : MONEY.errUnknown);
  }
  function submitCode(e: React.FormEvent) {
    e.preventDefault();
    start(async () => {
      const ok = await confirmCodeAction(digits);
      if (!ok.ok) {
        if (ok.failure !== "invalid" && leaveIfSignedOut(ok.failure)) return;
        return void setError(SUP.codeWrong);
      }
      setDigits("");
      setError(null);
      await send(); // the SAME key as the first try
    });
  }
  const change = (set: (v: string) => void) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    set(e.target.value);
    setError(null);
  };

  return (
    <div className="sc-veil" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      {step === "code" ? (
        <form className="sc-dialog" role="dialog" aria-modal="true" aria-labelledby={`${id}-t`} onSubmit={submitCode} noValidate data-part="note-code">
          <h2 id={`${id}-t`}>{SUP.codeTitle}</h2>
          <p>{SUP.codeIntro}</p>
          <label className="sc-field">
            {SUP.codeLabel}
            <input ref={codeField} className="sc-input" inputMode="numeric" autoComplete="one-time-code" maxLength={7} value={digits} onChange={change(setDigits)} />
          </label>
          {error ? <p role="alert" className="sc-err">{error}</p> : null}
          <div className="sc-actions">
            <button type="button" className="sc-btn" onClick={onClose}>{TEXT.reasonCancel}</button>
            <button type="submit" className="sc-btn sc-primary" disabled={pending}>{MONEY.codeGo}</button>
          </div>
        </form>
      ) : step === "done" ? (
        <div className="sc-dialog" role="dialog" aria-modal="true" aria-labelledby={`${id}-t`} data-part="note-done">
          <h2 id={`${id}-t`}>{MONEY.raise}</h2>
          <p role="status">{done}</p>
          <div className="sc-actions">
            <button type="button" className="sc-btn sc-primary" onClick={onClose}>OK</button>
          </div>
        </div>
      ) : (
        <form className="sc-dialog" role="dialog" aria-modal="true" aria-labelledby={`${id}-t`} onSubmit={(e) => { e.preventDefault(); start(send); }} noValidate data-part="note-form">
          <h2 id={`${id}-t`}>{MONEY.raiseTitle(number, business)}</h2>
          <p>{MONEY.raiseIntro}</p>
          <label className="sc-field">
            {MONEY.amount}
            <input ref={first} className="sc-input" inputMode="decimal" value={amount} onChange={change(setAmount)} aria-describedby={`${id}-max`} />
          </label>
          <p id={`${id}-max`}>{MONEY.amountMax(paise(creditablePaise))}</p>
          <fieldset>
            <legend>{TEXT.reasonLegend}</legend>
            {REASONS.map((r) => (
              <label key={r.code} className="sc-radio">
                <input type="radio" name={`${id}-reason`} value={r.code} checked={code === r.code} onChange={() => { setCode(r.code); setError(null); }} />
                <span>{r.label}</span>
              </label>
            ))}
          </fieldset>
          <label className="sc-field">
            {MONEY.reason}
            <textarea value={note} maxLength={NOTE_MAX} onChange={change(setNote)} />
          </label>
          <label className="sc-field">
            {MONEY.refund}
            <input className="sc-input" value={refund} maxLength={62} autoComplete="off" onChange={change(setRefund)} />
          </label>
          {error ? <p role="alert" className="sc-err">{error}</p> : null}
          <div className="sc-actions">
            <button type="button" className="sc-btn" onClick={onClose}>{TEXT.reasonCancel}</button>
            <button type="submit" className="sc-btn sc-primary" disabled={pending}>{MONEY.go}</button>
          </div>
        </form>
      )}
    </div>
  );
}
