import { headers } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";

import { apiBinaryRequest, ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";
import { readPeriod } from "@/lib/staff/invoice-periods";
import { mockRoleOf } from "@/lib/staff/source";
import { registerJson } from "@/lib/staff/invoice-fixtures";

export const dynamic = "force-dynamic";
const MOST = 30_000_000;

/**
 * GET /staff/invoices/download?file=csv|zip&period=...: the period's CSV, or the ZIP with the PDFs, passed on from the staff API with the person's own token held here (the API decides who may: owner and finance).
 * Anyone the API does not know as staff gets 404. A period too large for a ZIP, or PDFs that cannot be made, go back to the page, which says so.
 */
export async function GET(request: NextRequest) {
  const mode = staffConsole();
  const nothing = new NextResponse(null, { status: 404 });
  const params = Object.fromEntries(new URL(request.url).searchParams);
  const file = params.file;
  if (mode === "off" || (file !== "csv" && file !== "zip")) return nothing;
  const period = readPeriod(params, new Date());
  const back = (why: string) => new NextResponse(null, { status: 303, headers: { Location: `/staff/invoices?${new URLSearchParams({ ...period.query, download: why }).toString()}` } });
  let user;
  try {
    user = await requireUser();
  } catch {
    return nothing;
  }
  const name = `invoices-${period.from}-${period.to}.${file}`;
  const send = (body: BodyInit, type: string) => new NextResponse(body, { status: 200, headers: { "Content-Type": type, "Content-Disposition": `attachment; filename="${name}"`, "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff", "X-Robots-Tag": "noindex" } });
  if (mode === "mock") {
    if (mockRoleOf((await headers()).get("x-sme-path")) === "support") return nothing;
    const rows = registerJson({ from: period.from, to: period.to, kind: null, q: "" }).items;
    return file === "csv" ? send(["number,total_paise", ...rows.map((r) => `${r.number},${r.total_paise}`)].join("\n"), "text/csv; charset=utf-8") : back("pdf");
  }
  try {
    const got = await apiBinaryRequest(`/v1/admin/money/invoices.${file}?${new URLSearchParams({ from: period.from, to: period.to }).toString()}`, user.accessToken, MOST);
    if (!(file === "csv" ? /^text\/csv(;|$)/ : /^application\/zip(;|$)/).test(got.contentType)) return back("failed");
    return send(got.bytes, got.contentType);
  } catch (error) {
    if (error instanceof ApiAuthError) return new NextResponse(null, { status: 303, headers: { Location: "/staff/signed-out" } });
    if (error instanceof ApiRequestError && error.status === 403) return nothing;
    return back(error instanceof ApiRequestError && error.code === "too_many_invoices" ? "too_many" : error instanceof ApiRequestError && error.code === "pdf_unavailable" ? "pdf" : "failed");
  }
}
