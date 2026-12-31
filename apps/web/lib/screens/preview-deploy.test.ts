import fs from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

const DEPLOY = path.resolve(__dirname, "../../../../deploy");
const flags = (file: string): Record<string, string> =>
  Object.fromEntries(
    fs
      .readFileSync(path.join(DEPLOY, file), "utf8")
      .split("\n")
      .filter((l) => /^[A-Z0-9_]+=/.test(l))
      .map((l) => [l.slice(0, l.indexOf("=")), l.slice(l.indexOf("=") + 1)]),
  );

describe("PREVIEW_JOBS in the deploy files", () => {
  it("is on for staging and absent from production (the production build ignores the preview cookie)", () => {
    expect(flags("staging-web-flags.env").PREVIEW_JOBS).toBe("1");
    expect(Object.keys(flags("production-web-flags.env"))).not.toContain("PREVIEW_JOBS");
    expect(fs.readFileSync(path.join(DEPLOY, "production-web-flags.env"), "utf8").replace(/^#.*$/gm, "")).not.toMatch(/PREVIEW_JOBS/);
  });
});

describe("the production web flags (owner, 25 Nov 2026: Customer Zero sees the real app, never a test version)", () => {
  const prod = flags("production-web-flags.env");
  const staging = flags("staging-web-flags.env");
  it("every value is the real API (`1`): no `mock`, no list of workspace ids, no `0` (but the translations switch, which is 0)", () => {
    // the one value that is not `1`: the PUBLIC Cloudflare Turnstile site key of the check box (release 2; the API's matching secret is in Secret Manager, never here)
    for (const [k, v] of Object.entries(prod)) if (k === "TURNSTILE_SITE_KEY") expect(v, k).toMatch(/^0x4[A-Za-z0-9_-]{15,40}$/); else if (k === "REVIEWED_TRANSLATIONS_ONLY") expect(v, "owner, 9 Dec 2026: every translated line is shown; 0 (not removed: a deploy only updates settings)").toBe("0"); else if (k === "EARLY_ACCESS") expect(v, "Release 2 (15 Dec 2026): pay per use is open; 0, not removed").toBe("0"); else if (k === "CASHFREE_CHECKOUT") expect(v, "Release 2: only the LIVE checkout in production, never sandbox").toBe("production"); else if (k === "AUTH_CAPTCHA") expect(v, "the code switches the boxes on only with `on` (lib/security/auth-captcha.ts; owner OK 15 Dec 2026)").toBe("on"); else if (k === "OPS_HOST") expect(v, "the staff console's own address (1b, 15 Dec 2026)").toBe("ops.stack19.com"); else if (k === "SCHOOL_MESSAGES_SCREENS") expect(v, "31 Dec 2026: the real API, only for businesses it marks as demo; never `1` before real school sending is released").toBe("demo"); else expect(v, k).toBe("1");
    expect(JSON.stringify(prod)).not.toMatch(/mock|[0-9a-f]{8}-[0-9a-f]{4}-/);
  });
  it("has the Automatic replies page on in production: the owner typed WEB-WALK-28DEC (28 Dec 2026) for AUTO_REPLY_SCREENS=1, and a later deploy from this file must not take it away again", () => {
    expect(prod.AUTO_REPLY_SCREENS).toBe("1");
  });
  it("has the price page and the categories on (PRICE_SAVE_SCREENS, CATEGORY_SCREENS: only with the owner's own typed line; staging is deliberately left alone until the Meta review is over)", () => {
    for (const k of ["PRICE_SAVE_SCREENS", "CATEGORY_SCREENS"]) expect(prod[k], k).toBe("1");
  });
  it("never has a staging-only, demo, test-call, staff, offer or draft-legal flag", () => {
    for (const k of ["PREVIEW_JOBS", "DEMO_CALL", "GUIDED_DEMO", "TEST_CALL_TONE", "OFFER_SCREENS", "LEGAL_DRAFT_PAGES", "ASSISTANT_WORK_TENANTS", "WAITLIST", "SAMPLE_CALLS", "VOICE_GALLERY", "INSTAGRAM_DM_SCREENS", "TALK_FORM", "RAZORPAY_CHECKOUT", "BILLING_V2", "SWEEP_SCREENS", "OWNER_TALK_PREFS", "SETUP_FLOW_SCREENS", "WA_PROVIDER_SCREENS", "SIGNUP_BOUNCES_SCREENS", "GOOGLE_CALENDAR_SCREENS", "ASSISTANT_STYLE_SCREENS"]) expect(Object.keys(prod), k).not.toContain(k);
  });
  it("has the staff console (1b, 15 Dec 2026) only with the real API and only on its own address: STAFF_CONSOLE=1 (never `mock`) always together with OPS_HOST=ops.stack19.com, so /staff on app.stack19.com stays a plain 404", () => {
    if ("STAFF_CONSOLE" in prod || "OPS_HOST" in prod) {
      expect(prod.STAFF_CONSOLE, "the real /v1/admin API, never the sample").toBe("1");
      expect(prod.OPS_HOST, "without OPS_HOST the console would answer on app.stack19.com").toBe("ops.stack19.com");
    }
  });
  it("may have the 'Do it' bar for every workspace (ASSISTANT_WORK_SCREENS=1, owner, 29 Nov 2026) but never a list of workspaces for it, and the Tell and industry-page flags, when set, are the real thing (`1`, never `mock`) and exist on staging too", () => {
    expect(prod.ASSISTANT_WORK_TENANTS, "no list of workspace ids in production: unset means every workspace").toBeUndefined();
    for (const k of ["ASSISTANT_WORK_SCREENS", "TELL_SCREENS", "INDUSTRY_PAGES"]) if (k in prod) { expect(prod[k], k).toBe("1"); expect(staging, k).toHaveProperty(k); }
  });
  it("release 7 (5 Dec 2026, owner): the Usage page and the one-microphone-everywhere dictation are on in production with the real API (`1`), both are on staging; the call search stay OFF (not set)", () => {
    expect(prod.USAGE_SCREENS, "Usage: owner and admin; no money under free early access").toBe("1");
    expect(prod.DICTATION_EVERYWHERE, "dictation follows the focus; it needs BROWSER_VOICE (already set) and the API's speech route, like every mic that is live").toBe("1");
    expect(prod.BROWSER_VOICE, "dictation is part of browser voice: without it the mic would not be drawn").toBe("1");
    for (const k of ["USAGE_SCREENS", "DICTATION_EVERYWHERE"]) expect(staging, `${k} must be on staging first`).toHaveProperty(k);
    expect(prod, "CALL_SEARCH_SCREENS stays off in production").not.toHaveProperty("CALL_SEARCH_SCREENS");
  });
  it("release 8 switch-on (8 Dec 2026, owner: the live app like staging): developer TEST keys, the Connectors page and sending results are on with the real API; Google Calendar stays off", () => {
    for (const k of ["DEVELOPER_KEYS_SCREENS", "CONNECT_V2_SCREENS", "CRM_PUSH_SCREENS"]) { expect(prod[k], k).toBe("1"); expect(staging, `${k} must be on staging first`).toHaveProperty(k); }
    expect(prod, "its own step").not.toHaveProperty("GOOGLE_CALENDAR_SCREENS");
  });
  it("has TEST_CALL_SCREENS (29 Nov 2026): outbound calling is on in production in sandbox mode, so the owner's \"Place a test call\" is the way to ring the sandbox list; the web sends only an id from the API's list and the API's gate refuses any number off that list", () => {
    expect(prod.TEST_CALL_SCREENS).toBe("1");
    expect(prod, "the Tone choice waits for its own decision").not.toHaveProperty("TEST_CALL_TONE");
  });
  it("is free early access with the new look, and every flag it sets is also set on staging (staging stays the reference)", () => {
    expect(prod.EARLY_ACCESS, "Release 2 (15 Dec 2026): free early access ended, pay per use").toBe("0");
    for (const k of ["CREDITS_SCREENS", "BALANCE_SCREENS"]) expect(prod[k], k).toBe("1");
    for (const k of ["DESIGN_V6", "APP_V4", "TODAY_V5", "JOBS", "PHONE_NUMBER_SCREENS"]) expect(prod[k], k).toBe("1");
    // PRICE_SAVE_SCREENS and CATEGORY_SCREENS (29 Dec 2026, planner): production only for now, staging stays untouched until the Meta review is over. SITE_REPLY_PRICE (30 Dec 2026) for the same reason. SCHOOL_MESSAGES_SCREENS (31 Dec 2026): demo businesses in production only. Delete these names from this list when staging gets them.
    for (const k of Object.keys(prod)) if (!["EARLY_ACCESS", "REVIEWED_TRANSLATIONS_ONLY", "PRICE_SAVE_SCREENS", "CATEGORY_SCREENS", "SITE_REPLY_PRICE", "SCHOOL_MESSAGES_SCREENS"].includes(k)) expect(staging, k).toHaveProperty(k);
  });
});

describe("the declared snapshot of the production web service (deploy/settings/production/web.env)", () => {
  it("has every flag of production-web-flags.env with the same value, so the next deploy's drift check needs no allowance (29 Nov 2026: TEST_CALL_SCREENS was live but missing)", () => {
    const declared = flags("production-web-flags.env");
    const snapshot = flags("settings/production/web.env");
    for (const [k, v] of Object.entries(declared)) expect(snapshot[k], `${k} is missing from settings/production/web.env`).toBe(v);
  });
});
