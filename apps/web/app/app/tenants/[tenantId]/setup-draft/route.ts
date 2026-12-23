import { NextResponse, type NextRequest } from "next/server";

import { fileAllowed, MAX_SETUP_FILE_BYTES } from "@/components/v2/app/setup/onego/logic";
import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { draftRefusalOf, draftSetup, type Refusal } from "@/lib/api/setup-draft";
import { requireUser } from "@/lib/auth/session";
import { LANGS } from "@/i18n/lang";

import { fromThisSite } from "../ask/ask-response";

export const dynamic = "force-dynamic";

const HEADERS = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" };
const refuse = (code: Refusal) => NextResponse.json({ ok: false, code }, { headers: HEADERS });

/**
 * POST /app/tenants/[tenantId]/setup-draft?ending=pdf&language=te: the photo or file of "talk once, confirm" as the request body, answered with the drafted answers (`{ok: true, data: draft}` or `{ok: false, code}`). Nothing is saved, kept or logged here.
 * A route and not a server action because an action takes at most 1 MB and the file may have 3 MB (the text goes through setup-draft-actions.ts). Only from this site, only for the Owner and an Admin; the browser checked the kind and the size
 * first, this checks again.
 */
export async function POST(request: NextRequest, { params }: { params: Promise<{ tenantId: string }> }) {
  const { tenantId } = await params;
  if (!isCanonicalUuid(tenantId) || !fromThisSite(request)) return new NextResponse(null, { status: 404, headers: HEADERS });
  let token: string;
  try {
    token = (await requireUser()).accessToken;
  } catch {
    return refuse("signed_out");
  }
  try {
    const { role } = await fetchTenant(token, tenantId);
    if (role !== "owner" && role !== "admin") return refuse("forbidden");
    const ending = request.nextUrl.searchParams.get("ending") ?? "";
    if (!fileAllowed(ending)) return refuse("file_type");
    if (Number(request.headers.get("content-length") ?? "0") > MAX_SETUP_FILE_BYTES) return refuse("file_too_large");
    const bytes = await request.arrayBuffer();
    if (bytes.byteLength === 0) return refuse("file_unreadable");
    if (bytes.byteLength > MAX_SETUP_FILE_BYTES) return refuse("file_too_large");
    const language = LANGS.find((l) => l === request.nextUrl.searchParams.get("language")) ?? "en";
    const draft = await draftSetup(token, tenantId, { kind: "file", filename: `file.${ending}`, contentBase64: Buffer.from(bytes).toString("base64"), language });
    return draft.answers.length > 0 ? NextResponse.json({ ok: true, data: draft }, { headers: HEADERS }) : refuse("nothing_found");
  } catch (error) {
    return refuse(error instanceof ApiAuthError ? "signed_out" : draftRefusalOf(error));
  }
}
