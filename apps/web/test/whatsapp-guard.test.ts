// @vitest-environment node
/**
 * The WhatsApp number rule lives in ONE file, `lib/whatsapp/link.ts`, and only the two redirect routes (the quote's and the outbox message's, a closed list) may import it (docs/plans/open-in-whatsapp-plan.md, section 2): a page, a component, a server action or any other
 * module that imported it could put a phone number into page text, a prop or an action result. `lib/whatsapp/limit.ts` holds no number and may be imported by a page.
 */
import { readFileSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");
const SKIP = new Set(["node_modules", ".next", "coverage", "out", "build", ".git"]);
const SHARE = path.join("lib", "whatsapp", "share.ts");
const ROUTE = path.join("app", "app", "tenants", "[tenantId]", "quotes", "[quoteId]", "whatsapp", "route.ts");
/** The second redirect route (owner, 13 Nov 2026, job C10): an approved message of the Outbox. The closed list is these TWO routes; nothing else may import the number rule or the phone reader. */
const OUTBOX_ROUTE = path.join("app", "app", "tenants", "[tenantId]", "outbox", "[messageId]", "whatsapp", "route.ts");
const ROUTES = [OUTBOX_ROUTE, ROUTE].sort();

function walk(dir: string, out: string[] = []): string[] {
  for (const entry of readdirSync(dir)) {
    if (SKIP.has(entry)) continue;
    const full = path.join(dir, entry);
    if (statSync(full).isDirectory()) walk(full, out);
    else if (/\.(ts|tsx)$/.test(entry) && !/\.test\.tsx?$/.test(entry)) out.push(full);
  }
  return out;
}

const sources = walk(WEB_ROOT);
const read = (f: string) => readFileSync(f, "utf8");
const rel = (f: string) => path.relative(WEB_ROOT, f);
const IMPORTS_LINK = /from\s+["'](@\/lib\/whatsapp\/link|(\.{1,2}\/)+[\w./-]*whatsapp\/link|\.\/link)["']/;
const IMPORTS_PHONE = /from\s+["'](@\/lib\/api\/contact-phone|(\.{1,2}\/)+[\w./-]*api\/contact-phone|\.\/contact-phone)["']/;

describe("the WhatsApp number rule is imported by the two redirect routes only", () => {
  it("finds the files it polices", () => {
    expect(sources.some((f) => rel(f) === path.join("lib", "whatsapp", "link.ts"))).toBe(true);
    expect(sources.length).toBeGreaterThan(50);
  });

  it("no file but the two routes imports lib/whatsapp/link", () => {
    const importers = sources.filter((f) => rel(f) !== path.join("lib", "whatsapp", "link.ts") && IMPORTS_LINK.test(read(f))).map(rel);
    expect(importers.filter((f) => !ROUTES.includes(f))).toEqual([]);
  });

  it("the same holds for the one function that reads a contact's phone (lib/api/contact-phone.ts)", () => {
    expect(sources.some((f) => rel(f) === path.join("lib", "api", "contact-phone.ts"))).toBe(true);
    const importers = sources.filter((f) => rel(f) !== path.join("lib", "api", "contact-phone.ts") && IMPORTS_PHONE.test(read(f))).map(rel);
    expect(importers.sort()).toEqual(ROUTES);
  });

  it("the two redirect routes exist and are the importers of the number rule", () => {
    const importers = sources.filter((f) => rel(f) !== path.join("lib", "whatsapp", "link.ts") && IMPORTS_LINK.test(read(f))).map(rel);
    expect(importers.sort()).toEqual(ROUTES);
  });

  it("no 'use client' file imports it, and no 'use server' file does", () => {
    for (const f of sources) {
      const head = read(f).split("\n").slice(0, 5).join("\n");
      if (/^\s*["']use (client|server)["']/m.test(head)) expect(IMPORTS_LINK.test(read(f)) || IMPORTS_PHONE.test(read(f)), rel(f)).toBe(false);
    }
  });

  it("the number rule has no logging, no fetch and no way out except its return values", () => {
    const text = read(path.join(WEB_ROOT, "lib", "whatsapp", "link.ts"));
    const code = text.split("\n").filter((l) => !/^\s*(\/\/|\*|\/\*)/.test(l)).join("\n");
    expect(code).not.toMatch(/console\.|fetch\(|process\.env|throw |import .* from "@\/lib\/(api|auth|supabase)/);
  });

  it("the limit file holds no number logic", () => {
    const text = read(path.join(WEB_ROOT, "lib", "whatsapp", "limit.ts"));
    const code = text.split("\n").filter((l) => !/^\s*(\/\/|\*|\/\*)/.test(l)).join("\n");
    expect(code).not.toMatch(/wa\.me|whatsappDigits|INDIAN_MOBILE|phone/i);
  });
});

describe("the quote screen's WhatsApp controls hold no number and open nothing themselves", () => {
  // Job CM: the public site's own contact number (SITE_WHATSAPP, our number, not a customer's) has its own file; see the test below.
  const SITE_OWN = path.join("lib", "site", "whatsapp.ts");
  const actions = path.join("app", "app", "tenants", "[tenantId]", "enquiries", "whatsapp-actions.tsx");
  const code = (f: string) => read(path.join(WEB_ROOT, f)).split("\n").filter((l) => !/^\s*(\/\/|\*|\/\*)/.test(l)).join("\n");

  it("every href is an internal path built from the validated ids", () => {
    const hrefs = [...code(actions).matchAll(/href=(\{(?:[^{}]|\$\{[^{}]*\})*\}|"[^"]*")/g)].map((m) => m[1]);
    expect(hrefs.length).toBeGreaterThanOrEqual(3);
    for (const h of hrefs) expect(h, h).toMatch(/^\{(route|`\$\{route\}\?chat=1`|`\/app\/tenants\/\$\{tenantId\}\/contacts\/\$\{view\.consentContactId\}\/consent`)\}$/);
  });

  it("an anchor that opens a new tab says noopener noreferrer", () => {
    const text = code(actions);
    expect((text.match(/target="_blank"/g) ?? []).length).toBeGreaterThanOrEqual(2);
    expect((text.match(/rel="noopener noreferrer"/g) ?? []).length).toBe((text.match(/target="_blank"/g) ?? []).length);
  });

  // the one tel: link of the app: "Call from your phone" on a business the Lead Finder found (owner decision, Lead Finder v1.0, 18 Nov 2026: the person calls from their own dialer, nothing is dialled by us)
  const PROSPECT_PHONE = path.join("components", "v2", "app", "prospects", "ProspectContact.tsx");
  // the second tel: link: the number of a caller who asked to be called back (owner approved the caller-number fix, 1 Dec 2026; C1's caller-number.md). Built in ONE file from a number that passed its own check; the screens import `telHref`.
  const CALL_BACK_PHONE = path.join("lib", "calls", "call-back.ts");
  // the third tel: link: "Dial this code" on Phone numbers (owner, 23 Dec 2026): the call-forwarding code of the shop's own phone company, with the shop's own Stack19 number in it; the person presses call in their own dialler.
  const FORWARD_CODE = path.join("lib", "phone-picker", "dial.ts");
  // the one window.open( that is not about a number: the new TAB for a tool's own sign-in page (Connect with Zoho, Salesforce, HubSpot, Pipedrive, Google Calendar; owner, 5 Dec 2026: the same-tab move lost his place when the provider asked for a code). It opens a BLANK tab inside the click and sends it to the provider's own https page; no address of ours or of a customer is in it.
  const SIGN_IN_TAB = path.join("components", "v2", "app", "connect", "sign-in-tab.ts");
  it("no source file but the number rule contains a wa.me address, and none opens a window, prefetches the route or links to a tel: address", () => {
    const offenders: string[] = [];
    for (const f of sources) {
      if (rel(f) === path.join("lib", "whatsapp", "link.ts") || rel(f) === SHARE || rel(f) === SITE_OWN || rel(f) === PROSPECT_PHONE || rel(f) === CALL_BACK_PHONE || rel(f) === FORWARD_CODE || rel(f) === SIGN_IN_TAB) continue;
      const text = read(f).split("\n").filter((l) => !/^\s*(\/\/|\*|\/\*)/.test(l)).join("\n");
      if (/wa\.me|["'`]tel:|window\.open\(|api\.whatsapp\.com/.test(text)) offenders.push(rel(f));
    }
    expect(offenders).toEqual([]);
  });

  it("the one other wa.me address is the share link with NO recipient (lib/whatsapp/share.ts): it holds no number, no phone logic and no way out", () => {
    const text = read(path.join(WEB_ROOT, SHARE)).split("\n").filter((l) => !/^\s*(\/\/|\*|\/\*)/.test(l)).join("\n");
    expect(text).toContain('"https://wa.me/?text="');
    expect(text).not.toMatch(/wa\.me\/\+?\d|phone|whatsappDigits|INDIAN_MOBILE|console\.|fetch\(|process\.env|window\./i);
    expect(sources.filter((f) => /@\/lib\/whatsapp\/share|whatsapp\/share["']/.test(read(f))).map(rel)).toEqual([path.join("components", "v2", "app", "team", "team-model.ts")]);
  });

  it("the public site's number file is our own public number, set once in it (SITE_WHATSAPP): no phone logic of a customer, no window, no network, and only server code imports it", () => {
    const text = read(path.join(WEB_ROOT, SITE_OWN)).split("\n").filter((l) => !/^\s*(\/\/|\*|\/\*)/.test(l)).join("\n");
    expect(text).toContain("export const SITE_WHATSAPP");
    expect(text).not.toContain("process.env");
    expect(text).not.toMatch(/window\.|fetch\(|console\.|api\.whatsapp\.com|window\.open|["'`]tel:/);
    const users = sources.filter((f) => /lib\/site\/whatsapp["']|from "\.\/whatsapp"/.test(read(f)) && rel(f) !== SITE_OWN).map(rel).sort();
    expect(users.length).toBeGreaterThan(0);
    for (const u of users) expect(read(path.join(WEB_ROOT, u)), u).not.toMatch(/^\s*["']use client["']/);
  });

  it("the controls are a plain anchor, never a prefetching Link, for the redirect route", () => {
    const text = code(actions);
    expect(text).not.toMatch(/<Link[^>]*\bhref=\{route/);
  });
});

describe("'I sent it on WhatsApp' takes the quote and fixes the direction and the channel", () => {
  const action = path.join("app", "app", "tenants", "[tenantId]", "enquiries", "sent-on-whatsapp-actions.ts");
  const text = () => read(path.join(WEB_ROOT, action)).split("\n").filter((l) => !/^\s*(\/\/|\*|\/\*)/.test(l)).join("\n");

  it("reads only the touch id from the form: never a lead, a channel, a direction or a time", () => {
    const names = [...text().matchAll(/formData\.get\(\s*["']([^"']+)["']/g)].map((m) => m[1]);
    expect(names).toEqual(["touch_id"]);
  });

  it("records with the literal direction 'out' and the literal channel 'whatsapp', for the lead read from the quote", () => {
    expect(text()).toMatch(/recordTouch\(user\.accessToken, tenantId, leadId, \{ id, direction: "out", channel: "whatsapp" \}\)/);
    expect(text()).toMatch(/leadId = quote\.lead_id/);
  });

  it("never reads a phone number or imports the number rule", () => {
    expect(text()).not.toMatch(/contact-phone|whatsapp\/link|\bphone\b/i);
  });

  it("the shared refusal wording is a plain module that both actions import", () => {
    const shared = path.join("app", "app", "tenants", "[tenantId]", "followups", "sent-refusal.ts");
    expect(/^\s*["']use server["']/.test(read(path.join(WEB_ROOT, shared)))).toBe(false);
    const g = path.join("app", "app", "tenants", "[tenantId]", "leads", "[leadId]", "sent-message-actions.ts");
    for (const f of [g, action]) expect(read(path.join(WEB_ROOT, f))).toMatch(/from "\.\.\/(\.\.\/followups|followups)\/sent-refusal"/);
  });
});
