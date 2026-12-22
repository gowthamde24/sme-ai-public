"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { removeExpiryAction, setExpiryAction } from "@/app/staff/numbers-actions";
import { EXPIRY_CHOICES, EXPIRY_KINDS, NUM } from "@/lib/staff/numbers-words";

import { leaveIfSignedOut } from "./outcome";
import { StepUp } from "./StepUp";

type Said = { text: string; bad: boolean } | null;
const failText = (failure: string) => NUM.fail[failure] ?? NUM.fail.unavailable;
const Msg = ({ said }: { said: Said }) => (said ? <p role={said.bad ? "alert" : "status"} className={said.bad ? "sc-err" : "sc-ok"}>{said.text}<StepUp text={said.text} /></p> : null);

/** Owner only: set (or move) an expiry date, with a reason. After it saves, the page is read again so the list shows it. */
export function ExpiryForm() {
  const router = useRouter();
  const [f, setF] = useState({ provider: "voicelink", kind: "did", label: "", expiresOn: "", reason: "" });
  const [said, setSaid] = useState<Said>(null);
  const [pending, start] = useTransition();
  const put = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    setF({ ...f, [k]: e.target.value });
    setSaid(null);
  };
  function go(e: React.FormEvent) {
    e.preventDefault();
    const label = f.label.trim();
    if (label.length < 1 || label.length > 80 || /[<>]/.test(label) || !/^\d{4}-\d{2}-\d{2}$/.test(f.expiresOn) || f.reason.trim().length < 3 || f.reason.trim().length > 300) return void setSaid({ text: NUM.formShort, bad: true });
    setSaid(null);
    start(async () => {
      const out = await setExpiryAction(f);
      if (out.ok) {
        setSaid({ text: NUM.setDone, bad: false });
        setF({ ...f, label: "", expiresOn: "", reason: "" });
        router.refresh();
        return;
      }
      if (leaveIfSignedOut(out.failure)) return;
      setSaid({ text: failText(out.failure), bad: true });
    });
  }
  return (
    <form className="sc-form" onSubmit={go} noValidate data-part="expiry-form">
      <label className="sc-field">
        {NUM.fProvider}
        <select className="sc-input" value={f.provider} onChange={put("provider")}>
          {EXPIRY_CHOICES.map((p) => <option key={p} value={p}>{NUM.provider[p]}</option>)}
        </select>
      </label>
      <label className="sc-field">
        {NUM.fKind}
        <select className="sc-input" value={f.kind} onChange={put("kind")}>
          {EXPIRY_KINDS.map((k) => <option key={k} value={k}>{NUM.kind[k]}</option>)}
        </select>
      </label>
      <label className="sc-field">
        {NUM.fLabel}
        <input className="sc-input" value={f.label} maxLength={80} onChange={put("label")} />
      </label>
      <label className="sc-field">
        {NUM.fDate}
        <input className="sc-input" type="date" value={f.expiresOn} onChange={put("expiresOn")} />
      </label>
      <label className="sc-field">
        {NUM.fReason}
        <input className="sc-input" value={f.reason} maxLength={300} onChange={put("reason")} />
      </label>
      <Msg said={said} />
      <button type="submit" className="sc-btn sc-primary" disabled={pending}>{NUM.setGo}</button>
    </form>
  );
}

/** Owner only: remove one date, with a reason (asked for in place, after "Remove"). */
export function ExpiryRemove({ id, label }: { id: string; label: string }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [said, setSaid] = useState<Said>(null);
  const [pending, start] = useTransition();
  if (!open) return <button type="button" className="sc-btn" aria-label={`${NUM.removeGo} ${label}`} onClick={() => setOpen(true)}>{NUM.removeGo}</button>;
  function go(e: React.FormEvent) {
    e.preventDefault();
    if (reason.trim().length < 3 || reason.trim().length > 300) return void setSaid({ text: NUM.fail.reason_required!, bad: true });
    setSaid(null);
    start(async () => {
      const out = await removeExpiryAction(id, reason);
      if (out.ok) {
        setSaid({ text: NUM.removeDone, bad: false });
        router.refresh();
        return;
      }
      if (leaveIfSignedOut(out.failure)) return;
      setSaid({ text: failText(out.failure), bad: true });
    });
  }
  return (
    <form className="sc-form" onSubmit={go} noValidate data-part="expiry-remove">
      <label className="sc-field">
        {NUM.removeReason}
        <input className="sc-input" value={reason} maxLength={300} onChange={(e) => { setReason(e.target.value); setSaid(null); }} />
      </label>
      <Msg said={said} />
      <p className="sc-toolrow">
        <button type="button" className="sc-btn" onClick={() => setOpen(false)}>{NUM.cancel}</button>
        <button type="submit" className="sc-btn sc-primary" disabled={pending}>{NUM.removeConfirm}</button>
      </p>
    </form>
  );
}
