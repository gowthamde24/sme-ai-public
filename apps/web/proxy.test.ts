// @vitest-environment node
import { NextRequest, NextResponse } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const refreshSession = vi.fn();
vi.mock("@/lib/supabase/proxy-session", () => ({
  refreshSession: (r: NextRequest) => refreshSession(r),
}));

import { config, proxy } from "./proxy";

const request = (path: string) =>
  new NextRequest(new URL(path, "http://localhost:3000"));
const signedOut = () => ({
  response: NextResponse.next(),
  user: null,
  needsSecondFactor: false,
});
const signedIn = () => ({
  response: NextResponse.next(),
  user: { id: "u" },
  needsSecondFactor: false,
});

describe("proxy", () => {
  beforeEach(() => vi.clearAllMocks());

  it("sends signed-out visitors of /app to /login with a relative next target", async () => {
    refreshSession.mockResolvedValue(signedOut());
    const response = await proxy(request("/app/tenants?x=1"));
    const location = new URL(response.headers.get("location") ?? "");
    expect(location.pathname).toBe("/login");
    expect(location.searchParams.get("next")).toBe("/app/tenants?x=1");
    expect(location.origin).toBe("http://localhost:3000");
  });

  it("covers /app itself", async () => {
    refreshSession.mockResolvedValue(signedOut());
    const response = await proxy(request("/app"));
    expect(new URL(response.headers.get("location") ?? "").pathname).toBe(
      "/login",
    );
  });

  it("a file whose name merely starts with app (the iPhone home-screen icon) is not the signed-in area", async () => {
    for (const p of ["/apple-touch-icon.png", "/apple-touch-icon-precomposed.png", "/apple-icon.png", "/application"]) {
      const response = await proxy(request(p));
      expect(response.headers.get("location"), p).toBeNull();
    }
    expect(refreshSession).not.toHaveBeenCalled();
  });

  it("lets signed-in users through /app", async () => {
    refreshSession.mockResolvedValue(signedIn());
    const response = await proxy(request("/app"));
    expect(response.headers.get("location")).toBeNull();
  });

  it("the page where an invitation code is entered is served with no Referer, and no other page is (job CC)", async () => {
    refreshSession.mockImplementation(async () => signedIn());
    expect((await proxy(request("/app/join"))).headers.get("referrer-policy")).toBe("no-referrer");
    expect((await proxy(request("/app/tenants"))).headers.get("referrer-policy")).toBeNull();
  });

  it("sends signed-in users away from /login", async () => {
    refreshSession.mockResolvedValue(signedIn());
    const response = await proxy(request("/login"));
    expect(new URL(response.headers.get("location") ?? "").pathname).toBe(
      "/app",
    );
  });

  it("lets signed-out users reach /login", async () => {
    refreshSession.mockResolvedValue(signedOut());
    const response = await proxy(request("/login"));
    expect(response.headers.get("location")).toBeNull();
  });

  it("carries refreshed session cookies onto a redirect", async () => {
    const response = NextResponse.next();
    response.cookies.set("sb-access-token", "new", { httpOnly: true });
    response.headers.set("cache-control", "private, no-store");
    refreshSession.mockResolvedValue({ response, user: null, needsSecondFactor: false });

    const redirect = await proxy(request("/app"));
    expect(redirect.cookies.get("sb-access-token")?.value).toBe("new");
    expect(redirect.headers.get("cache-control")).toBe("private, no-store");
  });

  it("sends an enrolled person on a password-only session to the challenge, keeping where they were going", async () => {
    refreshSession.mockResolvedValue({ ...signedIn(), needsSecondFactor: true });
    const response = await proxy(request("/app/tenants/1?x=2"));
    const location = new URL(response.headers.get("location") ?? "");
    expect(location.pathname).toBe("/auth/mfa");
    expect(location.searchParams.get("next")).toBe("/app/tenants/1?x=2");
  });

  it("does not trap the challenge page itself", async () => {
    refreshSession.mockResolvedValue({ ...signedIn(), needsSecondFactor: true });
    expect((await proxy(request("/auth/mfa"))).headers.get("location")).toBeNull();
  });

  it("the API's socket is in connect-src only where Talk to your assistant (BROWSER_VOICE) or app v4 (taking over a call) is on", async () => {
    refreshSession.mockResolvedValue(signedIn());
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "https://api.example.test");
    const connect = async () => ((await proxy(request("/app"))).headers.get("Content-Security-Policy") ?? "").split(";").map((d) => d.trim()).find((d) => d.startsWith("connect-src"));
    vi.stubEnv("BROWSER_VOICE", "");
    vi.stubEnv("APP_V4", "");
    expect(await connect()).not.toContain("wss://api.example.test");
    vi.stubEnv("APP_V4", "1");
    expect(await connect()).toContain("wss://api.example.test");
    vi.unstubAllEnvs();
  });

  it("every page gets a Content-Security-Policy with a fresh nonce, redirects included", async () => {
    refreshSession.mockResolvedValue(signedOut());
    const nonces = new Set<string>();
    for (const path of ["/", "/login", "/auth/forgot", "/app", "/nope"]) {
      const response = await proxy(request(path));
      const csp = response.headers.get("content-security-policy") ?? "";
      const nonce = /'nonce-([^']+)'/.exec(csp)?.[1];
      expect(nonce, path).toBeTruthy();
      expect(csp).toContain("frame-ancestors 'none'");
      expect(csp).not.toMatch(/script-src[^;]*'unsafe-inline'/);
      nonces.add(nonce as string);
    }
    expect(nonces.size).toBe(5);
  });

  it("hands the nonce and the policy to the renderer on the REQUEST", async () => {
    refreshSession.mockResolvedValue(signedOut());
    const req = request("/login");
    await proxy(req);
    expect(req.headers.get("x-nonce")).toBeTruthy();
    expect(req.headers.get("content-security-policy")).toContain(`'nonce-${req.headers.get("x-nonce")}'`);
  });

  it("tells the renderer where the person is (x-sme-path), and a caller cannot choose it", async () => {
    refreshSession.mockResolvedValue(signedOut());
    const req = request("/app/tenants/t1/orders?tab=open");
    req.headers.set("x-sme-path", "/evil");
    await proxy(req);
    expect(req.headers.get("x-sme-path")).toBe("/app/tenants/t1/orders?tab=open");
  });

  it("SERVER_TIMING=1: a workspace page answers with a Server-Timing header (numbers and fixed names only) and the render is told when the proxy took the request; off, none of it", async () => {
    refreshSession.mockImplementation(async () => signedIn());
    const off = request("/app/tenants/t1");
    expect((await proxy(off)).headers.get("server-timing")).toBeNull();
    expect(off.headers.get("x-sme-t0")).toBeNull();
    vi.stubEnv("SERVER_TIMING", "1");
    try {
      const on = request("/app/tenants/t1/leads?x=secret");
      on.headers.set("x-sme-t0", "1"); // a caller cannot choose it
      const header = (await proxy(on)).headers.get("server-timing") ?? "";
      expect(header).toMatch(/^proxy_pre;dur=[\d.]+, proxy_session;dur=[\d.]+, proxy_total;dur=[\d.]+$/);
      expect(header).not.toMatch(/secret|t1/);
      expect(Number(on.headers.get("x-sme-t0"))).toBeGreaterThan(1_000_000);
      // only the workspace's own pages
      expect((await proxy(request("/app"))).headers.get("server-timing")).toBeNull();
      expect((await proxy(request("/app/tenants"))).headers.get("server-timing")).toBeNull();
    } finally {
      vi.unstubAllEnvs();
    }
  });

  it("does not touch the session for pages that need none", async () => {
    await proxy(request("/"));
    expect(refreshSession).not.toHaveBeenCalled();
  });

  it("the template sample voices (/job-samples/...) are PUBLIC: a signed-out visitor is let through with no session read and no redirect, the CSP is the same one (media from 'self' only), in website mode too", async () => {
    refreshSession.mockResolvedValue(signedOut());
    const path = "/job-samples/textiles/enquiry_call_right_away.te.mp3";
    const response = await proxy(request(path));
    expect(response.headers.get("location")).toBeNull();
    expect(response.status).toBe(200);
    expect(refreshSession).not.toHaveBeenCalled();
    const csp = response.headers.get("content-security-policy") ?? "";
    expect(csp).toContain("media-src 'self' blob:");
    const plain = (c: string) => c.replace(/nonce-[^']+/g, "nonce-X");
    expect(plain(csp)).toBe(plain((await proxy(request("/"))).headers.get("content-security-policy") ?? "")); // the same policy as any other page: nothing was added for the samples
    const [entry] = config.matcher as { source: string }[];
    expect(new RegExp(`^${entry.source}$`).test(path)).toBe(true); // the proxy sees it (for the policy header) and lets it through
    vi.stubEnv("SITE_MODE", "website");
    const site = await proxy(request(path));
    expect(site.headers.get("x-middleware-rewrite")).toBeNull();
    expect(refreshSession).not.toHaveBeenCalled();
    vi.unstubAllEnvs();
  });

  it("covers pages and their prefetches, but not static assets or the API prefix", () => {
    const [entry] = config.matcher as { source: string; missing?: unknown; has?: unknown }[];
    const re = new RegExp(`^${entry.source}$`);
    for (const yes of ["/", "/login", "/app", "/app/tenants/1", "/auth/confirm"]) expect(re.test(yes), yes).toBe(true);
    for (const no of ["/_next/static/x.js", "/_next/image", "/favicon.ico", "/api/x"]) expect(re.test(no), no).toBe(false);
    // no header can take a request round the proxy
    expect(entry.missing).toBeUndefined();
    expect(entry.has).toBeUndefined();
    expect(config.matcher).toHaveLength(1);
  });
});

describe("a prefetch header does not skip the proxy (review B5, 1 Dec 2026)", () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(() => vi.unstubAllEnvs());
  const withHeaders = (path: string, headers: Record<string, string>) => new NextRequest(new URL(path, "http://localhost:3000"), { headers });
  const PREFETCH: [string, Record<string, string>][] = [
    ["next-router-prefetch", { "next-router-prefetch": "1" }],
    ["purpose: prefetch", { purpose: "prefetch" }],
  ];

  it.each(PREFETCH)("the origin lock still refuses a request without the secret (%s)", async (_n, headers) => {
    vi.stubEnv("ORIGIN_LOCK_SECRET", "made-up-secret-for-a-test");
    for (const path of ["/", "/login", "/app/tenants/x", "/talk-to-us"]) expect((await proxy(withHeaders(path, headers))).status, path).toBe(403);
    const through = await proxy(withHeaders("/", { ...headers, "x-stack19-origin": "made-up-secret-for-a-test" }));
    expect(through.status).toBe(200);
  });

  it.each(PREFETCH)("website mode still closes the app and the sign-in pages (%s)", async (_n, headers) => {
    vi.stubEnv("SITE_MODE", "website");
    for (const path of ["/app", "/app/tenants/x/outbox", "/login", "/signup", "/setup"]) {
      const response = await proxy(withHeaders(path, headers));
      expect(response.headers.get("x-middleware-rewrite"), path).toContain("/opening-soon");
    }
    expect(refreshSession).not.toHaveBeenCalled();
  });

  it.each(PREFETCH)("the page gets its policy, the pages' own headers are the proxy's, and no session work is done (%s)", async (_n, headers) => {
    const forged = { ...headers, "x-sme-path": "/app/tenants/someone-else", "x-nonce": "chosen-by-the-caller", "x-sme-t0": "1", "content-security-policy": "script-src *" };
    const response = await proxy(withHeaders("/app/tenants/mine?x=1", forged));
    expect(response.status).toBe(200);
    expect(response.headers.get("content-security-policy")).toContain("nonce-");
    expect(response.headers.get("content-security-policy")).not.toContain("script-src *");
    // what the render will read (Next passes the proxy's request headers on as x-middleware-request-*)
    expect(response.headers.get("x-middleware-request-x-sme-path")).toBe("/app/tenants/mine?x=1");
    expect(response.headers.get("x-middleware-request-x-nonce")).not.toBe("chosen-by-the-caller");
    expect(response.headers.get("x-middleware-request-x-sme-t0")).toBeNull();
    expect(response.headers.get("x-middleware-override-headers") ?? "").not.toContain("x-sme-t0");
    expect(refreshSession).not.toHaveBeenCalled();
  });
});

describe("proxy in website mode (job DQ)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubEnv("SITE_MODE", "website");
  });
  afterEach(() => vi.unstubAllEnvs());

  it.each(["/app", "/app/tenants/x/outbox", "/login", "/signup", "/signup/check-email", "/setup", "/auth/mfa", "/auth/callback"])("%s shows \"Opening soon\" (a rewrite to /opening-soon), never the session", async (path) => {
    const response = await proxy(request(path));
    expect(response.headers.get("x-middleware-rewrite")).toBe("http://localhost:3000/opening-soon");
    expect(response.headers.get("location")).toBeNull();
    expect(response.headers.get("Content-Security-Policy")).toContain("nonce-");
    expect(refreshSession).not.toHaveBeenCalled();
  });

  it.each(["/", "/te", "/pricing", "/hi/construction", "/contact", "/privacy", "/terms", "/data-deletion", "/opening-soon", "/robots.txt"])("%s is served as before", async (path) => {
    const response = await proxy(request(path));
    expect(response.headers.get("x-middleware-rewrite")).toBeNull();
    expect(response.headers.get("location")).toBeNull();
  });

  it.each(["/loginx", "/nothing-here", "/te/nothing-here", "/how-it-works"])("%s: the site's own 404, drawn on the server (never \"Opening soon\")", async (path) => {
    const response = await proxy(request(path));
    expect(response.headers.get("x-middleware-rewrite")).toBe("http://localhost:3000/no-such-page/at/this/address");
    expect(response.status).toBe(404);
    expect(response.headers.get("Content-Security-Policy")).toContain("nonce-");
    expect(refreshSession).not.toHaveBeenCalled();
  });

  it("/landing is the home page (a permanent redirect)", async () => {
    const response = await proxy(request("/landing"));
    expect(response.status).toBe(308);
    expect(new URL(response.headers.get("location") ?? "").pathname).toBe("/");
  });

  it("without the setting everything is as it was: /app sends a signed-out visitor to /login", async () => {
    vi.unstubAllEnvs();
    refreshSession.mockResolvedValue(signedOut());
    const response = await proxy(request("/app"));
    expect(new URL(response.headers.get("location") ?? "").pathname).toBe("/login");
    for (const value of ["", "app", "WEBSITE", "1"]) {
      vi.stubEnv("SITE_MODE", value);
      expect((await proxy(request("/signup"))).headers.get("x-middleware-rewrite")).toBeNull();
    }
  });
});

describe("the staff console (/staff, STAFF_CONSOLE)", () => {
  const keep = process.env.STAFF_CONSOLE;
  beforeEach(() => vi.clearAllMocks());
  afterEach(() => {
    if (keep === undefined) delete process.env.STAFF_CONSOLE;
    else process.env.STAFF_CONSOLE = keep;
  });

  it.each(["mock", "1"])("with the flag %s, a signed-out visitor of /staff and below goes to /login with a next target", async (flag) => {
    process.env.STAFF_CONSOLE = flag;
    for (const path of ["/staff", "/staff/businesses/abc?access=1"]) {
      refreshSession.mockResolvedValue(signedOut());
      const response = await proxy(request(path));
      const location = new URL(response.headers.get("location") ?? "");
      expect(location.pathname).toBe("/login");
      expect(location.searchParams.get("next")).toBe(path);
    }
  });
  it("sends a person with an authenticator but a password-only session to the code challenge", async () => {
    process.env.STAFF_CONSOLE = "1";
    refreshSession.mockResolvedValue({ ...signedIn(), needsSecondFactor: true });
    const response = await proxy(request("/staff"));
    const location = new URL(response.headers.get("location") ?? "");
    expect(location.pathname).toBe("/auth/mfa");
    expect(location.searchParams.get("next")).toBe("/staff");
  });
  it("lets a signed-in person through", async () => {
    process.env.STAFF_CONSOLE = "1";
    refreshSession.mockResolvedValue(signedIn());
    expect((await proxy(request("/staff"))).headers.get("location")).toBeNull();
  });
  it("with the flag off the area is not redirected to sign-in and the session is not even read (the page answers 404)", async () => {
    delete process.env.STAFF_CONSOLE;
    const response = await proxy(request("/staff"));
    expect(response.headers.get("location")).toBeNull();
    expect(refreshSession).not.toHaveBeenCalled();
  });
  it("only /staff itself and what is below it: /staffing is an ordinary address", async () => {
    process.env.STAFF_CONSOLE = "1";
    const response = await proxy(request("/staffing"));
    expect(response.headers.get("location")).toBeNull();
    expect(refreshSession).not.toHaveBeenCalled();
  });

  describe("JOBS off: the Jobs pages and What you sell answer a true 404 (a rewrite with status 404)", () => {
    const T = "/app/tenants/11111111-1111-4111-8111-111111111111";
    const withCookie = (path: string, cookie: string) => new NextRequest(new URL(path, "http://localhost:3000"), { headers: { cookie } });
    afterEach(() => vi.unstubAllEnvs());
    it("a signed-in person gets 404 for /jobs, /jobs/new, /jobs/x and /what-you-sell", async () => {
      vi.stubEnv("JOBS", "");
      refreshSession.mockResolvedValue(signedIn());
      for (const p of ["/jobs", "/jobs/new", "/jobs/abc", "/what-you-sell"]) {
        const response = await proxy(request(`${T}${p}`));
        expect(response.status, p).toBe(404);
        expect(response.headers.get("x-middleware-rewrite"), p).toContain("not-found-while-jobs-is-off");
        expect(response.headers.get("Content-Security-Policy")).toContain("nonce-");
      }
    });
    it("other pages, and JOBS on or mock, are not touched", async () => {
      vi.stubEnv("JOBS", "");
      refreshSession.mockResolvedValue(signedIn());
      expect((await proxy(request(`${T}/billing`))).status).toBe(200);
      for (const v of ["1", "mock"]) {
        vi.stubEnv("JOBS", v);
        expect((await proxy(request(`${T}/jobs`))).status, v).toBe(200);
      }
    });
    it("a signed-out visitor still goes to the sign-in page (nothing shows the page exists)", async () => {
      vi.stubEnv("JOBS", "");
      refreshSession.mockResolvedValue(signedOut());
      expect(new URL((await proxy(request(`${T}/jobs`))).headers.get("location") ?? "").pathname).toBe("/login");
    });
    it("staging preview: a browser with the preview cookie is let through; without PREVIEW_JOBS the cookie means nothing", async () => {
      vi.stubEnv("JOBS", "");
      refreshSession.mockResolvedValue(signedIn());
      vi.stubEnv("PREVIEW_JOBS", "1");
      expect((await proxy(withCookie(`${T}/jobs`, "s19_preview=jobs"))).status).toBe(200);
      expect((await proxy(withCookie(`${T}/jobs`, "s19_preview=1"))).status).toBe(404);
      vi.stubEnv("PREVIEW_JOBS", "");
      expect((await proxy(withCookie(`${T}/jobs`, "s19_preview=jobs"))).status).toBe(404);
    });
  });

  describe("a sign-in at another tool coming back (Connect with Zoho, Salesforce, HubSpot, Pipedrive, Google Calendar): the SMALL standalone page, not the app frame", () => {
    const T = "22222222-2222-4222-8222-222222222222";
    const rewritten = (r: Response) => r.headers.get("x-middleware-rewrite");
    it("rewrites the Connectors return to /connect/done with only the known words, no Referer, never cached", async () => {
      refreshSession.mockResolvedValue(signedIn());
      const response = await proxy(request(`/app/tenants/${T}/connectors?crm=zoho_crm&result=ready&ticket=abc123DEF456&x=1`));
      const to = new URL(rewritten(response) ?? "");
      expect(to.pathname).toBe("/connect/done");
      expect(Object.fromEntries(to.searchParams)).toEqual({ t: T, crm: "zoho_crm", result: "ready", ticket: "abc123DEF456" });
      expect(response.headers.get("referrer-policy")).toBe("no-referrer");
      expect(response.headers.get("cache-control")).toBe("no-store");
      expect(response.headers.get("content-security-policy")).toBeTruthy();
    });
    it("rewrites the Google Calendar return too; an ordinary visit of either page is not rewritten", async () => {
      refreshSession.mockResolvedValue(signedIn());
      expect(new URL(rewritten(await proxy(request(`/app/tenants/${T}/integrations/google-calendar?google_calendar=connected`))) ?? "").pathname).toBe("/connect/done");
      expect(rewritten(await proxy(request(`/app/tenants/${T}/connectors`)))).toBeNull();
      expect(rewritten(await proxy(request(`/app/tenants/${T}/connectors?classic=1&open=hubspot`)))).toBeNull();
      expect(rewritten(await proxy(request(`/app/tenants/${T}/integrations/google-calendar`)))).toBeNull();
      expect(rewritten(await proxy(request(`/app/tenants/${T}/lead-sources?crm=zoho_crm`)))).toBeNull();
    });
    it("a signed-out visit still goes to the sign-in page (and comes back to the same address); one that needs the second step goes to it", async () => {
      refreshSession.mockResolvedValue(signedOut());
      const out = await proxy(request(`/app/tenants/${T}/connectors?crm=zoho_crm&result=ready&ticket=abc123DEF456`));
      expect(new URL(out.headers.get("location") ?? "").pathname).toBe("/login");
      expect(rewritten(out)).toBeNull();
      refreshSession.mockResolvedValue({ response: NextResponse.next(), user: { id: "u" }, needsSecondFactor: true });
      const mfa = await proxy(request(`/app/tenants/${T}/connectors?crm=zoho_crm&result=ready&ticket=abc123DEF456`));
      expect(new URL(mfa.headers.get("location") ?? "").pathname).toBe("/auth/mfa");
    });
    it("the standalone page itself needs a session like /app: signed out goes to sign-in, the second step to its page, signed in is served", async () => {
      refreshSession.mockResolvedValue(signedOut());
      const out = await proxy(request(`/connect/done?t=${T}&crm=zoho_crm`));
      expect(new URL(out.headers.get("location") ?? "").pathname).toBe("/login");
      refreshSession.mockResolvedValue(signedIn());
      expect((await proxy(request(`/connect/done?t=${T}&crm=zoho_crm`))).headers.get("location")).toBeNull();
    });
  });
});

describe("an advert's link names the page's language (?lang=, owner 12 Dec 2026)", () => {
  it("the home page and the fixed site pages go to that language's address, every other part of the address kept; anything else is left alone", async () => {
    const go = async (path: string) => {
      const res = await proxy(request(path));
      return { status: res.status, to: res.headers.get("location") };
    };
    expect(await go("/?lang=te&utm_source=fb&biz=clinic")).toEqual({ status: 307, to: "http://localhost:3000/te?utm_source=fb&biz=clinic" });
    expect(await go("/pricing?lang=hi")).toEqual({ status: 307, to: "http://localhost:3000/hi/pricing" });
    expect(await go("/?lang=en&x=1")).toEqual({ status: 307, to: "http://localhost:3000/?x=1" });
    expect((await go("/?lang=xx")).status).not.toBe(307);
    expect((await go("/app?lang=te")).to ?? "").not.toContain("/te/app");
  });
  it("not on the staff console's own address: there the bare address still goes to the console", async () => {
    vi.stubEnv("OPS_HOST", "ops.example.test");
    try {
      const res = await proxy(new NextRequest(new URL("/?lang=te", "https://ops.example.test"), { headers: { host: "ops.example.test" } }));
      expect(res.headers.get("location") ?? "").not.toContain("/te");
    } finally {
      vi.unstubAllEnvs();
    }
  });
});
