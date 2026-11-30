import { ApiAuthError } from "@/lib/api/client";
import { getEmployees } from "@/lib/api/employees";
import { employeeScreens } from "@/lib/screens/flag";

import type { PracticeEmployee } from "./practice-types";

/**
 * The AI employees a practice call can be held with (C1's docs/contracts/practice-call.md): the main assistant and every other one that is ON (the API answers with the main one for any other id, as on a
 * real call). Empty while the AI employees screens are off, or when the list cannot be read: the practice then runs with the main assistant and offers no choice. A rejected session is the caller's.
 */
export async function practiceEmployees(token: string, tenantId: string): Promise<PracticeEmployee[]> {
  if (employeeScreens() === "off") return [];
  try {
    const { employees } = await getEmployees(token, tenantId);
    return employees.filter((e) => e.isDefault || e.status === "on").map((e) => ({ id: e.id, name: e.name, isDefault: e.isDefault }));
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return [];
  }
}
