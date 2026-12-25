import { NextResponse, type NextRequest } from "next/server";

import { AFTER_COOKIE, afterSignIn } from "@/lib/auth/after-sign-in";
import { SITE_URL } from "@/lib/seo/site";
import { hostOf, isOpsHost, opsOrigin } from "@/lib/staff/ops-host";
import { createSupabaseServerClient } from "@/lib/supabase/server";

/**
 * Where Google or Facebook sends the browser back to (job CL, PKCE flow): swaps the one-time `code` for a session, then goes to /app (which sends a new account to the first-login setup). The destination is NEVER taken from
 * the address: it is /app, or, for an invited person, the page of the invitation code (this browser's own cookie, compared with a closed list: lib/auth/after-sign-in.ts), so this cannot be turned into an open redirect. A refusal by the person at the provider, a missing, reused or expired code all end the same way: back to the sign-in page with one closed
 * word. Nothing from the address is echoed. Every address is built from the PUBLIC site address (NEXT_PUBLIC_SITE_URL), never from `request.url`: behind Cloud Run that is the container's own address (found by the staging run:
 * `https://0.0.0.0:8080/login`), which sent the browser to a dead page after Google. One refusal has its own closed word: while the Auth server's sign-up is off, a Google address without an account is refused by the Auth server (`error_code=signup_disabled`), and the
 * sign-in page says so plainly instead of "try again".
 */
export async function GET(request: NextRequest) {
  const code = request.nextUrl.searchParams.get("code");
  const noAccount = request.nextUrl.searchParams.get("error_code") === "signup_disabled";
  // on the staff console's own host (OPS_HOST) the person stays on that host and lands on the console; the address is still never taken from the request
  const ops = isOpsHost(hostOf(request.headers)) ? opsOrigin() : null;
  const base = ops ?? SITE_URL;
  const failed = NextResponse.redirect(new URL(`/login?notice=${noAccount ? "nosignup" : "provider"}`, base));
  if (!code || code.length > 512) return failed;
  const supabase = await createSupabaseServerClient();
  const { error } = await supabase.auth.exchangeCodeForSession(code);
  if (error) return failed;
  const after = ops ? null : afterSignIn(request.cookies.get(AFTER_COOKIE)?.value);
  const done = NextResponse.redirect(new URL(ops ? "/staff" : (after ?? "/app"), base));
  if (after) done.cookies.delete(AFTER_COOKIE);
  return done;
}
