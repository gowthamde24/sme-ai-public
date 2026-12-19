import { ControlButton } from "@/components/v2/app/staff/ControlButton";
import { CTL } from "@/lib/staff/control-words";
import { INVITE_ROLES, type StaffMember } from "@/lib/staff/controls";

/** The Team page's body (work order item 2; owner only): who can sign in at the console, Add a person (a login that exists already), Remove (never yourself, never the owner), and what stays terminal-only. */
export function TeamList({ staff, meId }: { staff: StaffMember[]; meId: string }) {
  const day = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", timeZone: "Asia/Kolkata" });
  return (
    <div className="sc-analysis" data-part="team">
      <section className="sc-card sc-pad" aria-label={CTL.teamTitle}>
        <div className="sc-cardhead">
          <h2 className="sc-h2">{CTL.teamTitle}</h2>
          <ControlButton label={CTL.invite} title={CTL.invite} request={{ kind: "staff_invite" }} fields="invite" part="invite" />
        </div>
        <p className="sc-note">{CTL.teamNote}</p>
        <ul className="sc-rows">
          {staff.map((s) => {
            const me = s.staffId === meId;
            return (
              <li key={s.staffId} data-id={s.staffId}>
                <div>
                  <b>
                    {s.name}
                    {me ? <span className="sc-mut"> ({CTL.you})</span> : null}
                  </b>
                  <small className="sc-mut">{[s.emailMasked || null, s.lastSeenAt ? CTL.lastSeen(day(s.lastSeenAt)) : CTL.neverSeen].filter(Boolean).join(" · ")}</small>
                </div>
                <div className="sc-rowtags">
                  <span className="sc-pill">{CTL.roleNames[s.role] ?? s.role}</span>
                  <span className={`sc-pill ${s.twoStepOn ? "ok" : "warn"}`}>{s.twoStepOn ? CTL.twoStepOn : CTL.twoStepOff}</span>
                  {!s.active ? <span className="sc-pill">inactive</span> : null}
                  {!me && s.role !== "owner" && s.active ? <ControlButton label={CTL.roleChange} title={`${CTL.roleChange}: ${s.name}`} intro={CTL.roleChangeIntro(s.name)} request={{ kind: "staff_role", staffId: s.staffId }} fields="role" roles={INVITE_ROLES.filter((r) => r !== s.role)} confirm={s.name} part="role-change" /> : null}
                  {!me && s.role !== "owner" && s.active ? <ControlButton label={CTL.remove} title={`${CTL.remove}: ${s.name}`} request={{ kind: "staff_remove", staffId: s.staffId }} confirm={s.name} danger part="remove" /> : null}
                </div>
              </li>
            );
          })}
        </ul>
      </section>
      <p className="sc-note" data-part="terminal-only">{CTL.terminalOnly}</p>
    </div>
  );
}
