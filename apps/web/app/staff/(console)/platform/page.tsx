import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { MissingCard } from "@/components/v2/app/staff/MissingCard";
import { PlatformSwitches } from "@/components/v2/app/staff/PlatformSwitches";
import { SignupPlanCard } from "@/components/v2/app/staff/SignupPlanCard";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { loadStaff } from "@/lib/staff/load";
import { canChangeSwitches, canSeePlatformPage, readPlatform, readSignupPlan } from "@/lib/staff/platform-settings";
import { TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "Platform · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

const pill = (same: boolean | null) => (same === null ? <span className="sc-pill">Not known</span> : same ? <span className="sc-pill ok">Same</span> : <span className="sc-pill bad">DIFFERENT</span>);

/**
 * Staff console, "Platform" (P0 card 6, 18 Dec 2026; C1's #1572): the platform's switches, the policy versions of the web, the API and the database side by side, the charged prices next to what the site shows, and the
 * API's own switches: owner, support and finance read it. The number picker and all WhatsApp sending can be changed HERE by the staff Owner (a reason and a typed word each); the outgoing-call pause stays on
 * Outgoing calls and sign-ups on Launch.
 */
export default async function PlatformPage() {
  const state = await loadStaff();
  if (!state.ok) return null;
  const { overview, keep } = state.data;
  if (!canSeePlatformPage(overview.role)) return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  const [got, signupPlan] = await Promise.all([readPlatform(overview.role), readSignupPlan(overview.role)]);
  if (!got.ok && got.failure === "signed_out") redirect("/staff/signed-out");
  return (
    <>
      <Topbar title="Platform" envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="platform">
        <p className="sc-note">The whole platform at a glance. A difference between what we charge and what the site shows, or between the policy versions, is marked DIFFERENT: fix it before it reaches a customer.</p>
        {!got.ok ? (
          <MissingCard got={got} title="Platform" />
        ) : (
          <>
            <PlatformSwitches s={got.data.controls} owner={canChangeSwitches(overview.role)} />
            {/* the plan new businesses start on (C1's P2-C); a server without the read (404) shows nothing */}
            {signupPlan.ok ? <SignupPlanCard p={signupPlan.data} owner={canChangeSwitches(overview.role)} names={Object.fromEntries(got.data.plans.map((x) => [x.id, x.onSale === false ? `${x.name} (not on sale)` : x.name]))} /> : signupPlan.failure === "not_found" ? null : <MissingCard got={signupPlan} title="Plan new businesses start on" />}
            <section className="sc-card sc-pad" aria-label="Switches" data-part="platform-switches-read">
              <h2 className="sc-h2">Other switches</h2>
              <ul className="sc-list">
                {got.data.switches.map((x) => (
                  <li key={x.label} className="sc-li">
                    <span>{x.label}</span>
                    <b>{x.warn ? <span className="sc-pill bad">{x.value}</span> : x.value}</b>
                  </li>
                ))}
              </ul>
            </section>
            <section className="sc-card sc-pad" aria-label="Policy versions" data-part="platform-versions">
              <h2 className="sc-h2">Policy versions</h2>
              <ul className="sc-rows">
                {got.data.versions.map((v) => (
                  <li key={v.kind} data-kind={v.kind}>
                    <div>
                      <b>{v.kind === "terms" ? "Terms" : "Privacy notice"}</b>
                      <small className="sc-mut">web {v.web ?? "not known"} · API {v.api ?? "not known"} · database {v.database ?? "not known"}</small>
                    </div>
                    <div className="sc-rowtags">{pill(v.same)}</div>
                  </li>
                ))}
              </ul>
              <p className="sc-note">Sign-up statements version: {got.data.doorVersion ?? "not known"}.</p>
            </section>
            <section className="sc-card sc-pad" aria-label="Prices" data-part="platform-prices">
              <h2 className="sc-h2">Prices: charged and shown</h2>
              <ul className="sc-rows">
                {got.data.prices.map((p) => (
                  <li key={p.label} data-price={p.label}>
                    <div>
                      <b>{p.label}</b>
                      <small className="sc-mut">charged {p.charged} · the site shows {p.shown}</small>
                    </div>
                    <div className="sc-rowtags">{pill(p.same)}</div>
                  </li>
                ))}
              </ul>
              <p className="sc-note">Plans in the price list: {got.data.plans.length === 0 ? "none" : got.data.plans.map((p) => `${p.name} (${p.monthly} a month, ${p.minutes} minutes included${p.onSale === false ? ", not on sale" : ""})`).join("; ")}.</p>
            </section>
            <section className="sc-card sc-pad" aria-label="API switches" data-part="platform-api-flags">
              <h2 className="sc-h2">API switches</h2>
              {got.data.apiFlags.length === 0 ? (
                <p className="sc-mut">Not known.</p>
              ) : (
                <ul className="sc-list">
                  {got.data.apiFlags.map((f) => (
                    <li key={f.name} className="sc-li">
                      <span>{f.name.replace(/_/g, " ")}</span>
                      <b>{f.value}</b>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </>
        )}
      </div>
    </>
  );
}
