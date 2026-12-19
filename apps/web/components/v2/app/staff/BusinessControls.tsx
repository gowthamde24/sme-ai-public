import { ControlButton } from "@/components/v2/app/staff/ControlButton";
import { CTL } from "@/lib/staff/control-words";
import type { ProfileNow } from "@/lib/staff/billing-details";
import type { Controls } from "@/lib/staff/controls";

/**
 * "Controls" on a business's page (work order item 2): the state of each switch in words, and for the owner the button that changes it (reason, typed confirmation where C1's doc asks; no authenticator code per action (asked at sign-in only, owner 14 Dec 2026)). Support sees the
 * state only. Server markup; the buttons are the only script.
 */
const day = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" });
const limitText = (own: number | null, now: number | null) => (now === null ? "no limit" : own === null ? `${now.toLocaleString("en-IN")} (plan)` : now.toLocaleString("en-IN"));

function Row({ label, state, tone, children, part }: { label: string; state: string; tone?: "ok" | "warn" | "bad"; children?: React.ReactNode; part: string }) {
  return (
    <li data-part={part}>
      <div>
        <b>{label}</b>
        <small className="sc-mut">
          <span className={`sc-pill ${tone ?? ""}`}>{state}</span>
        </small>
      </div>
      {children ? <div className="sc-rowtags">{children}</div> : null}
    </li>
  );
}

export function BusinessControls({ c, owner, profileNow = null, packs = [], support = false, finance = false }: { c: Controls; owner: boolean; /** the business types staff may correct to (C1's P2-B; the shop's own list); empty = no button */ packs?: { id: string; label: string }[]; /** what the profile correction starts from (C1's #1620); null = not read */ profileNow?: ProfileNow | null; /** a support member: the people's "Sign out everywhere" (C1's PR-7); every other button stays the owner's / a support member: "Correct business details" (C1's PR-9); every other button stays the owner's */ support?: boolean; /** a finance member: "Cancel plan" (C1's PR-8); every other button stays the owner's */ finance?: boolean }) {
  const t = c.tenantId;
  const can = owner;
  // who may become the owner: a member who is not an owner already (C1's PR-8)
  const candidates = c.people.filter((p) => p.role !== "owner").map((p) => ({ id: p.userId, label: [p.name, p.role, p.emailMasked || null].filter(Boolean).join(" · ") }));
  return (
    <section className="sc-card sc-pad sc-controls" aria-label={CTL.sectionTitle} data-part="controls">
      <h2 className="sc-h2">{CTL.sectionTitle}</h2>
      <p className="sc-note">{owner ? CTL.sectionNote : CTL.ownerOnly}</p>
      {c.demo ? <p className="sc-note">{CTL.demo}</p> : null}
      {(can || support) && !c.archived ? <p className="sc-back-row"><ControlButton label={CTL.profileFix} title={CTL.profileFix} intro={CTL.profileIntro} request={{ kind: "profile_fix", tenantId: t }} fields="profile" profileNow={profileNow} part="profile-fix" />{packs.length > 0 ? <ControlButton label={CTL.packFix} title={CTL.packFix} intro={CTL.packFixIntro} request={{ kind: "pack_fix", tenantId: t }} fields="pick" pickKey="pack" pickLabel={CTL.packLabel} candidates={packs} confirm="PACK" part="pack-fix" /> : null}</p> : null}
      <ul className="sc-rows">
        <Row label={CTL.billing} state={c.billingExempt ? CTL.billingExempt : CTL.billingNormal} tone={c.billingExempt ? "warn" : "ok"} part="billing">
          {can && !c.demo ? (
            <ControlButton
              label={c.billingExempt ? CTL.makeBilled : CTL.makeFree}
              title={c.billingExempt ? CTL.makeBilled : CTL.makeFree}
              request={{ kind: "billing_exempt", tenantId: t, exempt: !c.billingExempt }}
              confirm={c.name}
              danger={!c.billingExempt}
              part="billing-exempt"
            />
          ) : null}
          {(can || finance) && !c.demo ? <ControlButton label={CTL.planCancel} title={CTL.planCancel} intro={CTL.planCancelIntro} request={{ kind: "plan_cancel", tenantId: t }} confirm="CANCEL" danger part="plan-cancel" /> : null}
        </Row>
        <Row label={CTL.limits} state={`${CTL.callMinutes("month")}: ${limitText(c.limits.callMinutes, c.effective.callMinutes)} · ${CTL.lines}: ${limitText(c.limits.lines, c.effective.lines)} · ${CTL.leadFinder}: ${limitText(c.limits.leadFinderPerMonth, c.effective.leadFinderPerMonth)}`} part="limits">
          {can ? <ControlButton label={CTL.limitsEdit} title={CTL.limitsEdit} request={{ kind: "limits", tenantId: t }} fields="limits" limitsNow={c.limits} part="limits-edit" /> : null}
        </Row>
        <Row label={CTL.workspace} state={c.archived ? CTL.archivedOn(c.archivedAt ? day(c.archivedAt) : "") : CTL.active} tone={c.archived ? "warn" : "ok"} part="workspace">
          {can && !c.demo ? (
            c.archived ? (
              <ControlButton label={CTL.restore} title={CTL.restore} request={{ kind: "restore", tenantId: t }} part="restore" />
            ) : (
              <ControlButton label={CTL.archive} title={CTL.archive} request={{ kind: "archive", tenantId: t }} confirm={c.name} minWords={20} danger part="archive" />
            )
          ) : null}
        </Row>
        <Row label={CTL.realData} state={c.realDataOn ? CTL.realOn : CTL.realOff} tone={c.realDataOn ? "warn" : undefined} part="real-data">
          {can && !c.demo ? (
            c.realDataOn ? (
              <ControlButton label={CTL.realClose} title={CTL.realClose} request={{ kind: "real_data", tenantId: t, on: false }} part="real-data-close" />
            ) : (
              <ControlButton label={CTL.realOpen} title={CTL.realOpen} request={{ kind: "real_data", tenantId: t, on: true }} fields="refs" confirm={c.name} danger part="real-data-open" />
            )
          ) : null}
        </Row>
        <Row label={`${CTL.numberRent} (${CTL.platformWide})`} state={c.numberRentPlatformOn ? CTL.numberRentOn : CTL.numberRentOff} part="number-rent">
          {can ? <ControlButton label={c.numberRentPlatformOn ? CTL.rentOff : CTL.rentOn} title={c.numberRentPlatformOn ? CTL.rentOff : CTL.rentOn} intro={CTL.platformIntro} request={{ kind: "number_rent", on: !c.numberRentPlatformOn }} confirm="RENT" danger part="number-rent-switch" /> : null}
        </Row>
      </ul>
      {c.people.length > 0 ? (
        <>
          <h3 className="sc-h3">{CTL.people}</h3>
          <ul className="sc-rows" data-part="people">
            {c.people.map((p) => (
              <li key={p.userId} data-id={p.userId}>
                <div>
                  <b>{p.name}</b>
                  <small className="sc-mut">{[p.role, p.emailMasked || null].filter(Boolean).join(" · ")}</small>
                </div>
                <div className="sc-rowtags">
                  <span className={`sc-pill ${p.twoStepOn ? "ok" : ""}`}>{p.twoStepOn ? CTL.twoStepOn : CTL.twoStepOff}</span>
                  {can && p.twoStepOn ? <ControlButton label={CTL.resetTwoStep} title={CTL.resetTwoStep} intro={CTL.resetIntro(p.name)} request={{ kind: "reset_two_step", tenantId: t, userId: p.userId }} confirm="RESET" danger part="reset-two-step" /> : null}
                  {can || support ? <ControlButton label={CTL.signOut} title={CTL.signOut} intro={CTL.signOutIntro(p.name)} request={{ kind: "sessions_end", tenantId: t, userId: p.userId }} part="sign-out" /> : null}
                  {can && p.role !== "owner" && p.emailMasked ? <ControlButton label={CTL.memberRemove} title={CTL.memberRemove} intro={CTL.memberRemoveIntro(p.name)} request={{ kind: "member_remove", tenantId: t, userId: p.userId }} confirm={p.emailMasked} danger part="member-remove" /> : null}
                  {can && p.role === "owner" && candidates.length > 0 ? <ControlButton label={CTL.ownerChange} title={CTL.ownerChange} intro={CTL.ownerChangeIntro(p.name)} request={{ kind: "owner_change", tenantId: t, oldOwner: p.userId }} fields="owner" candidates={candidates} confirm={c.name} minWords={20} danger part="owner-change" /> : null}
                </div>
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </section>
  );
}
