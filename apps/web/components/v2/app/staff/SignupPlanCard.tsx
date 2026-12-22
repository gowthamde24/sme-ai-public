import { CTL } from "@/lib/staff/control-words";
import type { SignupPlan } from "@/lib/staff/platform-settings";

import { ControlButton } from "./ControlButton";

/** "Plan new businesses start on" on the Platform page (C1's P2-C #1623): the plan now for everyone who may see the page; the staff Owner may choose another offered plan (type PLAN). It never changes a price. */
export function SignupPlanCard({ p, owner, names }: { p: SignupPlan; owner: boolean; /** plan id -> its name, from the platform read's plans (an id without one shows as itself) */ names: Record<string, string> }) {
  const say = (id: string) => names[id] ?? id.replace(/_/g, " ");
  const others = p.offered.filter((x) => x !== p.plan).map((x) => ({ id: x, label: say(x) }));
  return (
    <section className="sc-card sc-pad" aria-label={CTL.signupPlanTitle} data-part="signup-plan">
      <h2 className="sc-h2">{CTL.signupPlanTitle}</h2>
      <ul className="sc-list">
        <li className="sc-li"><span>{CTL.signupPlanLabel}</span><b data-part="signup-plan-now">{say(p.plan)}</b></li>
      </ul>
      {owner && others.length > 0 ? (
        <div className="sc-actions"><ControlButton label={CTL.signupPlanChange} title={CTL.signupPlanChange} intro={CTL.signupPlanIntro} request={{ kind: "signup_plan" }} fields="pick" pickKey="plan" pickLabel={CTL.signupPlanLabel} candidates={others} confirm="PLAN" part="signup-plan-change" /></div>
      ) : !owner ? <p className="sc-mut">{CTL.ownerChanges}</p> : null}
    </section>
  );
}
