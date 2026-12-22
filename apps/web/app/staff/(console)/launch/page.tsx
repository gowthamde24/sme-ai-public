import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { type SettingsDone, SignupSettingsCard } from "@/components/v2/app/staff/SignupSettings";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { CONFIRM_WORD, LAUNCH_OUTCOMES, type LaunchOutcome, readLaunchState } from "@/lib/staff/launch";
import { SETTING_KEYS } from "@/lib/staff/launch-settings";
import { type SettingsOutcome, SETTINGS_OUTCOMES } from "@/lib/staff/launch-settings-words";
import { loadStaff } from "@/lib/staff/load";
import { TEXT } from "@/lib/staff/words";

import { launchFormAction, signupSettingsFormAction } from "../../launch-actions";

export const metadata: Metadata = { title: "Launch · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

const when = (iso: string) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit", timeZone: "Asia/Kolkata" });
const DONE: Record<LaunchOutcome, { tone: "ok" | "warn" | "bad"; text: string }> = {
  opened: { tone: "ok", text: "Sign-ups are open. The website and the app show “Start free” within a minute." },
  closed: { tone: "ok", text: "Sign-ups are closed. People who already signed up keep what they have." },
  confirm_mismatch: { tone: "bad", text: "The word did not match. Nothing changed." },
  reason: { tone: "bad", text: "Write a reason (3 to 300 characters). Nothing changed." },
  already: { tone: "warn", text: "It was already like that. Nothing changed." },
  not_owner: { tone: "bad", text: "Only the owner can do this. Nothing changed." },
  failed: { tone: "bad", text: "That did not go through. Nothing changed; try again in a minute." },
  signed_out: { tone: "bad", text: "You were signed out." },
};

/** `?settings=<outcome>&changed=<keys>` after the sign-up settings form: only known words are drawn. */
function settingsDone(q: Record<string, string | string[] | undefined>): SettingsDone | null {
  if (typeof q.settings !== "string" || !(SETTINGS_OUTCOMES as readonly string[]).includes(q.settings)) return null;
  const named = typeof q.changed === "string" ? q.changed.split(",") : [];
  const changed = SETTING_KEYS.filter((k) => named.includes(k));
  return { outcome: q.settings as SettingsOutcome, changed };
}

/**
 * Staff console, "Launch" (owner, 14 Dec 2026: he presses ONE button at a time he chooses and the product goes public; C1's docs/contracts/launch.md). Owner and support see the state and the pre-flight list (red is a
 * warning, the button stays pressable); only the owner gets the button: type LAUNCH and a reason, then "Open for sign-ups since <time>", and Close sign-ups the same way with CLOSE. No authenticator code per action
 * (asked at sign-in only). Plain server-action forms: no script on the page. Below the button, the "Sign-up settings" card (16 Dec 2026, C1's admin-launch-settings.md) when the API sends them.
 */
export default async function LaunchPage({ searchParams }: PageProps<"/staff/launch">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  if (overview.role !== "owner" && overview.role !== "support") return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  const got = await readLaunchState(overview.role);
  if (!got.ok && got.failure === "signed_out") redirect("/staff/signed-out");
  const q = await searchParams;
  const done = typeof q.done === "string" && (LAUNCH_OUTCOMES as readonly string[]).includes(q.done) ? DONE[q.done as LaunchOutcome] : null;
  const owner = overview.role === "owner";
  return (
    <>
      <Topbar title="Launch" envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="launch">
        {done ? (
          <p role="status" className="sc-card sc-pad" data-part="launch-done">
            <span className={`sc-pill ${done.tone}`}>{done.tone === "ok" ? "Done" : "Not done"}</span> {done.text}
          </p>
        ) : null}
        {!got.ok ? (
          <InlineScreen title={TEXT.unavailableTitle} body={got.ref ? `${TEXT.unavailableBody} (${got.ref})` : TEXT.unavailableBody} keep={keep} />
        ) : (
          <>
            <section className="sc-card sc-pad" aria-label="State" data-part="launch-state" data-open={got.data.open ? "yes" : "no"}>
              {got.data.open ? (
                <h2 className="sc-h2">
                  <span className="sc-pill ok">Open</span> Open for sign-ups{got.data.since ? ` since ${when(got.data.since)}` : ""}
                  {got.data.by ? <small className="sc-mut"> · by {got.data.by}</small> : null}
                </h2>
              ) : (
                <h2 className="sc-h2">
                  <span className="sc-pill warn">Closed</span> Public sign-up is closed{got.data.closedAt ? ` (closed ${when(got.data.closedAt)})` : ""}
                </h2>
              )}
              <p className="sc-note">
                {got.data.open
                  ? "Anyone can sign up and use the assistant. Closing stops new sign-ups only: people who signed up keep what they have."
                  : "Before launch the website shows “Get free early access” and the waiting list. Launching opens sign-up for everyone and opens the assistant to every workspace; no approval step."}
              </p>
              <p className="sc-mut">{got.data.waitlistCount} on the waiting list.</p>
            </section>

            <section className="sc-card sc-pad" aria-label="Before you launch" data-part="preflight">
              <h2 className="sc-h2">Before you launch</h2>
              {got.data.preflight.length === 0 ? (
                <p className="sc-mut sc-quiet">No checks came back.</p>
              ) : (
                <ul className="sc-rows">
                  {got.data.preflight.map((p) => (
                    <li key={p.key} data-check={p.key} data-status={p.status}>
                      <div>
                        <b>{p.label}</b>
                        {p.detail ? <small className="sc-mut">{p.detail}</small> : null}
                      </div>
                      <div className="sc-rowtags">
                        <span className={`sc-pill ${p.status === "green" ? "ok" : p.status === "red" ? "bad" : p.status === "amber" ? "warn" : ""}`}>{p.status === "green" ? "Ready" : p.status === "red" ? "Not ready" : p.status === "amber" ? "Check" : "Info"}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
              {got.data.preflight.some((p) => p.status === "red") ? <p className="sc-note" data-part="preflight-red">Something is not ready. You can still launch, but fix the red lines first if you can.</p> : null}
            </section>

            {owner ? (
              <section className="sc-card sc-pad" aria-label={got.data.open ? "Close sign-ups" : "Launch"} data-part={got.data.open ? "close-form" : "launch-form"}>
                <h2 className="sc-h2">{got.data.open ? "Close sign-ups" : "Launch"}</h2>
                {!got.data.open && got.data.preflight.some((p) => p.key === "payments" && p.status === "red") ? (
                  // planner, 14 Dec 2026: LAUNCH only after payments are open (Release 2); the button still works (the owner's call) but the warning names what happens
                  <p role="alert" className="sc-stop" data-part="launch-payments-stop">
                    <b>Do not launch yet: payments are not open.</b> After launch the website tells visitors they add credits and pay per use, but nobody can add credits until payments are open. You can still press the button.
                  </p>
                ) : null}
                <form action={launchFormAction} className="sc-form">
                  <input type="hidden" name="kind" value={got.data.open ? "close" : "open"} />
                  <input type="hidden" name="keep" value={keep} />
                  <label className="sc-launch-label" htmlFor="launch-reason">Reason (for the audit log)</label>
                  <textarea id="launch-reason" name="reason" className="sc-input" required minLength={3} maxLength={300} rows={2} />
                  <label className="sc-launch-label" htmlFor="launch-word">
                    Type <b>{got.data.open ? CONFIRM_WORD.close : CONFIRM_WORD.open}</b> to confirm
                  </label>
                  <input id="launch-word" name="confirm" className="sc-input" required autoComplete="off" spellCheck={false} pattern={got.data.open ? CONFIRM_WORD.close : CONFIRM_WORD.open} />
                  <button type="submit" className={got.data.open ? "sc-btn sc-launch-btn" : "sc-btn sc-primary sc-launch-btn"} data-part="launch-button">
                    {got.data.open ? "Close sign-ups" : "LAUNCH: open sign-ups for everyone"}
                  </button>
                </form>
              </section>
            ) : (
              <p className="sc-note" data-part="owner-only">Only the owner can launch or close sign-ups.</p>
            )}

            {got.data.signup ? <SignupSettingsCard settings={got.data.signup} owner={owner} action={signupSettingsFormAction} keep={keep} done={settingsDone(q)} /> : null}
          </>
        )}
      </div>
    </>
  );
}
