"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState, useTransition } from "react";

import { controlAction } from "@/app/staff/control-actions";
import { CTL } from "@/lib/staff/control-words";
import { DNC_PHONE, INVITE_ROLES, REF, checkPatch } from "@/lib/staff/controls";
import { NOTE_MAX, REASONS } from "@/lib/staff/reasons";
import { TEXT } from "@/lib/staff/words";

import type { ControlButtonProps } from "./ControlButton";
import { leaveIfSignedOut } from "./outcome";
import { StepUp } from "./StepUp";

/** The dialog of a ControlButton, in a chunk of its own (13 Dec 2026): it loads when the button is pressed, so no page carries it in its first JavaScript. */
const numOrNull = (v: string): number | null | "bad" => {
  const t = v.trim().replace(/,/g, "");
  if (t === "") return null;
  return /^\d{1,7}$/.test(t) ? Number(t) : "bad";
};

export function ControlDialog({ title, intro, request, confirm, fields = null, limitsNow, capNow, candidates = [], minutesNow = null, roles = [], profileNow = null, pickKey = "", pickLabel = "", reasoned = true, minWords = 3, danger, onClose }: ControlButtonProps & { onClose: () => void }) {
  const id = useId();
  const router = useRouter();
  const [code, setCode] = useState("");
  const [note, setNote] = useState("");
  const [typed, setTyped] = useState("");
  const [lim, setLim] = useState({ callMinutes: limitsNow?.callMinutes?.toString() ?? "", lines: limitsNow?.lines?.toString() ?? "", leadFinderPerMonth: limitsNow?.leadFinderPerMonth?.toString() ?? "" });
  const [refs, setRefs] = useState({ erasure: "", hosting: "", dpdpReview: "", restoreDrill: "" });
  const [invite, setInvite] = useState({ email: "", name: "", role: "support" as string });
  const [cap, setCap] = useState(capNow?.toString() ?? "");
  const [phone, setPhone] = useState("");
  const [picked, setPicked] = useState("");
  const [owner, setOwner] = useState({ newOwner: "", removeOld: false, word: "" });
  // the boxes start from what the business has now (C1's #1620): a box left as it was is not sent
  const was = { gstin: profileNow?.gstin ?? "", legal_name: profileNow?.billing.legal_name ?? "", address: profileNow?.billing.address ?? "", bcity: profileNow?.billing.city ?? "", state_code: profileNow?.billing.state_code ?? "", pin: profileNow?.billing.pin ?? "" };
  const [prof, setProf] = useState({ name: "", city: "", withBilling: false, ...was });
  const [allow, setAllow] = useState({ minutes: minutesNow?.toString() ?? "", messages: "" });
  const [newRole, setNewRole] = useState(roles[0] ?? "");
  const [force, setForce] = useState("");
  const [step, setStep] = useState<"form" | "done">("form");
  const [doneNote, setDoneNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    box.current?.querySelector<HTMLElement>("input, textarea, select")?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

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
    if (fields === "cap") {
      const n = numOrNull(cap);
      if (typeof n !== "number" || n < 1 || n > 50) return CTL.capHint;
      return { ...request, dailyCap: n };
    }
    if (fields === "phone") {
      if (!DNC_PHONE.test(phone.trim())) return CTL.phoneHint;
      return { ...request, phone: phone.trim() };
    }
    if (fields === "owner") {
      if (!candidates.some((c) => c.id === owner.newOwner)) return CTL.fail.invalid!;
      if (owner.word !== "OWNER") return CTL.fail.confirm_mismatch!;
      return { ...request, newOwner: owner.newOwner, removeOld: owner.removeOld, confirmWord: owner.word };
    }
    if (fields === "profile") {
      const typed = (v: string) => (v.trim() === "" ? undefined : v.trim());
      // only what changed: a GSTIN or billing details left as they were are not sent (so the business's activity names only real corrections)
      const gstin = typed(prof.gstin)?.toUpperCase();
      const billingChanged = (["legal_name", "address", "bcity", "state_code", "pin"] as const).some((k) => prof[k].trim() !== was[k].trim());
      const raw = { name: typed(prof.name), city: typed(prof.city), gstin: gstin !== undefined && gstin !== was.gstin.toUpperCase() ? gstin : undefined, ...(prof.withBilling && billingChanged ? { billing: { legal_name: prof.legal_name, address: prof.address, city: prof.bcity, state_code: prof.state_code.trim(), pin: prof.pin } } : {}) };
      const patch = checkPatch(Object.fromEntries(Object.entries(raw).filter(([, v]) => v !== undefined)));
      return patch ? { ...request, patch } : CTL.profileHint;
    }
    if (fields === "allowance") {
      const m = numOrNull(allow.minutes);
      const g = numOrNull(allow.messages);
      if (typeof m !== "number" || typeof g !== "number" || m > 100_000 || g > 1_000_000) return CTL.allowanceHint;
      return { ...request, callMinutes: m, messages: g };
    }
    if (fields === "role") {
      if (!roles.includes(newRole)) return CTL.fail.invalid!;
      return { ...request, role: newRole };
    }
    if (fields === "release") {
      const f = force.trim();
      if (f !== "" && f !== "RELEASE-ACTIVE") return CTL.fail.confirm_mismatch!;
      return { ...request, forceWord: f === "" ? null : f };
    }
    if (fields === "pick") {
      if (!pickKey || !candidates.some((c) => c.id === picked)) return CTL.pickHint;
      return { ...request, [pickKey]: picked };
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
    if (reasoned && (!REASONS.some((x) => x.code === code) || note.trim().length < minWords)) return void setError(fields === "owner" ? CTL.ownerHint : fields === "release" ? CTL.numReleaseHint : minWords > 3 ? CTL.archiveHint : CTL.fail.reason_required!);
    if (confirm && typed !== confirm) return void setError(CTL.fail.confirm_mismatch!);
    setError(null);
    const out = await controlAction(r, reasoned ? code : "", reasoned ? note.trim() : "", confirm ? typed : null);
    if (out.ok) {
      setDoneNote(out.data.note ?? null);
      setStep("done");
      router.refresh();
      return;
    }
    if (leaveIfSignedOut(out.failure)) return;
    setError(CTL.fail[out.failure] ?? CTL.fail.unavailable!);
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    start(send);
  }

  return (
    <div className="sc-veil" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      {step === "done" ? (
        <div className="sc-dialog" role="dialog" aria-modal="true" aria-labelledby={`${id}-t`} data-part="control-done">
          <h2 id={`${id}-t`}>{title}</h2>
          <p role="status">{CTL.done}</p>
          {doneNote ? <p data-part="done-note">{doneNote}</p> : null}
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
            {fields === "cap" ? (
              <>
                <label className="sc-field">{CTL.capLabel}<input className="sc-input" inputMode="numeric" value={cap} onChange={(e) => { setCap(e.target.value); setError(null); }} data-part="cap" /></label>
                <p className="sc-hint">{CTL.capHint}</p>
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
            {fields === "phone" ? (
              <>
                <label className="sc-field">{CTL.phoneLabel}<input className="sc-input" type="tel" inputMode="tel" autoComplete="off" value={phone} onChange={(e) => { setPhone(e.target.value); setError(null); }} data-part="dnc-phone" /></label>
                <p className="sc-hint">{CTL.phoneHint}</p>
              </>
            ) : null}
            {fields === "owner" ? (
              <>
                <label className="sc-field">
                  {CTL.ownerNew}
                  <select className="sc-input" value={owner.newOwner} onChange={(e) => { setOwner((o) => ({ ...o, newOwner: e.target.value })); setError(null); }} data-part="owner-new">
                    <option value="">—</option>
                    {candidates.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
                  </select>
                </label>
                <label className="sc-radio">
                  <input type="checkbox" checked={owner.removeOld} onChange={(e) => setOwner((o) => ({ ...o, removeOld: e.target.checked }))} data-part="owner-remove-old" />
                  <span>{CTL.ownerRemoveOld}</span>
                </label>
              </>
            ) : null}
            {fields === "profile" ? (
              <>
                <label className="sc-field">{CTL.profileName}<input className="sc-input" autoComplete="off" maxLength={120} value={prof.name} onChange={edit(setProf, "name")} data-part="profile-name" /></label>
                <label className="sc-field">{CTL.profileTown}<input className="sc-input" autoComplete="off" maxLength={80} value={prof.city} onChange={edit(setProf, "city")} data-part="profile-town" /></label>
                <label className="sc-field">{CTL.profileGstin}<input className="sc-input" autoComplete="off" spellCheck={false} maxLength={15} value={prof.gstin} onChange={edit(setProf, "gstin")} data-part="profile-gstin" /></label>
                <label className="sc-radio">
                  <input type="checkbox" checked={prof.withBilling} onChange={(e) => { setProf((v) => ({ ...v, withBilling: e.target.checked })); setError(null); }} data-part="profile-with-billing" />
                  <span>{CTL.profileBilling}</span>
                </label>
                {prof.withBilling ? (
                  <fieldset data-part="profile-billing">
                    <label className="sc-field">{CTL.billLegal}<input className="sc-input" autoComplete="off" maxLength={200} value={prof.legal_name} onChange={edit(setProf, "legal_name")} /></label>
                    <label className="sc-field">{CTL.billAddress}<input className="sc-input" autoComplete="off" maxLength={300} value={prof.address} onChange={edit(setProf, "address")} /></label>
                    <label className="sc-field">{CTL.billCity}<input className="sc-input" autoComplete="off" maxLength={80} value={prof.bcity} onChange={edit(setProf, "bcity")} /></label>
                    <label className="sc-field">{CTL.billState}<input className="sc-input" inputMode="numeric" maxLength={2} value={prof.state_code} onChange={edit(setProf, "state_code")} /></label>
                    <label className="sc-field">{CTL.billPin}<input className="sc-input" inputMode="numeric" maxLength={6} value={prof.pin} onChange={edit(setProf, "pin")} /></label>
                  </fieldset>
                ) : null}
                <p className="sc-hint">{CTL.profileHint}</p>
              </>
            ) : null}
            {fields === "allowance" ? (
              <>
                <label className="sc-field">{CTL.allowanceMinutes}<input className="sc-input" inputMode="numeric" value={allow.minutes} onChange={edit(setAllow, "minutes")} data-part="allowance-minutes" /></label>
                <label className="sc-field">{CTL.allowanceMessages}<input className="sc-input" inputMode="numeric" value={allow.messages} onChange={edit(setAllow, "messages")} data-part="allowance-messages" /></label>
                <p className="sc-hint">{CTL.allowanceHint}</p>
              </>
            ) : null}
            {fields === "role" ? (
              <label className="sc-field">
                {CTL.roleNew}
                <select className="sc-input" value={newRole} onChange={(e) => { setNewRole(e.target.value); setError(null); }} data-part="role-new">
                  {roles.map((r) => <option key={r} value={r}>{CTL.roleNames[r] ?? r}</option>)}
                </select>
              </label>
            ) : null}
            {fields === "pick" ? (
              <label className="sc-field">
                {pickLabel}
                <select className="sc-input" value={picked} onChange={(e) => { setPicked(e.target.value); setError(null); }} data-part="pick">
                  <option value="">—</option>
                  {candidates.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
                </select>
              </label>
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
                {minWords > 3 ? <p className="sc-hint">{fields === "owner" ? CTL.ownerHint : fields === "release" ? CTL.numReleaseHint : CTL.archiveHint}</p> : null}
                {/* a business's own action: the shop reads the reason (a platform switch belongs to no business, so it says nothing) */}
                {"tenantId" in request ? <p className="sc-hint" data-part="reason-shown">{TEXT.reasonShown}</p> : null}
              </>
            ) : null}
            {confirm ? (
              <label className="sc-field">
                {CTL.typeToConfirm(confirm)}
                <input className="sc-input" autoComplete="off" spellCheck={false} value={typed} onChange={(e) => { setTyped(e.target.value); setError(null); }} data-part="confirm" />
              </label>
            ) : null}
            {fields === "owner" ? (
              <label className="sc-field">
                {CTL.ownerWord}
                <input className="sc-input" autoComplete="off" spellCheck={false} value={owner.word} onChange={(e) => { setOwner((o) => ({ ...o, word: e.target.value })); setError(null); }} data-part="owner-word" />
              </label>
            ) : null}
            {fields === "release" ? (
              <label className="sc-field">
                {CTL.numReleaseForce}
                <input className="sc-input" autoComplete="off" spellCheck={false} value={force} onChange={(e) => { setForce(e.target.value); setError(null); }} data-part="release-force" />
              </label>
            ) : null}
            {error ? <p role="alert" className="sc-err">{error}<StepUp text={error} /></p> : null}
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
