import { CTL } from "@/lib/staff/control-words";
import { shortDate } from "@/lib/staff/format";
import { type NumberTools, canMarkWorking, kycMoves, setupMove } from "@/lib/staff/number-tools";

import { ControlButton } from "./ControlButton";

const day = (iso: string | null) => (iso ? shortDate(iso) : null);
const words = (w: string | null) => (w ? w.replace(/_/g, " ") : null);

/**
 * "Numbers and verification" on the support view of a business (staff console P0, 18 Dec 2026; C1's #1574 + PR-5): each number and set-up with the moves its state allows, acted on by row id (a row without an id
 * gets no button), and the verification's reset. Who may press what follows the database: the set-up moves and the reset for owner and support; "Mark working" and the renewal for the staff Owner here.
 */
export function NumberToolsCard({ tools, tenantId, role }: { tools: NumberTools; tenantId: string; role: string }) {
  const owner = role === "owner";
  const meta = (...parts: (string | null)[]) => parts.filter(Boolean).join(" · ");
  return (
    <section className="sc-card sc-pad" aria-label={CTL.numTitle} data-part="number-tools">
      <h2 className="sc-h2">{CTL.numTitle}</h2>
      <p className="sc-note">{CTL.numNote}</p>
      <h3 className="sc-h2">{CTL.numNumbers}</h3>
      {tools.numbers.length === 0 ? <p className="sc-mut">{CTL.numNone}</p> : (
        <ul className="sc-rows">
          {tools.numbers.map((x, i) => (
            <li key={x.id ?? `n${i}`} data-number={x.last4}>
              <div>
                <b>ending {x.last4}</b>
                <small className="sc-mut">{meta(words(x.state), x.boughtAt ? `bought ${day(x.boughtAt)}` : null, x.rentStatus ? `rent ${words(x.rentStatus)}` : null, x.paidUntil ? `paid until ${day(x.paidUntil)}` : null, x.renews === false ? "renewal stopped" : null)}</small>
              </div>
              <div className="sc-rowtags">
                {!x.id ? <small className="sc-mut">{CTL.numNoId}</small> : owner ? (
                  <>
                    {canMarkWorking(x) ? <ControlButton label={CTL.numReady} title={CTL.numReady} intro={CTL.numReadyIntro} request={{ kind: "number_state", tenantId, id: x.id, state: "ready" }} confirm="READY" part="num-ready" /> : null}
                    {x.rentStatus ? (
                      <>
                        {/* the API says whether it renews (PR-5): only the button that changes it; an older API that does not say: both */}
                        {x.renews !== false ? <ControlButton label={CTL.numStop} title={CTL.numStop} intro={CTL.numStopIntro} request={{ kind: "number_renewal", tenantId, id: x.id, renew: false }} confirm="STOP" danger part="num-stop" /> : null}
                        {x.renews !== true ? <ControlButton label={CTL.numRenew} title={CTL.numRenew} intro={CTL.numRenewIntro} request={{ kind: "number_renewal", tenantId, id: x.id, renew: true }} confirm="RENEW" part="num-renew" /> : null}
                      </>
                    ) : null}
                    {/* give it back at VoiceLink (C1's PR-12): the staff Owner only; the API refuses a number that is not attached any more */}
                    <ControlButton label={CTL.numRelease} title={`${CTL.numRelease}: ending ${x.last4}`} intro={CTL.numReleaseIntro(x.last4)} request={{ kind: "number_release", tenantId, id: x.id }} fields="release" confirm={x.last4} minWords={20} danger part="num-release" />
                  </>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      )}
      <h3 className="sc-h2">{CTL.numSetup}</h3>
      {tools.settingUp.length === 0 ? <p className="sc-mut">{CTL.numNone}</p> : (
        <ul className="sc-rows">
          {tools.settingUp.map((x, i) => {
            const move = setupMove(x);
            return (
              <li key={x.id ?? `s${i}`} data-setup={x.last4}>
                <div>
                  <b>ending {x.last4}</b>
                  <small className="sc-mut">{meta(words(x.state), words(x.reason), x.attempts !== null ? `tries ${x.attempts}` : null)}</small>
                </div>
                <div className="sc-rowtags">
                  {!x.id ? <small className="sc-mut">{CTL.numNoId}</small> : move === "needs_team" ? (
                    <ControlButton label={CTL.numToTeam} title={CTL.numToTeam} intro={CTL.numToTeamIntro} request={{ kind: "number_state", tenantId, id: x.id, state: "needs_team" }} part="num-team" />
                  ) : move === "retry" ? (
                    <ControlButton label={CTL.numRetry} title={CTL.numRetry} intro={CTL.numRetryIntro} request={{ kind: "number_state", tenantId, id: x.id, state: "retry" }} part="num-retry" />
                  ) : null}
                </div>
              </li>
            );
          })}
        </ul>
      )}
      <h3 className="sc-h2">{CTL.numVerification}</h3>
      <p className="sc-mut" data-part="kyc-state">{tools.verification ? meta(words(tools.verification.state), words(tools.verification.reason)) : "Not started"}</p>
      {kycMoves(tools.verification).length > 0 ? (
        <div className="sc-actions">
          {kycMoves(tools.verification).map((to) => (
            <ControlButton key={to} label={to === "in_progress" ? CTL.kycToProgress : CTL.kycToStart} title={to === "in_progress" ? CTL.kycToProgress : CTL.kycToStart} intro={CTL.kycIntro} request={{ kind: "kyc_reset", tenantId, to }} part={`kyc-${to}`} />
          ))}
        </div>
      ) : null}
    </section>
  );
}
