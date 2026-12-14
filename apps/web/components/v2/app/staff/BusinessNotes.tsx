import { addNoteAction } from "@/app/staff/ops-actions";
import type { Note } from "@/lib/staff/ops";
import { OPS } from "@/lib/staff/ops-words";

/** Notes on a business (owner, support; append-only, never shown to the business): the list, newest first, and Add a note (a plain form, no script). */
const when = (iso: string) => new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" }).format(new Date(iso));

export function BusinessNotes({ notes, tenantId, access, done, failed }: { notes: Note[]; tenantId: string; access: string; done: boolean; failed: boolean }) {
  return (
    <section className="sc-card sc-pad" id="notes" aria-label={OPS.notesTitle} data-part="notes">
      <h2 className="sc-h2">{OPS.notesTitle}</h2>
      <p className="sc-note">{OPS.notesNote}</p>
      {notes.length === 0 ? (
        <p className="sc-mut sc-quiet">{OPS.noNotes}</p>
      ) : (
        <ol className="sc-timeline">
          {notes.map((n) => (
            <li key={n.id} data-kind="note">
              <p className="sc-inbox-meta sc-mut">
                <span>{n.staff}</span>
                <time dateTime={n.at}>{when(n.at)}</time>
              </p>
              <p className="sc-message">{n.body}</p>
            </li>
          ))}
        </ol>
      )}
      <form action={addNoteAction.bind(null, tenantId, access)} className="sc-form" data-part="note-form">
        <label className="sc-field">
          {OPS.addNote}
          <textarea className="sc-textarea" name="body" rows={3} maxLength={1000} required />
        </label>
        {done ? <p role="status" className="sc-ok">{OPS.noteDone}</p> : null}
        {failed ? <p role="alert" className="sc-err">{OPS.noteFailed}</p> : null}
        <button type="submit" className="sc-btn">{OPS.saveNote}</button>
      </form>
    </section>
  );
}
