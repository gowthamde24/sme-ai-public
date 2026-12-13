"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useRef, useState, useTransition } from "react";

import { confirmCodeAction } from "@/app/staff/actions";
import { controlAction } from "@/app/staff/control-actions";
import { CTL } from "@/lib/staff/control-words";
import { INVITE_ROLES, type Limits, REF } from "@/lib/staff/controls";
import { NOTE_MAX, REASONS } from "@/lib/staff/reasons";

import { leaveIfSignedOut } from "./outcome";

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

const numOrNull = (v: string): number | null | "bad" => {
  const t = v.trim().replace(/,/g, "");
  if (t === "") return null;
  return /^\d{1,7}$/.test(t) ? Number(t) : "bad";
};

function ControlDialog({ title, intro, request, confirm, fields = null, limitsNow, reasoned = true, minWords = 3, danger, onClose }: ControlButtonProps & { onClose: () => void }) {
  const id = useId();
  const router = useRouter();
  const [code, setCode] = useState("");
  const [note, setNote] = useState("");
  const [typed, setTyped] = useState("");
  const [lim, setLim] = useState({ callMinutes: limitsNow?.callMinutes?.toString() ?? "", lines: limitsNow?.lines?.toString() ?? "", leadFinderPerMonth: limitsNow?.leadFinderPerMonth?.toString() ?? "" });
  const [refs, setRefs] = useState({ erasure: "", hosting: "", dpdpReview: "", restoreDrill: "" });
  const [invite, setInvite] = useState({ email: "", name: "", role: "support" as string });
  const [step, setStep] = useState<"form" | "code" | "done">("form");
  const [digits, setDigits] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const box = useRef<HTMLDivElement>(null);
  const codeField = useRef<HTMLInputElement>(null);

  useEffect(() => {
    box.current?.querySelector<HTMLElement>("input, textarea, select")?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);
  useEffect(() => {
    if (step === "code") codeField.current?.focus();
  }, [step]);

  const edit = <T,>(set: (f: (v: T) => T) => void, key: keyof T) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    const value = e.target.value;
    set((v) => ({ ...v, [key]: value }));
    setError(null);
  };

  /** The whole request, or a sentence saying what to fix. */
  function build(): Record<string, unknown> | string {
    if (fields === "limits") {
      const l = { callMinutes: numOrNull(lim.callMinutes), lines: numOrNull(lim.lines), leadFinderPerMonth: numOrNull(lim.leadFinderPerMonth) };
      if (Object.values(l).includes("bad")) return CTL.fail.invalid!;
      return { ...request, limits: l };
    }
    if (fields === "refs") {
      if (!Object.values(refs).every((v) => REF.test(v.trim()))) return CTL.fail.invalid!;
      return { ...request, refs: Object.fromEntries(Object.entries(refs).map(([k, v]) => [k, v.trim()])) };
    }
    if (fields === "invite") {
      if (!/^[^\s@]+@[^\s@]+\.[A-Za-z]{2,}$/.test(invite.email.trim()) || invite.name.trim() === "") return CTL.fail.invalid!;
      return { ...request, email: invite.email.trim(), name: invite.name.trim(), role: invite.role };
    }
    return request;
  }

  async function send(): Promise<void> {
    const r = build();
    if (typeof r === "string") return void setError(r);
    if (reasoned && (!REASONS.some((x) => x.code === code) || note.trim().length < minWords)) return void setError(minWords > 3 ? CTL.archiveHint : CTL.fail.reason_required!);
    if (confirm && typed !== confirm) return void setError(CTL.fail.confirm_mismatch!);
    setError(null);
    const out = await controlAction(r, reasoned ? code : "", reasoned ? note.trim() : "", confirm ? typed : null);
    if (out.ok) {
      setStep("done");
      router.refresh();
      return;
    }
    if (leaveIfSignedOut(out.failure)) return;
    if (out.failure === "second_confirm_required") return void setStep("code");
    setError(CTL.fail[out.failure] ?? CTL.fail.unavailable!);
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    start(send);
  }
  function submitCode(e: React.FormEvent) {
    e.preventDefault();
    start(async () => {
      const ok = await confirmCodeAction(digits);
      if (!ok.ok) {
        if (ok.failure !== "invalid" && leaveIfSignedOut(ok.failure)) return;
        return void setError(CTL.codeWrong);
      }
      setDigits("");
      setError(null);
      setStep("form");
      await send(); // the SAME request
    });
  }

  return (
    <div className="sc-veil" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      {step === "code" ? (
        <form className="sc-dialog" role="dialog" aria-modal="true" aria-labelledby={`${id}-t`} onSubmit={submitCode} noValidate data-part="control-code">
          <h2 id={`${id}-t`}>{CTL.codeTitle}</h2>
          <p>{CTL.codeIntro}</p>
          <label className="sc-field">
            {CTL.codeLabel}
            <input ref={codeField} className="sc-input" inputMode="numeric" autoComplete="one-time-code" maxLength={7} value={digits} onChange={(e) => { setDigits(e.target.value); setError(null); }} />
          </label>
          {error ? <p role="alert" className="sc-err">{error}</p> : null}
          <div className="sc-actions">
            <button type="button" className="sc-btn" onClick={onClose}>{CTL.cancel}</button>
            <button type="submit" className="sc-btn sc-primary" disabled={pending}>{CTL.codeGo}</button>
          </div>
        </form>
      ) : step === "done" ? (
        <div className="sc-dialog" role="dialog" aria-modal="true" aria-labelledby={`${id}-t`} data-part="control-done">
          <h2 id={`${id}-t`}>{title}</h2>
          <p role="status">{CTL.done}</p>
          <div className="sc-actions">
            <button type="button" className="sc-btn sc-primary" onClick={onClose}>{CTL.ok}</button>
          </div>
        </div>
      ) : (
        <div ref={box} className="sc-dialog" role="dialog" aria-modal="true" aria-labelledby={`${id}-t`}>
          <form onSubmit={submit} noValidate data-part="control-form">
            <h2 id={`${id}-t`}>{title}</h2>
            {intro ? <p>{intro}</p> : null}
            {fields === "limits" ? (
              <>
                <p className="sc-hint">{CTL.limitsHint}</p>
                <label className="sc-field">{CTL.callMinutes("month")}<input className="sc-input" inputMode="numeric" value={lim.callMinutes} onChange={edit(setLim, "callMinutes")} /></label>
                <label className="sc-field">{CTL.lines}<input className="sc-input" inputMode="numeric" value={lim.lines} onChange={edit(setLim, "lines")} /></label>
                <label className="sc-field">{CTL.leadFinder}<input className="sc-input" inputMode="numeric" value={lim.leadFinderPerMonth} onChange={edit(setLim, "leadFinderPerMonth")} /></label>
              </>
            ) : null}
            {fields === "refs" ? (
              <fieldset>
                <legend>{CTL.realRefs}</legend>
                <label className="sc-field">{CTL.refErasure}<input className="sc-input" value={refs.erasure} placeholder="adr:0014" onChange={edit(setRefs, "erasure")} /></label>
                <label className="sc-field">{CTL.refHosting}<input className="sc-input" value={refs.hosting} onChange={edit(setRefs, "hosting")} /></label>
                <label className="sc-field">{CTL.refDpdp}<input className="sc-input" value={refs.dpdpReview} onChange={edit(setRefs, "dpdpReview")} /></label>
                <label className="sc-field">{CTL.refRestore}<input className="sc-input" value={refs.restoreDrill} onChange={edit(setRefs, "restoreDrill")} /></label>
              </fieldset>
            ) : null}
            {fields === "invite" ? (
              <>
                <label className="sc-field">{CTL.inviteName}<input className="sc-input" autoComplete="off" value={invite.name} onChange={edit(setInvite, "name")} /></label>
                <label className="sc-field">{CTL.inviteEmail}<input className="sc-input" type="email" autoComplete="off" value={invite.email} onChange={edit(setInvite, "email")} /></label>
                <label className="sc-field">
                  {CTL.inviteRole}
                  <select className="sc-input" value={invite.role} onChange={edit(setInvite, "role")}>
                    {INVITE_ROLES.map((r) => <option key={r} value={r}>{CTL.roleNames[r] ?? r}</option>)}
                  </select>
                </label>
              </>
            ) : null}
            {reasoned ? (
              <>
                <fieldset>
                  <legend>{CTL.reasonLegend}</legend>
                  {REASONS.map((r) => (
                    <label key={r.code} className="sc-radio">
                      <input type="radio" name={`${id}-reason`} value={r.code} checked={code === r.code} onChange={() => { setCode(r.code); setError(null); }} />
                      <span>{r.label}</span>
                    </label>
                  ))}
                </fieldset>
                <label className="sc-field">
                  {CTL.reasonWords}
                  <textarea value={note} maxLength={NOTE_MAX} onChange={(e) => { setNote(e.target.value); setError(null); }} />
                </label>
                {minWords > 3 ? <p className="sc-hint">{CTL.archiveHint}</p> : null}
              </>
            ) : null}
            {confirm ? (
              <label className="sc-field">
                {CTL.typeToConfirm(confirm)}
                <input className="sc-input" autoComplete="off" spellCheck={false} value={typed} onChange={(e) => { setTyped(e.target.value); setError(null); }} data-part="confirm" />
              </label>
            ) : null}
            {error ? <p role="alert" className="sc-err">{error}</p> : null}
            <div className="sc-actions">
              <button type="button" className="sc-btn" onClick={onClose}>{CTL.cancel}</button>
              <button type="submit" className={`sc-btn sc-primary${danger ? " sc-danger" : ""}`} disabled={pending}>{title}</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
