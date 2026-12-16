import { NextResponse, type NextRequest } from "next/server";

import { apiBinaryRequest, ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { browserVoice, voiceStyleScreens } from "@/lib/screens/flag";

export const dynamic = "force-dynamic";
const NAME = /^[a-z0-9_]{1,40}$/;

/** GET /app/tenants/[tenantId]/background-bed?name=<loop>: one of the API's background loops, for a practice call in the browser (the same sound the phone call gets). Owner and Admin, as the practice call is. */
export async function GET(request: NextRequest, { params }: { params: Promise<{ tenantId: string }> }) {
  const { tenantId } = await params;
  const name = request.nextUrl.searchParams.get("name") ?? "";
  if ((!browserVoice() && voiceStyleScreens() !== "on") || !isCanonicalUuid(tenantId) || !NAME.test(name)) return new NextResponse(null, { status: 404 });
  let user;
  try {
    user = await requireUser();
  } catch {
    return new NextResponse(null, { status: 401 });
  }
  try {
    const tenant = await fetchTenant(user.accessToken, tenantId);
    if (tenant.role !== "owner" && tenant.role !== "admin") return new NextResponse(null, { status: 404 });
    const got = await apiBinaryRequest(`/v1/background-samples/${name}.mp3`, user.accessToken, 3_000_000);
    if (!/^audio\/(mpeg|wav|x-wav|ogg|mp4|webm)(;|$)/.test(got.contentType)) return new NextResponse(null, { status: 404 });
    return new NextResponse(got.bytes, { status: 200, headers: { "Content-Type": got.contentType.split(";")[0], "Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff" } });
  } catch (error) {
    return new NextResponse(null, { status: error instanceof ApiAuthError ? 401 : error instanceof ApiRequestError && error.status === 429 ? 429 : 404 });
  }
}
