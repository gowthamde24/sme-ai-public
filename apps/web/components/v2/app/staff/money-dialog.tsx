"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState, useTransition } from "react";

import { confirmCodeAction } from "@/app/staff/actions";
import { debitAction, resendAction } from "@/app/staff/money-actions";
import { NOTE_MAX, REASONS, newCreditKey } from "@/lib/staff/reasons";

import { leaveIfSignedOut } from "./outcome";

/**
 * Take back credits (owner, finance: ₹1 to ₹3,000, typed twice, a reason in words, one key per press so a retry takes nothing twice) or Resend an invoice to the business's Owner (a reason). When the API asks for a fresh
 * authenticator code the box takes the 6 digits and sends the SAME request again. Plain sentences for every refusal.
 */
/** Whole rupees from 1 to 3,000 (the take-back limits; goodwill's reader stops at 100 to 1,000), as paise. */
function takeBackPaise(text: string): number | null {
  const clean = text.replace(/[₹,\s]/g, "");
  if (!/^\d{1,4}$/.test(clean)) return null;
  const rupees = Number(clean);
  return rupees >= 1 && rupees <= 3000 ? rupees * 100 : null;
}

const FAIL: Record<string, string> = {
  invalid: "Enter a whole number of rupees from 1 to 3,000, the same twice.",
  reason_required: "Choose a reason and say why, in 3 to 300 characters.",
  no_access: "Your role cannot do this.",
  goodwill_limit: "That is more than can be taken back.",
  unavailable: "That did not go through. Nothing changed. Try again in a minute.",
};

export function MoneyDialog({ kind, tenantId, number, name, onClose }: { kind: "debit" | "resend"; tenantId: string; number?: string; name: string; onClose: () => void }) {
  const id = useId();
  const router = useRouter();
  const [amount, setAmount] = useState("");
  const [again, setAgain] = useState("");
  const [code, setCode] = useState("");
  const [note, setNote] = useState("");
  const [step, setStep] = useState<"form" | "code" | "done">("form");
  const [digits, setDigits] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState("");
  const [pending, start] = useTransition();
  const key = useRef<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const title = kind === "debit" ? `Take back credits from ${name}` : `Resend invoice ${number ?? ""}`;

  useEffect(() => {
    box.current?.querySelector<HTMLElement>("input")?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose, step]);

  async function send(): Promise<void> {
    setError(null);
    let out;
    if (kind === "debit") {
      const paise = takeBackPaise(amount);
      if (paise === null || takeBackPaise(again) !== paise) return void setError(FAIL.invalid!);
      key.current ??= newCreditKey();
      out = await debitAction(tenantId, { amountPaise: paise, confirmPaise: paise, code, text: note, key: key.current });
    } else {
      out = await resendAction(tenantId, number ?? "", code, note);
    }
    if (out.ok) {
      setDone(out.text);
      setStep("done");
      key.current = null;
      router.refresh();
      return;
    }
    if (out.failure !== "limit" && out.failure !== "mail" && leaveIfSignedOut(out.failure)) return;
    if (out.failure === "second_confirm_required") return void setStep("code");
    if (out.failure !== "unavailable") key.current = null;
    setError(FAIL[out.failure] ?? FAIL.unavailable!);
  }

  return (
    <div className="sc-veil" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={box} className="sc-dialog" role="dialog" aria-modal="true" aria-labelledby={`${id}-t`} data-part={`money-${kind}`}>
        <h2 id={`${id}-t`}>{step === "code" ? "Enter your authenticator code again" : title}</h2>
        {step === "done" ? (
          <>
            <p role="status">{done}</p>
            <div className="sc-actions"><button type="button" className="sc-btn sc-primary" onClick={onClose}>OK</button></div>
          </>
        ) : step === "code" ? (
          <form onSubmit={(e) => { e.preventDefault(); start(async () => { const ok = await confirmCodeAction(digits); if (!ok.ok) { if (ok.failure !== "invalid" && leaveIfSignedOut(ok.failure)) return; return void setError("That code did not work. Check it and try again."); } setDigits(""); setStep("form"); await send(); }); }} noValidate>
            <p>Money needs a fresh code. Enter the 6 digits from your authenticator app.</p>
            <label className="sc-field">6-digit code<input className="sc-input" inputMode="numeric" autoComplete="one-time-code" maxLength={7} value={digits} onChange={(e) => { setDigits(e.target.value); setError(null); }} /></label>
            {error ? <p role="alert" className="sc-err">{error}</p> : null}
            <div className="sc-actions"><button type="button" className="sc-btn" onClick={onClose}>Cancel</button><button type="submit" className="sc-btn sc-primary" disabled={pending}>Confirm</button></div>
          </form>
        ) : (
          <form onSubmit={(e) => { e.preventDefault(); start(send); }} noValidate>
            <p>{kind === "debit" ? "Takes credits off the balance (never below zero). The business sees it in its statement. ₹1 to ₹3,000 a time." : "E-mails this invoice again to the business's Owner."}</p>
            {kind === "debit" ? (
              <>
                <label className="sc-field">Amount in ₹<input className="sc-input" inputMode="numeric" value={amount} onChange={(e) => { setAmount(e.target.value); setError(null); }} /></label>
                <label className="sc-field">Type the amount again<input className="sc-input" inputMode="numeric" value={again} onChange={(e) => { setAgain(e.target.value); setError(null); }} /></label>
              </>
            ) : null}
            <fieldset>
              <legend>Why?</legend>
              {REASONS.map((r) => (
                <label key={r.code} className="sc-radio"><input type="radio" name={`${id}-r`} value={r.code} checked={code === r.code} onChange={() => { setCode(r.code); setError(null); }} /><span>{r.label}</span></label>
              ))}
            </fieldset>
            <label className="sc-field">Say what happened (always needed)<textarea value={note} maxLength={NOTE_MAX} onChange={(e) => { setNote(e.target.value); setError(null); }} /></label>
            {error ? <p role="alert" className="sc-err">{error}</p> : null}
            <div className="sc-actions"><button type="button" className="sc-btn" onClick={onClose}>Cancel</button><button type="submit" className={`sc-btn sc-primary${kind === "debit" ? " sc-danger" : ""}`} disabled={pending}>{kind === "debit" ? "Take back" : "Resend"}</button></div>
          </form>
        )}
      </div>
    </div>
  );
}
