import { type NextRequest, NextResponse } from "next/server";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { finishMetaSignin } from "@/lib/api/meta-finish";
import { tokenIfSignedIn } from "@/lib/auth/session";
import { signinOf } from "@/lib/lead-desk/meta-signin";
import { metaConnectScreens } from "@/lib/screens/flag";

export const dynamic = "force-dynamic";

const HEADERS = { "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex" } as const;
/** After signing in (or the second step) the person lands in the app, which says to press Connect again. */
const AGAIN = encodeURIComponent("/app?meta=expired");

/** A redirect inside this site (a relative address: behind the host's proxy the request's own origin is not the public one). */
const go = (path: string): NextResponse => new NextResponse(null, { status: 303, headers: { ...HEADERS, Location: path } });

/**
 * GET /integrations/meta-leads/return (C1's docs/contracts/meta-lead-ads.md, change of 1 Dec 2026): Facebook sends the person's browser back here, and the sign-in is finished with THEIR OWN session, so a link started by
 * somebody else cannot take their Pages. `code` and `state` are passed on once and NOTHING of them is kept: not in a cookie, not in another address, not in a log. So a person who comes back signed out (or still owing the
 * second step) signs in and presses Connect again; the API leaves that sign-in unused and it runs out by itself. Exists only while META_CONNECT_SCREENS is on.
 */
export async function GET(request: NextRequest): Promise<NextResponse> {
  if (metaConnectScreens() !== "on") return new NextResponse(null, { status: 404, headers: HEADERS });
  const signin = signinOf((k) => request.nextUrl.searchParams.get(k));
  if (!signin) return go("/app?meta=expired");

  const token = await tokenIfSignedIn();
  if (!token) return go(`/login?next=${AGAIN}`);

  try {
    const done = await finishMetaSignin(token, signin);
    return go(done.tenantId ? `/app/tenants/${done.tenantId}/lead-sources?meta=${done.result}` : `/app?meta=${done.result}`);
  } catch (caught) {
    if (caught instanceof ApiAuthError) return go(`/login?next=${AGAIN}`);
    if (caught instanceof ApiRequestError && caught.code === "mfa_required") return go(`/auth/mfa?next=${AGAIN}`);
    console.error("meta sign-in return: the finish call failed:", caught instanceof ApiRequestError ? `${caught.status} ${caught.code}` : "not an API answer"); // never the code or the state
    return go("/app?meta=error");
  }
}
