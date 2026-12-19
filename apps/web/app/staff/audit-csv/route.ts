import { headers } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";

import { apiBinaryRequest, ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";
import { filterOf, filterParams } from "@/lib/staff/audit-filter";
import { parseAudit, sampleAuditJson } from "@/lib/staff/ops";
import { mockRoleOf } from "@/lib/staff/source";

export const dynamic = "force-dynamic";
const MOST = 5_000_000;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** A spreadsheet cell that starts like a formula is defused (the API does the same). */
const cell = (v: string | number | boolean | null) => {
  const s = v === null ? "" : String(v);
  const safe = /^[=+\-@]/.test(s) ? `'${s}` : s;
  return /[",\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
};

/**
 * GET /staff/audit-csv?tenant=&staff=&action=&from=&to=&kind=: the staff log's filtered rows as a CSV, passed on from C1's `GET /v1/admin/audit.csv` (PR-11) with the person's own token held here; the API decides who may (the owner),
 * caps it at 5,000 rows and logs the export. Anyone else gets 404; an ended session goes to sign in again.
 */
export async function GET(request: NextRequest) {
  const mode = staffConsole();
  const nothing = new NextResponse(null, { status: 404 });
  if (mode === "off") return nothing;
  const sp = new URL(request.url).searchParams;
  const q: Record<string, string | string[]> = { action: sp.getAll("action") };
  for (const k of ["from", "to", "kind"]) {
    const v = sp.get(k);
    if (v !== null) q[k] = v;
  }
  const filter = filterOf(q);
  const tenant = sp.get("tenant");
  const staff = sp.get("staff");
  let user;
  try {
    user = await requireUser();
  } catch {
    return nothing;
  }
  const name = `staff-log${filter.from ? `-${filter.from}` : ""}${filter.to ? `-${filter.to}` : ""}.csv`;
  const send = (body: BodyInit) => new NextResponse(body, { status: 200, headers: { "Content-Type": "text/csv; charset=utf-8", "Content-Disposition": `attachment; filename="${name}"`, "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff" } });
  if (mode === "mock") {
    if (mockRoleOf((await headers()).get("x-sme-path")) !== "owner") return nothing;
    const rows = parseAudit(sampleAuditJson(new Date())).items;
    const lines = ["at,staff_name,action,tenant_id,scope,reason_code,reason_text,customer_visible", ...rows.map((r) => [r.at, r.staff, r.action, r.tenantId, r.scope, r.reasonCode, r.reasonText, r.customerVisible].map(cell).join(","))];
    return send(lines.join("\n"));
  }
  const params = new URLSearchParams([...(tenant && UUID.test(tenant) ? [["tenant_id", tenant] as [string, string]] : []), ...(staff && UUID.test(staff) ? [["staff_id", staff] as [string, string]] : []), ...filterParams(filter)]);
  try {
    const got = await apiBinaryRequest(`/v1/admin/audit.csv?${params.toString()}`, user.accessToken, MOST);
    if (!/^text\/csv(;|$)/.test(got.contentType)) return nothing;
    return send(got.bytes);
  } catch (error) {
    if (error instanceof ApiAuthError || (error instanceof ApiRequestError && error.status === 401)) return new NextResponse(null, { status: 303, headers: { Location: "/staff/signed-out" } });
    return nothing;
  }
}
