import { NextResponse, type NextRequest } from "next/server";

import { getCallLines } from "@/lib/api/call-lines";
import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { designV6 } from "@/lib/screens/flag";

export const dynamic = "force-dynamic";

/**
 * GET /app/tenants/[tenantId]/calls/[callId]/lines?after=n: the live panel's cheap read (C1's `GET /calls/{id}/lines`, answered from memory while the call is live). A plain route, not a server action: a server action makes
 * Next draw the whole page again, and this is asked every 2 seconds. ONE API read (the API itself refuses Sales with 403 and another workspace's call with 404, so there is no second read to check the role). Nothing is
 * stored; the answer is the API's, cut to what the panel draws.
 */
export async function GET(request: NextRequest, { params }: { params: Promise<{ tenantId: string; callId: string }> }) {
  const { tenantId, callId } = await params;
  const headers = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" };
  if (!designV6() || !isCanonicalUuid(tenantId) || !isCanonicalUuid(callId)) return new NextResponse(null, { status: 404, headers });
  const raw = request.nextUrl.searchParams.get("after");
  const after = raw === null || raw === "" ? 0 : Number(raw);
  if (!Number.isInteger(after) || after < 0 || after > 2000) return new NextResponse(null, { status: 400, headers });
  let user;
  try {
    user = await requireUser();
  } catch {
    return new NextResponse(null, { status: 401, headers });
  }
  try {
    const a = await getCallLines(user.accessToken, tenantId, callId, after);
    return NextResponse.json(
      { live: a.live, state: a.state, ended: a.ended, can_whisper: a.canWhisper, source: a.source, lines: a.lines.map((x) => ({ i: x.i, who: x.line.who, text: x.line.text, text_en: x.line.textEn })), next: a.next }, // the API's own names, so the browser reads it with the same parser
      { headers },
    );
  } catch (error) {
    if (error instanceof ApiAuthError) return new NextResponse(null, { status: 401, headers });
    if (error instanceof ApiRequestError && (error.status === 403 || error.status === 404 || error.status === 405)) return new NextResponse(null, { status: error.status === 405 ? 404 : error.status, headers });
    return new NextResponse(null, { status: 502, headers });
  }
}
