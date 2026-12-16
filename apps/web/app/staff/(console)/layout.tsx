import { headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import type { ReactNode } from "react";

import { NoAccessScreen, TwoStepScreen, UnavailableScreen } from "@/components/v2/app/staff/PlainScreens";
import { StaffFrame } from "@/components/v2/app/staff/StaffFrame";
import { StaffSidebar } from "@/components/v2/app/staff/StaffSidebar";
import { WorkerStopped } from "@/components/v2/app/staff/WorkerStopped";
import { loadStaff } from "@/lib/staff/load";
import { activeNav } from "@/lib/staff/nav-active";
import type { NavKey } from "@/lib/staff/nav";

/**
 * The console's menu and frame around every screen (everything but the "session ended" page). It reads who the staff member is and the Overview's role, environment label and badges ONCE per request (the page shares that read). A staff session that ended goes to
 * /staff/signed-out; a staff member without two-step sign-in is told to turn it on; no staff access is one plain screen that never says why; anything else is "could not load". Nothing is drawn of the page then.
 */
export default async function ConsoleLayout({ children }: { children: ReactNode }) {
  const state = await loadStaff();
  const path = ((await headers()).get("x-sme-path") ?? "").split("?")[0];
  if (!state.ok) {
    if (state.failure === "signed_out") redirect("/staff/signed-out");
    // the money screens are not there for anyone who is not platform staff (planner, 30 Nov 2026); the rest of the console says "no access" without saying why
    if (state.failure === "second_factor_required") return <TwoStepScreen />;
    if (state.failure === "no_access" && (path.startsWith("/staff/invoices") || path.startsWith("/staff/contacts"))) notFound();
    return state.failure === "no_access" ? <NoAccessScreen /> : <UnavailableScreen reference={state.ref} />;
  }
  const { me, overview, keep } = state.data;
  return (
    <StaffFrame menu={<StaffSidebar me={me} overview={overview} keep={keep} active={activeNav(path) as NavKey} />} alert={overview.badges.workerStopped ? <WorkerStopped /> : null}>
      {children}
    </StaffFrame>
  );
}
