"use server";

import { headers } from "next/headers";
import { redirect } from "next/navigation";

import { afterQuery, rememberAfter } from "@/lib/auth/after-sign-in";
import { SITE_URL } from "@/lib/seo/site";
import { hostOf, isOpsHost, opsHost, opsOrigin } from "@/lib/staff/ops-host";
import { providerIsOn } from "@/lib/supabase/authorize-probe";
import { createSupabaseServerClient } from "@/lib/supabase/server";

/**
 * "Continue with Google" on the SIGN-IN page: it signs in people who already have an account, nothing else. It needs no sign-up to be open and it makes nobody: whether an unknown Google address may create an account is
 * the Auth server's setting ("Allow new users to sign up"), and while that is off the Auth server refuses it and the return (`/auth/callback`) says so with one closed word. No kind of business is remembered here (that is
 * step 2 of the sign-up, `app/signup/oauth-actions.ts`). The address of the provider is asked once without being followed (a provider that is off answers with a refusal) so the person never lands on a JSON page.
 */
export async function signInWithGoogle(formData?: FormData): Promise<void> {
  const next = formData?.get("next"); // only the closed list of lib/auth/after-sign-in.ts counts
  await rememberAfter(next);
  const refused = `/login?notice=provider${afterQuery(next) ? `&${afterQuery(next)}` : ""}`;
  const supabase = await createSupabaseServerClient();
  const { data, error } = await supabase.auth.signInWithOAuth({ provider: "google", options: { redirectTo: `${(opsHost() && isOpsHost(hostOf(await headers())) && opsOrigin()) || SITE_URL}/auth/callback`, skipBrowserRedirect: true } }); // on the staff console's own host (OPS_HOST) the way back is that host
  if (error || !data?.url) redirect(refused);
  if (!(await providerIsOn(data.url))) redirect(refused);
  redirect(data.url);
}
