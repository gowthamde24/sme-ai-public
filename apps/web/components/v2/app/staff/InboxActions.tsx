"use client";

import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { inboxAction } from "@/app/staff/inbox-actions";
import type { InboxKind } from "@/lib/staff/inbox";
import type { Canned } from "@/lib/staff/inbox-source";
import type { INBOX } from "@/lib/staff/inbox-words";

import { leaveIfSignedOut } from "./outcome";

// the business picker for "Make a ticket" loads when it is opened (inbox-ticket.tsx)
const TicketPicker = dynamic(() => import("./inbox-ticket").then((m) => m.TicketPicker), { ssr: false });

/**
 * The actions on one request (C1's admin-console-inbox.md; notes-level, no fresh code, each one audited): Reply by e-mail from support@ (with the saved replies), a staff note, Close with a note or Reopen, and Make a ticket for a
 * business (contact messages). After each, the page is read again, so the history shows what happened, including a reply that was saved but not sent.
 */
/** The words the actions use, handed over by the server (the word list stays out of the browser's first JavaScript). */
export type ActionWords = Pick<typeof INBOX, "replyTitle" | "replyFrom" | "noEmailHere" | "saved" | "insert" | "subject" | "body" | "send" | "sentOk" | "noteTitle" | "noteHint" | "saveNote" | "noteSaved" | "closeTitle" | "closeGo" | "reopen" | "ticketTitle" | "ticketHint" | "find" | "ticketMade"> & { fail: Record<string, string> };

export function InboxActions({ kind, id, status, hasEmail, hasTicket, subject: subject0, canned, keep, w: INBOX }: { kind: InboxKind; id: string; status: string; hasEmail: boolean; hasTicket: boolean; subject: string; canned: Canned[]; keep: string; w: ActionWords }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [subject, setSubject] = useState(subject0);
  const [body, setBody] = useState("");
  const [note, setNote] = useState("");
  const [closing, setClosing] = useState("");
  const [said, setSaid] = useState<{ where: string; text: string; bad?: boolean } | null>(null);
  const [picking, setPicking] = useState(false);

  function run(where: string, action: Record<string, unknown>, ok: string, after?: () => void) {
    setSaid(null);
    start(async () => {
      const out = await inboxAction(kind, id, action);
      if (out.ok) {
        after?.();
        setSaid({ where, text: ok });
        router.refresh();
        return;
      }
      if (out.failure !== "no_email" && leaveIfSignedOut(out.failure)) return;
      setSaid({ where, text: INBOX.fail[out.failure] ?? INBOX.fail.unavailable!, bad: true });
    });
  }
  const msg = (where: string) => (said?.where === where ? <p role={said.bad ? "alert" : "status"} className={said.bad ? "sc-err" : "sc-ok"}>{said.text}</p> : null);

  return (
    <div className="sc-analysis" data-part="inbox-actions">
      <section className="sc-card sc-pad" aria-label={INBOX.replyTitle}>
        <h2 className="sc-h2">{INBOX.replyTitle}</h2>
        {hasEmail ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              run("reply", { action: "reply", subject, body }, INBOX.sentOk, () => setBody(""));
            }}
            className="sc-form"
            data-part="inbox-reply"
          >
            <p className="sc-hint">{INBOX.replyFrom}</p>
            {canned.length > 0 ? (
              <label className="sc-field">
                {INBOX.saved}
                <select className="sc-input" value="" onChange={(e) => { const c = canned.find((x) => x.id === e.target.value); if (c) setBody((b) => (b ? `${b}\n\n${c.body}` : c.body)); }} data-part="canned">
                  <option value="">{INBOX.insert}…</option>
                  {canned.map((c) => <option key={c.id} value={c.id}>{c.title}</option>)}
                </select>
              </label>
            ) : null}
            <label className="sc-field">
              {INBOX.subject}
              <input className="sc-input" value={subject} maxLength={140} onChange={(e) => setSubject(e.target.value)} />
            </label>
            <label className="sc-field">
              {INBOX.body}
              <textarea className="sc-textarea" rows={6} value={body} maxLength={4000} onChange={(e) => setBody(e.target.value)} />
            </label>
            {msg("reply")}
            <button type="submit" className="sc-btn sc-primary" disabled={pending || body.trim() === "" || subject.trim().length < 3}>{INBOX.send}</button>
          </form>
        ) : (
          <p className="sc-note" data-part="no-email">{INBOX.noEmailHere}</p>
        )}
      </section>

      <section className="sc-card sc-pad" aria-label={INBOX.noteTitle}>
        <h2 className="sc-h2">{INBOX.noteTitle}</h2>
        <form onSubmit={(e) => { e.preventDefault(); run("note", { action: "note", body: note }, INBOX.noteSaved, () => setNote("")); }} className="sc-form" data-part="inbox-note">
          <p className="sc-hint">{INBOX.noteHint}</p>
          <textarea className="sc-textarea" rows={3} value={note} maxLength={1000} aria-label={INBOX.noteTitle} onChange={(e) => setNote(e.target.value)} />
          {msg("note")}
          <button type="submit" className="sc-btn" disabled={pending || note.trim() === ""}>{INBOX.saveNote}</button>
        </form>
      </section>

      <section className="sc-card sc-pad" aria-label={status === "closed" ? INBOX.reopen : INBOX.closeTitle}>
        {status === "closed" ? (
          <>
            {msg("reopen")}
            <button type="button" className="sc-btn" disabled={pending} onClick={() => run("reopen", { action: "reopen" }, INBOX.noteSaved)} data-part="inbox-reopen">{INBOX.reopen}</button>
          </>
        ) : (
          <form onSubmit={(e) => { e.preventDefault(); run("close", { action: "close", note: closing }, INBOX.noteSaved, () => setClosing("")); }} className="sc-form" data-part="inbox-close">
            <h2 className="sc-h2">{INBOX.closeTitle}</h2>
            <textarea className="sc-textarea" rows={2} value={closing} maxLength={1000} aria-label={INBOX.closeTitle} onChange={(e) => setClosing(e.target.value)} />
            {msg("close")}
            <button type="submit" className="sc-btn" disabled={pending || closing.trim() === ""}>{INBOX.closeGo}</button>
          </form>
        )}
      </section>

      {kind === "contact" && !hasTicket ? (
        <section className="sc-card sc-pad" aria-label={INBOX.ticketTitle} data-part="inbox-ticket">
          <h2 className="sc-h2">{INBOX.ticketTitle}</h2>
          <p className="sc-hint">{INBOX.ticketHint}</p>
          {picking ? (
            <TicketPicker
              keep={keep}
              onPick={(tenantId) => run("ticket", { action: "ticket", tenantId }, INBOX.ticketMade, () => setPicking(false))}
              pending={pending}
            />
          ) : (
            <button type="button" className="sc-btn" onClick={() => setPicking(true)}>{INBOX.find}</button>
          )}
          {msg("ticket")}
        </section>
      ) : null}
    </div>
  );
}
