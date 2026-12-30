import { cookies, headers } from "next/headers";

import { ProblemView } from "@/components/v2/app/robust/ProblemView";
import { notFoundMain, notFoundRoot } from "@/components/v2/app/ui";
import { SiteRoot } from "@/components/v2/SiteRoot";
import { getLang } from "@/i18n/get-lang";
import { THEME_COOKIE, readTheme } from "@/i18n/preferences";
import { htmlLangFor } from "@/lib/site/html-lang";
import { websiteOnly } from "@/lib/site/mode";

/**
 * The one not-found page. A tenant page the caller may not see, a tenant that does not exist and a
 * malformed id all end up here, so the response never reveals which of them it was (its sentence is the same for both, and it says which account is signed in). Drawn in the app's look,
 * with the owl and one way out, in the person's language (the same friendly screen as the 403, 429 and 500 ones: job BW).
 */
export default async function NotFound() {
  const lang = await getLang();
  // the public website (stack19.com, SITE_MODE=website): the site's own 404, on the server, in the visitor's language (the address prefix first, then their saved language); the app's page below says "Back to your workspaces", which means nothing there
  if (websiteOnly()) {
    let path: string | null = null;
    try {
      path = (await headers()).get("x-sme-path");
    } catch {
      /* outside a request */
    }
    const fromPath = htmlLangFor(path);
    const jar = await cookies();
    const { SiteNotFound } = await import("@/components/v2/site/SiteNotFound"); // loaded only when a public-site 404 is drawn: a static import would put the site header and footer into the server graph of every route
    return <SiteNotFound lang={fromPath !== "en" ? fromPath : lang} theme={readTheme(jar.get(THEME_COOKIE)?.value)} />;
  }
  // job DH: loaded only when a 404 is really drawn. A static import here put the whole app dictionary (1.7 MB of server code) into the server graph of EVERY route, because Next includes the not-found page in each one, so a cold
  // render of /login or of a public page read and compiled it for nothing (measured in the job DH report).
  const { appDict } = await import("@/i18n/app");
  const dict = appDict(lang) as Record<string, string>;
  const labels = Object.fromEntries(Object.entries(dict).filter(([k]) => k.startsWith("notfound.") || k.startsWith("problem.")));
  // which account is signed in (app audit 22 Dec, item 52): a page of a shop this account cannot open and a page that does not exist still look the same, but a person with two accounts sees which one to switch from
  const { emailIfSignedIn } = await import("@/lib/auth/session");
  const email = await emailIfSignedIn();
  const note = email ? (dict["nfp.signed_in"] ?? "Signed in as {email}.").replace("{email}", email) : null;
  return (
    <SiteRoot lang={lang} className={notFoundRoot}>
      <ProblemView kind={404} labels={labels} className={notFoundMain} note={note} />
    </SiteRoot>
  );
}
