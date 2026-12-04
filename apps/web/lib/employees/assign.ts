import { getEmployees } from "@/lib/api/employees";
import { employeeScreens } from "@/lib/screens/flag";

/** One choice in "Who does it": a live AI employee of the workspace. The default one is not listed (it is "the main assistant", the choice with no employee). */
export type Assignable = { id: string; name: string; roleTitle: string | null };

/**
 * The AI employees that can do a task or a job (EMPLOYEES on): only those that are ON (a paused or draft employee never answers: the default does) and are not the default. Nothing to choose = null (the screen draws no picker): the
 * flag off, a workspace with only its default employee, a failed read or a lost session (a nicety, never a reason to fail the page: the page itself already read the task or the job, and the next move goes to sign-in).
 */
export async function readAssignable(token: string, tenantId: string): Promise<Assignable[] | null> {
  if (employeeScreens() === "off") return null;
  try {
    const list = await getEmployees(token, tenantId);
    const out = list.employees.filter((e) => e.status === "on" && !e.isDefault).map((e): Assignable => ({ id: e.id, name: e.name, roleTitle: e.roleTitle }));
    return out.length > 0 ? out : null;
  } catch {
    return null;
  }
}
