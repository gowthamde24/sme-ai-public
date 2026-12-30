// The stand-in backend of the visual tests (job BX): ONE small https server that answers for BOTH the Supabase Auth server and the SME AI API, from fixed, invented data (fixtures.mjs).
// No database, no secrets, no network, no real person. It exists so the pages can be drawn exactly the same way on any machine, in CI included.
//   - Auth: GET /auth/v1/user answers for the one invented owner (with a verified authenticator, so the session is "aal2" like a real signed-in owner).
//   - API: GET /v1/... answers from the route table in fixtures.mjs; anything it does not know is a 404 {"error": ...} AND is written to `misses`, so a screen that asks for something new is noticed, not drawn half empty by accident.
//   - POST/PUT/DELETE are refused (405): the visual tests only look, they never change anything.
import { readFileSync } from "node:fs";
import https from "node:https";

import { API_ROUTES, PUBLIC_API_PATHS, SESSION_USER } from "./fixtures.mjs";

const PALETTES = [["#9b1c2e", "#d4a33b", "#5e0f1b"], ["#1f5f8b", "#7fb7d6", "#123a57"], ["#e7a1b8", "#f6d3df", "#b9667f"], ["#2f7d4f", "#9fd3a8", "#1d4d31"]];
/** A draped-cloth picture (stripes, a border and a few motifs) in a palette: invented, deterministic, 600x800. */
function sareePicture(n) {
  const [main, light, dark] = PALETTES[(n - 1) % PALETTES.length];
  const stripes = Array.from({ length: 12 }, (_, i) => `<rect x="${i * 50}" y="0" width="25" height="800" fill="${i % 2 ? dark : main}" opacity="0.9"/>`).join("");
  const motifs = Array.from({ length: 24 }, (_, i) => `<circle cx="${60 + (i % 6) * 96}" cy="${110 + Math.floor(i / 6) * 150}" r="14" fill="${light}" opacity="0.85"/>`).join("");
  return `<svg xmlns="http://www.w3.org/2000/svg" width="600" height="800" viewBox="0 0 600 800"><rect width="600" height="800" fill="${main}"/>${stripes}${motifs}<rect y="700" width="600" height="100" fill="${light}"/><rect y="716" width="600" height="14" fill="${dark}"/></svg>`;
}

/**
 * `extraRoutes` (job DH): `[method, pattern, handler(req, res, match)]` for the few requests that are not a plain GET of a fixture (a slow streamed answer for the Ask box); a handler that answers `false` passes the request on. Checked before the "only looks" refusal below;
 * the visual tests pass none, so they behave as they always did.
 */
export function startStandIn({ port, certPath, keyPath, delayMs = 0, trace = null, extraRoutes = [] }) {
  const misses = new Set();
  const hits = [];
  const server = https.createServer({ key: readFileSync(keyPath), cert: readFileSync(certPath) }, (req, res) => {
    // `delayMs` (the speed measurement, e2e/perf) stands for the round trip to a real API / Auth server, so sequential reads on the server show up in the page's time; the visual tests leave it at 0
    // STAND_IN_SLOW="/v1/lead-templates=800,/v1/tenants/x/y=300": a path prefix answers that many ms later than the rest (what production does: the template list took 250-1800 ms there); how a slow read shows in the page's waves
    const slow = (process.env.STAND_IN_SLOW ?? "").split(",").map((kv) => kv.split("=")).find(([prefix]) => prefix && req.url?.startsWith(prefix));
    const wait = delayMs + (slow ? Number(slow[1]) || 0 : 0);
    if (wait > 0) return void setTimeout(() => handle(req, res), wait);
    handle(req, res);
  });
  const handle = (req, res) => {
    const url = new URL(req.url, "https://stand-in.invalid");
    const send = (status, body) => {
      res.writeHead(status, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
      res.end(JSON.stringify(body));
    };
    hits.push(`${req.method} ${url.pathname}${url.search}`);
    if (trace) trace.push([Date.now(), `${req.method} ${url.pathname}`]);
    const picture = /^\/storage\/v1\/object\/sign\/catalogue\/(\d+)\.svg$/.exec(url.pathname);
    if (picture) {
      res.writeHead(200, { "Content-Type": "image/svg+xml", "Cache-Control": "no-store" });
      return res.end(sareePicture(Number(picture[1])));
    }
    if (url.pathname === "/auth/v1/user") {
      return /^Bearer .+/.test(req.headers.authorization ?? "") ? send(200, SESSION_USER) : send(401, { msg: "no token" });
    }
    if (!url.pathname.startsWith("/v1/")) return send(404, { error: { code: "not_found", message: "stand-in: not an API path" } });
    if (!PUBLIC_API_PATHS.has(url.pathname) && !/^Bearer .+/.test(req.headers.authorization ?? "")) return send(401, { error: { code: "unauthorized", message: "stand-in: no token" } });
    // the API's two "many reads in one request" routes (C1; lib/api/bootstrap.ts, lib/api/today-summary.ts): the production web asks for them (BOOTSTRAP=1, TODAY_SUMMARY_SCREENS=1), so a lane that wants the production's reads switches those on and this answers them from the fixtures below,
    // each part being the body of its own route. A route the fixtures do not have is left out (the page then asks it on its own, as it does for an API without the section).
    const combined = /^\/v1\/tenants\/([0-9a-fA-F-]{36})\/(bootstrap|today\/summary)$/.exec(url.pathname);
    if (combined && req.method === "GET") {
      const own = (path, query) => {
        const u = new URL(`https://stand-in.invalid/v1/tenants/${combined[1]}${path}${query ? `?${query}` : ""}`);
        for (const [pattern, answer] of API_ROUTES) {
          const m = pattern.exec(u.pathname);
          if (m) return typeof answer === "function" ? answer({ url: u, match: m }) : answer;
        }
        return undefined;
      };
      const wait = Number(process.env.STAND_IN_SUMMARY_MS || 325);
      const parts = {};
      if (combined[2] === "bootstrap") {
        for (const [path, name] of Object.entries({ "": "tenant", "/pack": "pack", "/modules": "modules", "/billing/access": "billing_access", "/billing/usage": "billing_usage", "/billing/entitlements": "billing_entitlements", "/ai-usage": "ai_usage", "/workspace/profile": "workspace_profile", "/lead-finder/availability": "lead_finder_availability", "/me/profile": "me_profile", "/today": "today", "/agents/status": "agents_status" })) {
          const body = own(path, "");
          if (body !== undefined && !(body && typeof body === "object" && "__status" in body)) parts[name] = { ok: true, data: body };
        }
        return void setTimeout(() => send(200, { parts, generated_at: "2026-10-14T05:00:00Z" }), wait);
      }
      const skip = new Set((url.searchParams.get("skip") ?? "").split(",").filter(Boolean));
      const SECTIONS = { today: ["/today", ""], agents_status: ["/agents/status", ""], visits_today: ["/visits/today", ""], ai_usage_week: ["/ai-usage/week", ""], outbox_settings: ["/outbox/settings", ""], quotes: ["/quotes", "limit=50"], price_asks: ["/price-asks", "limit=20&open=true"], lead_finder_prospects: ["/prospects", "limit=5&status=needs_owner"], lead_finder_stats: ["/prospects/stats", ""], example_data: ["/example-data", ""], outbox_approvals: ["/outbox/approvals", "limit=100"], call_requests: ["/call-requests", "limit=100&status=requested"] };
      for (const [name, [path, query]] of Object.entries(SECTIONS)) {
        if (skip.has(name)) continue;
        const body = own(path, query);
        if (body !== undefined && !(body && typeof body === "object" && "__status" in body)) parts[name] = { state: "ok", data: body };
      }
      return void setTimeout(() => send(200, { as_of: "2026-10-14T05:00:00Z", sections: parts }), wait);
    }
    for (const [method, pattern, handler] of extraRoutes) {
      const m = req.method === method ? pattern.exec(url.pathname) : null;
      // a handler that answers `false` passes the request on to the fixtures (a screenshot run that changes one answer only for one business type)
      if (m && handler(req, res, m) !== false) return;
    }
    if (req.method !== "GET") return send(405, { error: { code: "method_not_allowed", message: "stand-in: the visual tests only look" } });
    for (const [pattern, answer] of API_ROUTES) {
      const m = pattern.exec(url.pathname);
      if (!m) continue;
      const body = typeof answer === "function" ? answer({ url, match: m }) : answer;
      if (body && typeof body === "object" && "__status" in body) return send(body.__status, body.body);
      return send(200, body);
    }
    misses.add(`${req.method} ${url.pathname}`);
    return send(404, { error: { code: "not_found", message: `stand-in: no fixture for ${url.pathname}` } });
  };
  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, "127.0.0.1", () => resolve({ server, misses, hits, close: () => new Promise((r) => server.close(() => r())) }));
  });
}
