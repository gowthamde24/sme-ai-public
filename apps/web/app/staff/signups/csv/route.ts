import { headers } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";

import { apiBinaryRequest, ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";
import { periodOf, sampleSignupsJson } from "@/lib/staff/analysis";
import { mockRoleOf } from "@/lib/staff/source";

export const dynamic = "force-dynamic";
const MOST = 5_000_000;

/** A spreadsheet cell that starts like a formula is defused (the API does the same). */
const cell = (v: string | number | boolean | null) => {
  const s = v === null ? "" : String(v);
  const safe = /^[=+\-@]/.test(s) ? `'${s}` : s;
  return /[",\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
};

/**
 * GET /staff/signups/csv?period=7d|30d|90d: the period's sign-ups as a CSV (no phone number, no e-mail address), passed on from `GET /v1/admin/analysis/signups.csv` with the person's own token held here; the API decides who may
 * (the owner) and logs it. Anyone else gets 404; an ended session goes to sign in again.
 */
export async function GET(request: NextRequest) {
  const mode = staffConsole();
  const nothing = new NextResponse(null, { status: 404 });
  if (mode === "off") return nothing;
  const period = periodOf(new URL(request.url).searchParams.get("period"), new Date());
  let user;
  try {
    user = await requireUser();
  } catch {
    return nothing;
  }
  const name = `signups-${period.from}-${period.to}.csv`;
  const send = (body: BodyInit) => new NextResponse(body, { status: 200, headers: { "Content-Type": "text/csv; charset=utf-8", "Content-Disposition": `attachment; filename="${name}"`, "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff" } });
  if (mode === "mock") {
    if (mockRoleOf((await headers()).get("x-sme-path")) !== "owner") return nothing;
    const rows = sampleSignupsJson(period, true).items;
    const lines = ["created_at,name,business_type,city,language,source,ad_tick,reached,set_up", ...rows.map((r) => [r.created_at, r.name, r.business_type, r.city, r.language, r.source, r.ad_tick, r.reached, r.set_up].map(cell).join(","))];
    return send(lines.join("\n"));
  }
  try {
    const got = await apiBinaryRequest(`/v1/admin/analysis/signups.csv?${new URLSearchParams({ from: period.from, to: period.to }).toString()}`, user.accessToken, MOST);
    if (!/^text\/csv(;|$)/.test(got.contentType)) return nothing;
    return send(got.bytes);
  } catch (error) {
    if (error instanceof ApiAuthError || (error instanceof ApiRequestError && error.status === 401)) return new NextResponse(null, { status: 303, headers: { Location: "/staff/signed-out" } });
    return nothing;
  }
}
