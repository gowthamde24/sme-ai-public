"use server";

import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { cleanQuery, SEARCH_DIRECTION, SEARCH_WHO, searchCalls, type SearchDirection, type SearchPage, type SearchWho } from "@/lib/api/call-search";
import { requireUser } from "@/lib/auth/session";
import { callSearchScreens } from "@/lib/screens/flag";

/**
 * Search inside calls (Owner and Admin; C1's POST /calls/search). The words go in this action's body and nowhere else: not an address, not a log line, not a cookie. A read, so every failure may say "nothing was changed". A closed answer: ok,
 * `short` / `long` (the words are not asked), `forbidden`, `down` (the search is not there or not working: 404 while the API's switch is off, 503), or `net` (the line failed).
 */
export type SearchResult = { ok: true; page: SearchPage } | { ok: false; error: "short" | "long" | "forbidden" | "down" | "net" };

export async function searchCallsAction(tenantId: string, input: { q: unknown; who: unknown; direction: unknown; offset: unknown }): Promise<SearchResult> {
  if (!callSearchScreens() || !isCanonicalUuid(tenantId)) return { ok: false, error: "down" };
  const q = cleanQuery(input.q);
  if (!q.ok) return q;
  const who: SearchWho = (SEARCH_WHO as readonly unknown[]).includes(input.who) ? (input.who as SearchWho) : "any";
  const direction: SearchDirection = (SEARCH_DIRECTION as readonly unknown[]).includes(input.direction) ? (input.direction as SearchDirection) : "any";
  const offset = typeof input.offset === "number" && Number.isInteger(input.offset) && input.offset >= 0 && input.offset <= 500 ? input.offset : 0;
  const user = await requireUser();
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && role !== "admin") return { ok: false, error: "forbidden" };
    return { ok: true, page: await searchCalls(user.accessToken, tenantId, { q: q.q, who, direction, offset }) };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 422) return { ok: false, error: "long" };
      if (error.status === 404 || error.status === 503) return { ok: false, error: "down" };
    }
    return { ok: false, error: "net" };
  }
}
