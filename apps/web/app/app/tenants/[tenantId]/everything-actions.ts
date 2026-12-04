"use server";

import { redirect } from "next/navigation";

import type { Entry, Kind } from "@/lib/everything/model";
import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { isCursor, readOlder, type Cursors } from "@/lib/everything/source";
import { appV4 } from "@/lib/screens/flag";

/**
 * "Everything it did": Show older (the next page of each kind, from the API's own cursors). A read (Owner and Admin): nothing is written. The cursors come from the browser and are only passed on when they are short plain
 * strings; anything else is dropped. A signed-out person goes to the sign-in page.
 */
export type OlderResult = { ok: true; entries: Entry[]; cursors: Cursors; missing: Kind[] } | { ok: false; error: "forbidden" | "not_available" | "down" };
const KINDS: readonly Kind[] = ["calls", "messages", "changes"];

export async function olderEverythingAction(tenantId: string, cursors: unknown): Promise<OlderResult> {
  if (!appV4() || !isCanonicalUuid(tenantId)) return { ok: false, error: "not_available" };
  const clean: Cursors = {};
  if (typeof cursors === "object" && cursors !== null && !Array.isArray(cursors)) {
    for (const k of KINDS) {
      const v = (cursors as Record<string, unknown>)[k];
      if (isCursor(v)) clean[k] = v;
    }
  }
  const user = await requireUser();
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && role !== "admin") return { ok: false, error: "forbidden" };
    if (Object.keys(clean).length === 0) return { ok: true, entries: [], cursors: {}, missing: [] };
    return { ok: true, ...(await readOlder({ token: user.accessToken, tenantId }, clean)) };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: "down" };
  }
}
