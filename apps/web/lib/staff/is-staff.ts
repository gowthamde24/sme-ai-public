import { ApiRequestError } from "@/lib/api/client";
import { staffConsole } from "@/lib/screens/flag";

import { apiMe } from "./api";
import { opsOrigin } from "./ops-host";

/**
 * The Workspaces page (owner, 15 Dec 2026): a staff account with no workspace gets "Open the staff console" in place of "Add a workspace". Asked only when the
 * console is on with the real API (STAFF_CONSOLE=1) and the person has no workspace. `GET /v1/admin/me`: an answer, or 403 `second_factor_required`, means a staff
 * row exists; 403 `not_staff` and anything else (a failure included) mean not staff, and the page stays as it was. SERVER ONLY.
 */
export async function isStaffAccount(accessToken: string): Promise<boolean> {
  if (staffConsole() !== "on") return false;
  try {
    await apiMe(accessToken);
    return true;
  } catch (error) {
    // C1, 15 Dec 2026: from a normal (aal1) session the call writes nothing; a staff row answers 403 second_factor_required (or forbidden: a role outside
    // owner/support/finance). A 401 (session_ended) needs an aal2 staff session, never the case on this page, and our client gives it no code: not staff.
    return error instanceof ApiRequestError && error.status === 403 && (error.code === "second_factor_required" || error.code === "forbidden");
  }
}

/** Where the console lives: its own host when OPS_HOST is set (production: /staff on app.stack19.com is a 404), else /staff on this host. */
export const staffConsoleHref = (origin: string | null = opsOrigin()): string => (origin ? `${origin}/staff` : "/staff");
