import { CTL } from "@/lib/staff/control-words";
import type { PlatformSwitches as Switches } from "@/lib/staff/platform-settings";

import { ControlButton } from "./ControlButton";

/**
 * The number picker and the WhatsApp brake (staff console P0, 18 Dec 2026; C1's PR-2): the two platform switches that were SQL only, with no staff name and no Audit row. On the Platform page (one place for
 * every switch). Everyone who opens it sees their state; only the staff Owner gets the buttons (a reason, the typed word PICKER / WHATSAPP-OFF / WHATSAPP-ON, one Audit row). Server markup; the buttons load their dialog on the first press.
 */
export function PlatformSwitches({ s, owner }: { s: Switches; owner: boolean }) {
  const p = s.picker;
  return (
    <section className="sc-card sc-pad" aria-label={CTL.switchesTitle} data-part="platform-switches">
      <h2 className="sc-h2">{CTL.switchesTitle}</h2>
      <p className="sc-note">{CTL.switchesNote}</p>
      <ul className="sc-list">
        <li className="sc-li" data-switch="picker">
          <span>{CTL.pickerTitle}</span>
          {p ? (
            <b>
              <span className={`sc-pill ${p.enabled ? "ok" : "bad"}`} data-part="picker-state">{p.enabled ? CTL.pickerOn : CTL.pickerOff}</span>
              <small data-part="picker-cap">{p.today === null ? CTL.pickerCap(p.dailyCap) : CTL.pickerToday(p.today, p.dailyCap)}</small>
              {p.maxPerWorkspace !== null ? <small>{CTL.pickerPerBusiness(p.maxPerWorkspace)}</small> : null}
            </b>
          ) : (
            <b className="sc-mut">{CTL.notSaid}</b>
          )}
        </li>
        <li className="sc-li" data-switch="number-rent">
          <span>{CTL.numberRent}</span>
          {s.numberRentOn === null ? <b className="sc-mut">{CTL.notSaid}</b> : <b><span className={`sc-pill ${s.numberRentOn ? "ok" : "warn"}`} data-part="number-rent-state">{s.numberRentOn ? CTL.numberRentOn : CTL.numberRentOff}</span></b>}
        </li>
        {/* C1's PR-10: the terms gate, the two switches that are the owner's own decision, the plan allowances */}
        <li className="sc-li" data-switch="terms">
          <span>{CTL.termsTitle}</span>
          {s.termsRequired === null ? <b className="sc-mut">{CTL.notSaid}</b> : <b><span className={`sc-pill ${s.termsRequired ? "ok" : "warn"}`} data-part="terms-state">{s.termsRequired ? CTL.termsOn : CTL.termsOff}</span></b>}
        </li>
        {([["billing_enforced", CTL.billingEnforcedTitle, s.billingEnforced], ["lapse_erasure", CTL.lapseErasureTitle, s.lapseErasure]] as const).map(([key, label, on]) => (
          <li className="sc-li" data-switch={key} key={key}>
            <span>{label}</span>
            {on === null ? <b className="sc-mut">{CTL.notSaid}</b> : <b><span className={`sc-pill ${on ? "warn" : ""}`} data-part={`${key}-state`}>{on ? CTL.switchOn : CTL.switchOff}</span><small>{CTL.ownerDecision}</small></b>}
          </li>
        ))}
        <li className="sc-li" data-switch="outbox">
          <span>{CTL.outboxTitle}</span>
          {s.outboxOn === null ? (
            <b className="sc-mut">{CTL.notSaid}</b>
          ) : (
            <b><span className={`sc-pill ${s.outboxOn ? "ok" : "bad"}`} data-part="outbox-state">{s.outboxOn ? CTL.outboxOn : CTL.outboxOff}</span></b>
          )}
        </li>
      </ul>
      {owner ? (
        <div className="sc-actions" data-part="switch-buttons">
          {p ? (
            <>
              <ControlButton
                label={p.enabled ? CTL.pickerTurnOff : CTL.pickerTurnOn}
                title={p.enabled ? CTL.pickerTurnOff : CTL.pickerTurnOn}
                intro={`${CTL.platformIntro} ${p.enabled ? CTL.pickerIntroOff : CTL.pickerIntroOn}`}
                request={{ kind: "picker", enabled: !p.enabled, dailyCap: p.dailyCap }}
                confirm="PICKER"
                danger={p.enabled}
                part="picker-switch"
              />
              <ControlButton label={CTL.pickerChangeCap} title={CTL.pickerChangeCap} intro={CTL.pickerIntroCap} request={{ kind: "picker", enabled: p.enabled }} fields="cap" capNow={p.dailyCap} confirm="PICKER" part="picker-cap-change" />
            </>
          ) : null}
          {s.numberRentOn !== null ? (
            <ControlButton label={`${CTL.numberRent}: ${s.numberRentOn ? CTL.rentOff : CTL.rentOn}`} title={`${CTL.numberRent}: ${s.numberRentOn ? CTL.rentOff : CTL.rentOn}`} intro={CTL.platformIntro} request={{ kind: "number_rent", on: !s.numberRentOn }} confirm="RENT" danger part="number-rent-switch" />
          ) : null}
          {s.termsRequired !== null ? (
            <ControlButton label={s.termsRequired ? CTL.termsTurnOff : CTL.termsTurnOn} title={s.termsRequired ? CTL.termsTurnOff : CTL.termsTurnOn} intro={CTL.termsIntro} request={{ kind: "terms_gate", enabled: !s.termsRequired }} confirm="TERMS" danger={s.termsRequired} part="terms-switch" />
          ) : null}
          {([["billing_enforced", CTL.billingEnforcedTitle, s.billingEnforced], ["lapse_erasure", CTL.lapseErasureTitle, s.lapseErasure]] as const).map(([key, label, on]) =>
            on === null ? null : (
              <ControlButton key={key} label={`${label}: ${on ? CTL.turnOff : CTL.turnOn}`} title={`${label}: ${on ? CTL.turnOff : CTL.turnOn}`} intro={CTL.ownerDecision} request={{ kind: "billing_switch", key, enabled: !on }} confirm={key.toUpperCase()} danger part={`${key}-switch`} />
            ),
          )}
          {s.outboxOn !== null ? (
            <ControlButton
              label={s.outboxOn ? CTL.outboxStop : CTL.outboxStart}
              title={s.outboxOn ? CTL.outboxStop : CTL.outboxStart}
              intro={`${CTL.platformIntro} ${s.outboxOn ? CTL.outboxIntroStop : CTL.outboxIntroStart}`}
              request={{ kind: "outbox", enabled: !s.outboxOn }}
              confirm={s.outboxOn ? "WHATSAPP-OFF" : "WHATSAPP-ON"}
              danger={s.outboxOn}
              part="outbox-switch"
            />
          ) : null}
        </div>
      ) : (
        <p className="sc-mut" data-part="owner-changes">{CTL.ownerChanges}</p>
      )}
      {s.plans.length > 0 ? (
        <>
          <h3 className="sc-h3">{CTL.allowanceTitle}</h3>
          <ul className="sc-rows" data-part="plan-allowances">
            {s.plans.map((p) => (
              <li key={p.id} data-plan={p.id}>
                <div><b>{p.name}</b>{p.onSale === false ? <> <span className="sc-pill" data-part="not-on-sale">{CTL.notOnSale}</span></> : null}<small className="sc-mut">{CTL.minutesNow(p.minutes)}</small></div>
                {owner ? <div className="sc-rowtags"><ControlButton label={CTL.allowanceChange} title={`${CTL.allowanceChange}: ${p.name}`} intro={CTL.allowanceIntro(p.name)} request={{ kind: "plan_allowance", plan: p.id }} fields="allowance" minutesNow={p.minutes} confirm="ALLOWANCE" part="allowance-change" /></div> : null}
              </li>
            ))}
          </ul>
          {s.plans.some((p) => p.onSale === false) ? <p className="sc-note">{CTL.notOnSaleNote}</p> : null}
        </>
      ) : null}
    </section>
  );
}
