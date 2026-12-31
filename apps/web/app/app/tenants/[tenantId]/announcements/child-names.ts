import { listStudents } from "@/lib/api/education";

/** The API gives at most 100 students a page (education/routes.py), so a bigger class or school is read page by page. */
export const STUDENT_PAGE = 100;
/** A reasonable upper limit of students read for one check (15 pages); beyond it the check says it was not complete. */
export const STUDENT_MAX = 1500;

/**
 * The first names of the ACTIVE students a message goes to (a class or section by id; the whole school when none), read page by page. `complete` is false when the school is bigger than STUDENT_MAX or a page could not be read: the check page then says the look for a child's name was not complete (it is only a warning anyway). SERVER ONLY.
 */
export async function studentFirstNames(accessToken: string, tenantId: string, scope: { programmeId?: string; groupId?: string }): Promise<{ names: string[]; complete: boolean }> {
  const names: string[] = [];
  let after: string | null = null;
  try {
    for (let page = 0; page < STUDENT_MAX / STUDENT_PAGE; page += 1) {
      const out: Awaited<ReturnType<typeof listStudents>> = await listStudents(accessToken, tenantId, { ...scope, status: "active", limit: STUDENT_PAGE, ...(after ? { after } : {}) });
      for (const s of out.items) names.push((s.display_name ?? s.contact_name ?? "").trim().split(/\s+/)[0] ?? "");
      if (!out.next_cursor) return { names, complete: true };
      after = out.next_cursor;
    }
    return { names, complete: false };
  } catch {
    return { names, complete: false };
  }
}
