import { cookies } from "next/headers";
import { type NextRequest } from "next/server";

import { appT } from "@/i18n/app";
import type { Lang } from "@/i18n/lang";
import { LANG_COOKIE, readLang } from "@/i18n/preferences";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { fetchTenantKept } from "@/lib/api/tenant-kept";
import { unavailable } from "@/lib/api/unavailable";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";

import { fromThisSite } from "../ask/ask-response";
import { readNotices } from "./notifications-data";

export const dynamic = "force-dynamic";

/** The `sme_lang` cookie, allow-listed; English when there is none or outside a request (cookies() throws there). Never throws. */
async function personLang(): Promise<Lang> {
  try {
    return readLang((await cookies()).get(LANG_COOKIE)?.value);
  } catch {
    return "en";
  }
}

const NO_STORE = { "Cache-Control": "no-store", "Content-Type": "application/json; charset=utf-8" } as const;

/**
 * GET /app/tenants/[tenantId]/notifications (job BU): the bell asks here, about once a minute while the tab is in front. The answer is {items: [{id, code, who, at, href}]} made from reads the app already does with
 * the person's OWN token (which the browser never holds): see notifications-data.ts. Same-site requests only, never cached, and a rejected session is a plain 401 (a fetch cannot follow a sign-in redirect).
 * Nothing is written, and nothing from a customer's message travels: a name, a closed code, a time and a path inside this workspace.
 */
export async function GET(request: NextRequest, { params }: { params: Promise<{ tenantId: string }> }) {
  const { tenantId } = await params;
  if (!isCanonicalUuid(tenantId)) return new Response("Not found", { status: 404, headers: { "Cache-Control": "no-store" } });
  if (!fromThisSite(request)) return new Response("Forbidden", { status: 403, headers: { "Cache-Control": "no-store" } });
  let user;
  try {
    user = await requireUser();
  } catch {
    return new Response("Unauthorized", { status: 401, headers: { "Cache-Control": "no-store" } });
  }
  try {
    const tenant = await fetchTenantKept(user.accessToken, tenantId);
    // the person's language from the cookie alone (this route is asked about once a minute: no assistant-name read); outside a request, English
    const lang = await personLang();
    const items = await readNotices(user.accessToken, tenantId, tenant.role, Date.now(), appT(lang)("today.fromtest"));
    return new Response(JSON.stringify({ items }), { status: 200, headers: NO_STORE });
  } catch (error) {
    if (error instanceof ApiAuthError) return new Response("Unauthorized", { status: 401, headers: { "Cache-Control": "no-store" } });
    if (error instanceof ApiRequestError && error.status === 404) return new Response("Not found", { status: 404, headers: { "Cache-Control": "no-store" } });
    return unavailable(error);
  }
}
