import { developerDocs, industryPages } from "@/lib/screens/flag";

import { industryBySlug, isDevGuideSlug, isTranslatedIndustryLang } from "./industries";
import { isServed } from "./mode";
import { resolveSite } from "./routes";

/**
 * Is this an address the public website has no page for? (website audit, 7 Dec 2026). A catch-all route that says "not found" from inside the page sends an empty error shell and leaves the browser's script to draw
 * the words; an address that matches NO route is drawn in full on the server. So in website mode the proxy sends such an address to one that matches nothing, with status 404. It judges the same way the routes do.
 */
export const NOWHERE = "/no-such-page/at/this/address"; // four segments: more than any catch-all takes

/** First segments with a route or a public folder of their own: never judged here (missing.test.ts holds this list to app/ and public/). */
export const OWN_FIRST: readonly string[] = ["acceptable-use", "app", "audio", "auth", "brand", "connect", "data-deletion", "developer-api", "developers", "docs", "icons", "integrations", "job-samples", "landing", "listen", "login", "marks", "offline", "og", "opening-soon", "privacy", "questions", "refund-policy", "samples", "setup", "signup", "staff", "terms", "_next"];

export function isMissingPage(pathname: string): boolean {
  const segments = pathname.split("/").filter(Boolean);
  if (segments.length === 0 || segments.some((s) => s.includes("."))) return false; // the home page, and files (robots.txt, the manifest, pictures)
  const [first, second] = segments;
  if (first === "for") return !(segments.length === 2 && industryPages() && (industryBySlug(second) !== null || isDevGuideSlug(second)));
  if (second === "for" && isTranslatedIndustryLang(first)) return !(segments.length === 3 && industryPages() && (industryBySlug(segments[2]) !== null || isDevGuideSlug(segments[2])));
  // the developer reference and /docs (which leads to it) follow their switch, judged before the list below so that "off" is a real 404 drawn on the server
  if (first === "developers" || first === "docs") return !(segments.length === 1 && developerDocs());
  if (second === "developers" && isTranslatedIndustryLang(first)) return !(segments.length === 2 && developerDocs());
  if (OWN_FIRST.includes(first)) return false;
  const hit = resolveSite(segments);
  return !hit || !isServed(hit.target, "website");
}
