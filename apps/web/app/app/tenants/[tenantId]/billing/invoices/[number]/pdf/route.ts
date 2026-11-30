import { NextResponse, type NextRequest } from "next/server";

import { BRAND_NAME } from "@/design/brand";
import { apiBinaryRequest, ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { creditsScreens } from "@/lib/screens/flag";

export const dynamic = "force-dynamic";
const NUMBER = /^[A-Z0-9-]{5,20}$/;

/**
 * GET /billing/invoices/[number]/pdf (Owner, Admin): the invoice as a PDF, passed on from the API (C1's docs/contracts/invoice-and-receipt.md) to a plain download link, with the person's own token held here.
 * When the PDF cannot be had (503 pdf_unavailable, or an API without it yet) the person goes back to the invoice page, which says so and still prints.
 */
export async function GET(request: NextRequest, { params }: { params: Promise<{ tenantId: string; number: string }> }) {
  const { tenantId, number } = await params;
  if (!creditsScreens() || !isCanonicalUuid(tenantId) || !NUMBER.test(number)) return new NextResponse(null, { status: 404 });
  let user;
  try {
    user = await requireUser();
  } catch {
    return new NextResponse(null, { status: 401 });
  }
  const page = `/app/tenants/${tenantId}/billing/invoices/${number}`;
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && role !== "admin") return new NextResponse(null, { status: 404 });
    const got = await apiBinaryRequest(`/v1/tenants/${tenantId}/billing/gst-invoices/${number}/pdf`, user.accessToken, 3_000_000);
    if (!/^application\/pdf(;|$)/.test(got.contentType)) throw new Error("not a pdf");
    return new NextResponse(got.bytes, { status: 200, headers: { "Content-Type": "application/pdf", "Content-Disposition": `attachment; filename="${BRAND_NAME}-${number}.pdf"`, "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff" } });
  } catch (error) {
    if (error instanceof ApiAuthError) return new NextResponse(null, { status: 401 });
    return new NextResponse(null, { status: 303, headers: { Location: `${page}?pdf=unavailable` } });
  }
}
