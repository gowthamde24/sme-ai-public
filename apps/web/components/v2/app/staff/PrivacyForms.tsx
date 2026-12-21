"use client";

import { useRouter } from "next/navigation";
import { useId, useState, useTransition } from "react";

import { grievanceStepAction, showGrievanceContactAction, waitlistRemoveAction } from "@/app/staff/privacy-actions";
import { type GrievanceStatus, PRIV, nextSteps } from "@/lib/staff/privacy-words";

import { leaveIfSignedOut } from "./outcome";
import { StepUp } from "./StepUp";

type Said = { text: string; bad: boolean } | null;
const failText = (failure: string) => PRIV.fail[failure] ?? PRIV.fail.unavailable;
const Msg = ({ said }: { said: Said }) => (said ? <p role={said.bad ? "alert" : "status"} className={said.bad ? "sc-err" : "sc-ok"}>{said.text}<StepUp text={said.text} /></p> : null);

/** "Show contact": a reason (3 to 300 characters, in the staff log), then the person's name and contact in clear, for this staff member only, to write back from their own mailbox. Nothing is kept in the address. */
export function ShowContact({ id }: { id: string }) {
  const uid = useId();
  const [reason, setReason] = useState("");
  const [said, setSaid] = useState<Said>(null);
  const [clear, setClear] = useState<{ name: string; contact: string } | null>(null);
  const [pending, start] = useTransition();
  function go(e: React.FormEvent) {
    e.preventDefault();
    if (reason.trim().length < 3 || reason.trim().length > 300) return void setSaid({ text: PRIV.reasonShort, bad: true });
    setSaid(null);
    start(async () => {
      const out = await showGrievanceContactAction(id, reason);
      if (out.ok) return void setClear({ name: out.data.name, contact: out.data.contact });
      if (out.failure === "signed_out" && leaveIfSignedOut("signed_out")) return;
      setSaid({ text: failText(out.failure), bad: true });
    });
  }
  if (clear)
    return (
      <div data-part="contact-clear">
        <ul className="sc-list">
          <li className="sc-li"><span>{PRIV.name}</span><b>{clear.name}</b></li>
          <li className="sc-li"><span>{PRIV.contact}</span><b>{clear.contact}</b></li>
        </ul>
        <p className="sc-hint">{PRIV.shown}</p>
      </div>
    );
  return (
    <form className="sc-form" onSubmit={go} noValidate data-part="show-contact">
      <label className="sc-field">
        {PRIV.showReason}
        <input id={`${uid}-r`} className="sc-input" value={reason} maxLength={300} onChange={(e) => { setReason(e.target.value); setSaid(null); }} />
      </label>
      <Msg said={said} />
      <button type="submit" className="sc-btn" disabled={pending}>{PRIV.showGo}</button>
    </form>
  );
}

/** Record a step (forward only; a note is needed to close). After it saves, the page is read again so the status and the history show it. */
export function GrievanceStep({ id, status }: { id: string; status: GrievanceStatus }) {
  const router = useRouter();
  const steps = nextSteps(status);
  const [step, setStep] = useState<string>(steps[0] ?? "");
  const [note, setNote] = useState("");
  const [said, setSaid] = useState<Said>(null);
  const [pending, start] = useTransition();
  if (steps.length === 0) return <p className="sc-note" data-part="closed">{PRIV.closedNoSteps}</p>;
  function go(e: React.FormEvent) {
    e.preventDefault();
    const closing = step === "resolved" || step === "rejected";
    if (closing && note.trim() === "") return void setSaid({ text: PRIV.stepNeedsNote, bad: true });
    setSaid(null);
    start(async () => {
      const out = await grievanceStepAction(id, step, note);
      if (out.ok) {
        setSaid({ text: out.data.changed ? PRIV.stepDone : PRIV.stepSame, bad: false });
        setNote("");
        router.refresh();
        return;
      }
      if (out.failure === "signed_out" && leaveIfSignedOut("signed_out")) return;
      setSaid({ text: failText(out.failure), bad: true });
    });
  }
  return (
    <form className="sc-form" onSubmit={go} noValidate data-part="grievance-step">
      <label className="sc-field">
        {PRIV.stepLabel}
        <select className="sc-input" value={step} onChange={(e) => { setStep(e.target.value); setSaid(null); }}>
          {steps.map((s) => <option key={s} value={s}>{PRIV.status[s]}</option>)}
        </select>
      </label>
      <label className="sc-field">
        {PRIV.stepNote}
        <textarea className="sc-textarea" rows={3} value={note} maxLength={1000} onChange={(e) => { setNote(e.target.value); setSaid(null); }} />
      </label>
      <Msg said={said} />
      <button type="submit" className="sc-btn sc-primary" disabled={pending}>{PRIV.stepGo}</button>
    </form>
  );
}

/** Owner only: remove a person from the waitlist on their request (any spelling of the address or number matches; zero is a plain answer). */
export function WaitlistRemove() {
  const [contact, setContact] = useState("");
  const [reason, setReason] = useState("");
  const [said, setSaid] = useState<Said>(null);
  const [pending, start] = useTransition();
  function go(e: React.FormEvent) {
    e.preventDefault();
    if (contact.trim().length < 3) return void setSaid({ text: PRIV.wlContactShort, bad: true });
    if (reason.trim().length < 3 || reason.trim().length > 300) return void setSaid({ text: PRIV.reasonShort, bad: true });
    setSaid(null);
    start(async () => {
      const out = await waitlistRemoveAction(contact, reason);
      if (out.ok) {
        setSaid({ text: PRIV.wlRemoved(out.data.removed), bad: false });
        if (out.data.removed > 0) setContact("");
        return;
      }
      if (out.failure === "signed_out" && leaveIfSignedOut("signed_out")) return;
      setSaid({ text: failText(out.failure), bad: true });
    });
  }
  return (
    <form className="sc-form" onSubmit={go} noValidate data-part="waitlist-remove">
      <label className="sc-field">
        {PRIV.wlContact}
        <input className="sc-input" value={contact} maxLength={200} autoComplete="off" onChange={(e) => { setContact(e.target.value); setSaid(null); }} />
      </label>
      <label className="sc-field">
        {PRIV.wlReason}
        <input className="sc-input" value={reason} maxLength={300} onChange={(e) => { setReason(e.target.value); setSaid(null); }} />
      </label>
      <Msg said={said} />
      <button type="submit" className="sc-btn" disabled={pending}>{PRIV.wlGo}</button>
    </form>
  );
}
