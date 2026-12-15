import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { NoticeBar } from "@/components/v2/notices/NoticeBar";
import { noticeProps } from "@/components/v2/notices/NoticeSlot";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { loadStaff } from "@/lib/staff/load";
import { KIND_LABEL, NOTICE_KINDS, NOTICE_OUTCOMES, type NoticeOutcome, canSeeNotices, isoToIst, readNoticeForm, readStaffNotices } from "@/lib/staff/notices";
import { TEXT } from "@/lib/staff/words";

import { endNoticeAction, noticeAction } from "../../notices-actions";

export const metadata: Metadata = { title: "Notices · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

const DONE: Record<NoticeOutcome, { ok: boolean; text: string }> = {
  created: { ok: true, text: "The notice is saved. It shows from its start time until its end time." },
  ended: { ok: true, text: "The notice has ended. It no longer shows." },
  invalid: { ok: false, text: "Something in the form is not right. Nothing was published." },
  not_allowed: { ok: false, text: "Your role cannot do that. Nothing changed." },
  not_found: { ok: false, text: "That notice was not found. Nothing changed." },
  failed: { ok: false, text: "That did not go through. Nothing changed; try again in a minute." },
  signed_out: { ok: false, text: "You were signed out." },
};
const STATE_LABEL = { live: "Showing now", scheduled: "Planned", ended: "Ended" } as const;
const ist = (iso: string) => `${isoToIst(iso).replace("T", " ")} IST`;

/** The typed fields from the address (Preview), or none. */
function draftOf(v: unknown): Record<string, string> | null {
  if (typeof v !== "string" || v.length > 12000) return null;
  try {
    const x = JSON.parse(Buffer.from(v, "base64url").toString("utf8")) as unknown;
    return typeof x === "object" && x !== null ? Object.fromEntries(Object.entries(x).filter(([, s]) => typeof s === "string")) as Record<string, string> : null;
  } catch {
    return null;
  }
}

/**
 * Staff console, "Notices" (owner, 15 Dec 2026; C1's contract): write a short notice that shows at the top of the app and the sign-in pages: Information, Planned maintenance or a
 * Service problem; for everyone or for chosen businesses; from a start to an end time (India time, at most 30 days). "Preview" shows the real bar first; "Publish" saves it; "End now"
 * stops one (it cannot be undone). Owner and support. Plain server-action forms: no script on the page beyond the bar's own Hide.
 */
export default async function NoticesPage({ searchParams }: PageProps<"/staff/notices">) {
  const state = await loadStaff();
  if (!state.ok) return null;
  const { overview, keep } = state.data;
  if (!canSeeNotices(overview.role)) return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  const got = await readStaffNotices(overview.role);
  if (!got.ok && got.failure === "signed_out") redirect("/staff/signed-out");
  const q = await searchParams;
  const done = typeof q.done === "string" && (NOTICE_OUTCOMES as readonly string[]).includes(q.done) ? DONE[q.done as NoticeOutcome] : null;
  const draft = draftOf(q.draft);
  const checked = draft ? readNoticeForm(Object.entries(draft).reduce((f, [k, v]) => (f.append(k, v), f), new FormData())) : null;
  const v = (k: string, fallback = "") => draft?.[k] ?? fallback;
  const now = Date.parse(overview.generatedAt) || 0; // the console's own clock (react-hooks/purity: no Date.now() in render)
  return (
    <>
      <Topbar title="Notices" envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="notices">
        {done ? (
          <p role="status" className="sc-card sc-pad" data-part="notices-done">
            <span className={`sc-pill ${done.ok ? "ok" : "bad"}`}>{done.ok ? "Done" : "Not done"}</span> {done.text}
          </p>
        ) : null}

        <section className="sc-card sc-pad" aria-label="New notice" data-part="notice-new">
          <h2 className="sc-h2">New notice</h2>
          <p className="sc-note">It shows as a slim line at the top of the app and of the sign-in pages, in the person&apos;s language when you write one (else English). A service problem cannot be hidden by the reader; the others can.</p>
          {checked && !checked.ok ? <p role="alert" className="sc-err">{checked.why}</p> : null}
          {checked?.ok ? (
            <div data-part="notice-preview">
              <p className="sc-note">Preview (English{(["te", "hi", "kn"] as const).filter((l) => checked.draft.text[l]).map((l) => `, ${l}`).join("")}):</p>
              <NoticeBar {...noticeProps([{ id: "preview", kind: checked.draft.kind, text: checked.draft.text, endsAt: checked.draft.endsAt }], "en")} />
              <p className="sc-note">
                {checked.draft.audience === "all" ? "For every business and the sign-in pages." : `For ${checked.draft.tenantIds.length} chosen business${checked.draft.tenantIds.length === 1 ? "" : "es"}.`} From {ist(checked.draft.startsAt)} to {ist(checked.draft.endsAt)}.
              </p>
            </div>
          ) : null}
          <form action={noticeAction} className="sc-form" data-part="notice-form">
            <input type="hidden" name="keep" value={keep} />
            <label className="sc-field">
              Kind
              <select className="sc-input" name="kind" defaultValue={v("kind", "info")}>
                {NOTICE_KINDS.map((k) => <option key={k} value={k}>{KIND_LABEL[k]}</option>)}
              </select>
            </label>
            <label className="sc-field">
              Who sees it
              <select className="sc-input" name="audience" defaultValue={v("audience", "all")}>
                <option value="all">Every business, and the sign-in pages</option>
                <option value="selected">Only the businesses below</option>
              </select>
            </label>
            <label className="sc-field">
              Business ids (only for chosen businesses; one per line, up to 200)
              <textarea className="sc-input" name="businesses" rows={3} defaultValue={v("businesses")} />
            </label>
            <label className="sc-field">
              Starts (India time)
              <input className="sc-input" type="datetime-local" name="starts" required defaultValue={v("starts", isoToIst(new Date(now).toISOString()))} />
            </label>
            <label className="sc-field">
              Ends (India time, at most 30 days later)
              <input className="sc-input" type="datetime-local" name="ends" required defaultValue={v("ends", isoToIst(new Date(now + 3_600_000).toISOString()))} />
            </label>
            <label className="sc-field">
              Text in English (3 to 300 characters, plain words)
              <textarea className="sc-input" name="text_en" rows={2} required minLength={3} maxLength={300} defaultValue={v("text_en")} />
            </label>
            {(["te", "hi", "kn"] as const).map((l) => (
              <label key={l} className="sc-field">
                {{ te: "Telugu", hi: "Hindi", kn: "Kannada" }[l]} (optional; English shows when empty)
                <textarea className="sc-input" name={`text_${l}`} rows={2} maxLength={300} defaultValue={v(`text_${l}`)} />
              </label>
            ))}
            <label className="sc-field">
              Reason for the staff log (optional)
              <input className="sc-input" name="reason" maxLength={300} defaultValue={v("reason")} />
            </label>
            <p className="sc-toolrow">
              <button type="submit" name="go" value="preview" className="sc-btn">Preview</button>
              <button type="submit" name="go" value="publish" className="sc-btn sc-primary" disabled={!checked?.ok}>Publish</button>
            </p>
          </form>
        </section>

        {!got.ok ? (
          <InlineScreen title={TEXT.unavailableTitle} body={got.ref ? `${TEXT.unavailableBody} (${got.ref})` : TEXT.unavailableBody} keep={keep} />
        ) : (
          <section className="sc-card sc-pad" aria-label="Notices" data-part="notice-list">
            <h2 className="sc-h2">Notices</h2>
            {got.data.length === 0 ? (
              <p className="sc-mut">No notices yet.</p>
            ) : (
              <ul className="sc-rows">
                {got.data.map((n) => (
                  <li key={n.id} data-notice={n.id}>
                    <div>
                      <b>{KIND_LABEL[n.kind]}</b> <span className={`sc-pill ${n.state === "live" ? "ok" : n.state === "scheduled" ? "warn" : ""}`}>{STATE_LABEL[n.state]}</span>
                      <small className="sc-mut">
                        {n.text.en} · {n.audience === "all" ? "everyone" : `${n.tenantIds.length} business${n.tenantIds.length === 1 ? "" : "es"}`} · {ist(n.startsAt)} to {ist(n.endsAt)}
                      </small>
                    </div>
                    {n.state !== "ended" ? (
                      <div className="sc-rowtags">
                        <form action={endNoticeAction.bind(null, n.id)}>
                          <input type="hidden" name="keep" value={keep} />
                          <button className="sc-btn" type="submit">End now</button>
                        </form>
                      </div>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}
      </div>
    </>
  );
}
