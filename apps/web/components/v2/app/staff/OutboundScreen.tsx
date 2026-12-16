import { count, dateTime, percentText } from "@/lib/staff/format";
import { CAP_MAX, type OutboundState, realOutboundOn, refusalRows, whyOff } from "@/lib/staff/outbound";
import { OUT_DONE, OUT_TEXT as T, type OutOutcome, PAUSE_WORD, refusalText } from "@/lib/staff/outbound-words";

import { scFieldLabel } from "./console-forms";

type Action = (formData: FormData) => Promise<void>;
const yesNo = (v: boolean | null) => (v === null ? T.unknown : v ? T.yes : T.no);
const onOff = (v: boolean | null) => (v === null ? T.unknown : v ? T.on : T.off);
const tone = (good: boolean | null) => (good === null ? "warn" : good ? "ok" : "bad");

/**
 * The staff console's "Outgoing calls" page body (C1's docs/contracts/admin-outbound.md): the switches in plain words, today's figures, the refusals by reason in words, and for the OWNER the big Pause / Resume control
 * (typed PAUSE or RESUME and a reason) and the daily limit per workspace (a reason). Support and finance read only. Plain server-action forms: no script.
 */
export function OutboundScreen({ state: s, owner, keep, done, pauseAction, capAction }: { state: OutboundState; owner: boolean; keep: string; done: OutOutcome | null; pauseAction: Action; capAction: Action }) {
  const on = realOutboundOn(s);
  const result = done ? OUT_DONE[done] : null;
  const refusals = refusalRows(s);
  const kind = s.paused ? "resume" : "pause";
  return (
    <>
      {done && result ? (
        <p role="status" className="sc-card sc-pad" data-part="outbound-done" data-outcome={done}>
          <span className={`sc-pill ${result.tone}`}>{result.tone === "ok" ? "Done" : "Not done"}</span> {result.text}
        </p>
      ) : null}

      <section className="sc-card sc-pad" aria-label="State" data-part="outbound-state" data-on={on ? "yes" : "no"}>
        <h2 className="sc-h2">
          <span className={`sc-pill ${on ? "ok" : "warn"}`}>{on ? T.on : T.off}</span> {on ? T.onTitle : T.offTitle}
        </h2>
        {s.paused ? (
          <p role="alert" className="sc-stop" data-part="outbound-paused">
            <b>{T.pausedSince(s.pausedAt ? dateTime(s.pausedAt) : null, s.pausedReason)}</b>
          </p>
        ) : null}
        {on ? (
          <p className="sc-note">{T.onBody}</p>
        ) : (
          <>
            <p className="sc-mut">{T.whyOff}</p>
            <ul className="sc-rows" data-part="outbound-why">
              {whyOff(s).map((line) => (
                <li key={line}>
                  <div>{line}</div>
                </li>
              ))}
            </ul>
          </>
        )}
        <p className="sc-note">{T.failClosed}</p>
      </section>

      <section className="sc-card sc-pad" aria-label={T.switches} data-part="outbound-switches">
        <h2 className="sc-h2">{T.switches}</h2>
        <ul className="sc-rows">
          <li data-switch="mode">
            <div><b>{T.mode}</b></div>
            <div className="sc-rowtags"><span className={`sc-pill ${s.mode === "live" ? "ok" : "warn"}`}>{s.mode ? T.modeWord[s.mode] : T.unknown}</span></div>
          </li>
          <li data-switch="live_confirmed">
            <div><b>{T.liveConfirmed}</b></div>
            <div className="sc-rowtags"><span className={`sc-pill ${tone(s.liveConfirmed)}`}>{yesNo(s.liveConfirmed)}</span></div>
          </li>
          <li data-switch="outbound_real">
            <div><b>{T.outboundReal}</b></div>
            <div className="sc-rowtags"><span className={`sc-pill ${tone(s.outboundReal)}`}>{onOff(s.outboundReal)}</span></div>
          </li>
          <li data-switch="outbound_enabled">
            <div><b>{T.outboundEnabled}</b></div>
            <div className="sc-rowtags"><span className={`sc-pill ${tone(s.outboundEnabled)}`}>{onOff(s.outboundEnabled)}</span></div>
          </li>
          <li data-switch="paused">
            <div><b>{T.staffPause}</b></div>
            <div className="sc-rowtags"><span className={`sc-pill ${s.paused ? "bad" : "ok"}`}>{s.paused ? T.paused : T.running}</span></div>
          </li>
        </ul>
      </section>

      <section className="sc-card sc-pad" aria-label={T.today} data-part="outbound-today">
        <h2 className="sc-h2">{T.today}</h2>
        <dl className="sc-facts">
          <div data-figure="placed"><dt>{T.placed}</dt><dd>{count(s.callsToday.placed)}</dd></div>
          <div data-figure="answered"><dt>{T.answered}</dt><dd>{count(s.callsToday.answered)}</dd></div>
          <div data-figure="refused"><dt>{T.refused}</dt><dd>{count(s.callsToday.refused)}</dd></div>
          <div data-figure="abandoned"><dt>{T.abandoned}</dt><dd>{s.abandonedRate24h === null ? T.abandonedFew : `${percentText(s.abandonedRate24h)}%`}</dd></div>
          <div data-figure="outbound_on"><dt>{T.outboundOn}</dt><dd>{count(s.workspacesWithOutboundOn)}</dd></div>
          <div data-figure="complaints"><dt>{T.complaints}</dt><dd>{count(s.complaintsPausedWorkspaces)}</dd></div>
          <div data-figure="cap"><dt>{T.cap}</dt><dd>{s.dailyCapDefault === null ? T.noCap : T.capValue(count(s.dailyCapDefault))}</dd></div>
        </dl>
      </section>

      <section className="sc-card sc-pad" aria-label={T.refusalsTitle} data-part="outbound-refusals">
        <h2 className="sc-h2">{T.refusalsTitle}</h2>
        {refusals.length === 0 ? (
          <p className="sc-mut sc-quiet">{T.noRefusals}</p>
        ) : (
          <ul className="sc-rows">
            {refusals.map(([word, n]) => (
              <li key={word} data-reason={word}>
                <div><b>{refusalText(word)}</b></div>
                <div className="sc-rowtags"><b>{count(n)}</b></div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {owner ? (
        <>
          <section className="sc-card sc-pad" aria-label={s.paused ? T.resumeTitle : T.pauseTitle} data-part={s.paused ? "resume-form" : "pause-form"}>
            <h2 className="sc-h2">{s.paused ? T.resumeTitle : T.pauseTitle}</h2>
            <p className={s.paused ? "sc-note" : "sc-stop"}>{s.paused ? T.resumeBody : T.pauseBody}</p>
            <form action={pauseAction} className="sc-form">
              <input type="hidden" name="kind" value={kind} />
              <input type="hidden" name="keep" value={keep} />
              <label className={scFieldLabel} htmlFor="outbound-reason">{T.reason}</label>
              <textarea id="outbound-reason" name="reason" className="sc-input" required minLength={3} maxLength={300} rows={2} />
              <label className={scFieldLabel} htmlFor="outbound-word">
                {T.typeWord} <b>{PAUSE_WORD[kind]}</b> {T.toConfirm}
              </label>
              <input id="outbound-word" name="confirm" className="sc-input" required autoComplete="off" spellCheck={false} pattern={PAUSE_WORD[kind]} />
              <button type="submit" className={s.paused ? "sc-btn sc-primary sc-launch-btn" : "sc-btn sc-launch-btn"} data-part="pause-button">
                {s.paused ? T.resumeButton : T.pauseButton}
              </button>
            </form>
          </section>

          <section className="sc-card sc-pad" aria-label={T.capTitle} data-part="cap-form">
            <h2 className="sc-h2">{T.capTitle}</h2>
            <p className="sc-note">{T.capBody}</p>
            <form action={capAction} className="sc-form">
              <input type="hidden" name="keep" value={keep} />
              <label className={scFieldLabel} htmlFor="outbound-cap">{T.capField}</label>
              <input id="outbound-cap" name="cap" className="sc-input" type="number" inputMode="numeric" min={1} max={CAP_MAX} step={1} defaultValue={s.dailyCapDefault ?? ""} />
              <label className={scFieldLabel}>
                <input type="checkbox" name="no_cap" /> {T.capNone}
              </label>
              <label className={scFieldLabel} htmlFor="outbound-cap-reason">{T.reason}</label>
              <textarea id="outbound-cap-reason" name="reason" className="sc-input" required minLength={3} maxLength={300} rows={2} />
              <button type="submit" className="sc-btn sc-primary" data-part="cap-button">{T.capButton}</button>
            </form>
          </section>
        </>
      ) : (
        <p className="sc-note" data-part="outbound-owner-only">{T.ownerOnly}</p>
      )}
    </>
  );
}
