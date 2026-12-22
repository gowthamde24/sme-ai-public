import { formatRupeesShort } from "@/lib/money";
import { count } from "@/lib/staff/format";
import { staffSignOutAction } from "@/app/staff/actions";
import { type SettingKey, type SettingsOutcome, SETTINGS_DONE, SETTINGS_TEXT as T } from "@/lib/staff/launch-settings-words";
import { SIGN_OUT_AND_IN } from "@/lib/staff/step-up";
import { MAX, SETTING_KEYS, SETTINGS_WORD, type SignupSettings, formValues } from "@/lib/staff/launch-settings";

import { scFieldLabel } from "./console-forms";

export type SettingsDone = { outcome: SettingsOutcome; changed: SettingKey[] };

/** One setting as the card writes it: Yes/No, ₹ (no paise when there are none), or a count. */
export function settingText(key: SettingKey, s: SignupSettings): string {
  switch (key) {
    case "phone_required":
      return s.phoneRequired ? T.yes : T.no;
    case "free_start_paise":
      return formatRupeesShort(s.freeStartPaise);
    case "email_only_paise":
      return formatRupeesShort(s.emailOnlyPaise);
    case "free_start_daily_cap":
      return count(s.freeStartDailyCap);
    case "email_only_daily_cap":
      return count(s.emailOnlyDailyCap);
  }
}

const MONEY_MAX_RUPEES = { free_start_paise: MAX.free_start_paise / 100, email_only_paise: MAX.email_only_paise / 100 } as const;

/**
 * The Launch page's "Sign-up settings" card (C1's docs/contracts/admin-launch-settings.md): owner and support read the five settings and the free starts given today; only the owner gets "Change" (a plain server-action
 * form inside <details>, no script): the five fields with what they started with in hidden `was_` fields, a reason and the typed word LAUNCH-SETTINGS. Drawn only when the API sent a well-formed `signup`.
 */
export function SignupSettingsCard({ settings, owner, action, keep, done }: { settings: SignupSettings; owner: boolean; action: (formData: FormData) => Promise<void>; keep: string; done: SettingsDone | null }) {
  const start = formValues(settings);
  const result = done ? SETTINGS_DONE[done.outcome] : null;
  return (
    <section className="sc-card sc-pad" aria-label={T.title} data-part="signup-settings">
      <h2 className="sc-h2">{T.title}</h2>
      {done && result ? (
        <p role="status" className="sc-settings-done" data-part="signup-settings-done" data-outcome={done.outcome}>
          <span className={`sc-pill ${result.tone}`}>{result.tone === "ok" ? "Done" : "Not done"}</span> {result.text}
          {done.outcome === "changed" && done.changed.length > 0 ? (
            <span data-part="signup-settings-changed">
              {" "}
              {T.changedPrefix} {done.changed.map((k) => `${T.label[k]} (now ${settingText(k, settings)})`).join(", ")}.
            </span>
          ) : null}
        </p>
      ) : null}
      {done?.outcome === "second_factor" ? (
        <form action={staffSignOutAction} data-part="step-up-form">
          <button type="submit" className="sc-btn">{SIGN_OUT_AND_IN}</button>
        </form>
      ) : null}
      <ul className="sc-rows">
        {SETTING_KEYS.map((k) => (
          <li key={k} data-setting={k}>
            <div>
              <b>{T.label[k]}</b>
              {k === "phone_required" ? <small className="sc-mut">{settings.phoneRequired ? T.phoneOn : T.phoneOff(formatRupeesShort(settings.emailOnlyPaise))}</small> : null}
            </div>
            <div className="sc-rowtags">{k === "phone_required" ? <span className={`sc-pill ${settings.phoneRequired ? "ok" : "warn"}`}>{settingText(k, settings)}</span> : <b>{settingText(k, settings)}</b>}</div>
          </li>
        ))}
        <li data-setting="free_starts_today">
          <div>
            <b>{T.today}</b>
            <small className="sc-mut">{T.todayNote}</small>
          </div>
          <div className="sc-rowtags">
            <b>{settings.freeStartsToday === null ? T.todayUnknown : count(settings.freeStartsToday)}</b>
          </div>
        </li>
      </ul>
      {owner ? (
        <details className="sc-settings-change" data-part="signup-settings-change" open={done !== null && done.outcome !== "changed"}>
          <summary className="sc-btn">{T.change}</summary>
          <form action={action} className="sc-form">
            <p className="sc-note">{T.formIntro}</p>
            <input type="hidden" name="keep" value={keep} />
            {SETTING_KEYS.map((k) => (
              <input key={k} type="hidden" name={`was_${k}`} value={start[k]} />
            ))}
            <div className="sc-settings-grid">
              <label className={scFieldLabel}>
                {T.label.phone_required}
                <select name="phone_required" className="sc-input" defaultValue={start.phone_required}>
                  <option value="true">{T.yes}</option>
                  <option value="false">{T.no}</option>
                </select>
              </label>
              {(["free_start_paise", "email_only_paise"] as const).map((k) => (
                <label key={k} className={scFieldLabel}>
                  {T.label[k]} <small className="sc-mut">({T.rupeesHint})</small>
                  <input name={k} className="sc-input" type="number" inputMode="decimal" required min={0} max={MONEY_MAX_RUPEES[k]} step="0.01" defaultValue={start[k]} />
                </label>
              ))}
              {(["free_start_daily_cap", "email_only_daily_cap"] as const).map((k) => (
                <label key={k} className={scFieldLabel}>
                  {T.label[k]} <small className="sc-mut">({T.capsHint})</small>
                  <input name={k} className="sc-input" type="number" inputMode="numeric" required min={0} max={MAX[k]} step={1} defaultValue={start[k]} />
                </label>
              ))}
            </div>
            <label className={scFieldLabel} htmlFor="settings-reason">
              {T.reason}
            </label>
            <textarea id="settings-reason" name="reason" className="sc-input" required minLength={3} maxLength={300} rows={2} />
            <label className={scFieldLabel} htmlFor="settings-word">
              {T.typeWord} <b>{SETTINGS_WORD}</b> {T.toConfirm}
            </label>
            <input id="settings-word" name="confirm" className="sc-input" required autoComplete="off" spellCheck={false} pattern={SETTINGS_WORD} />
            <button type="submit" className="sc-btn sc-primary" data-part="signup-settings-save">
              {T.save}
            </button>
          </form>
        </details>
      ) : (
        <p className="sc-note" data-part="signup-settings-owner-only">
          {T.ownerOnly}
        </p>
      )}
    </section>
  );
}
