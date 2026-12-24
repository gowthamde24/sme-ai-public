// @vitest-environment node
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { matching, parseEnv, parseRoutes, problems } from "./match.mjs";
import { traceApiCalls } from "./trace.mjs";

const T = "/v1/tenants/{tenant_id:uuid}";
const ROUTES = parseRoutes(
  [`GET ${T}/conversations/{lead_id:uuid}/queued-message`, `POST ${T}/queued-messages/{queued_id}/cancel`, `POST ${T}/jobs/{job_id:uuid}/pause`, `POST ${T}/jobs/{job_id:uuid}/resume`, `DELETE ${T}/people/{person_id:uuid}`, `GET ${T}/reports/run/{code:sales|stock}`, `GET ${T}/leads`].join("\n"),
);

// a tiny web with the same shape as the real one: a shared sender, a path helper, a refusal that throws, words given by the caller
const WEB: Record<string, string> = {
  "lib/api/client.ts": `
    export const apiBaseUrl = (): string => process.env.API ?? "";
    async function send(path: string, token: string, init?: { method?: string; body?: string }): Promise<unknown> {
      return fetch(\`\${apiBaseUrl()}\${path}\`, { ...init, headers: { a: token } });
    }
    export async function apiRequest(path: string, token: string, init?: { method?: string; body?: string }): Promise<unknown> { return send(path, token, init); }
    export async function apiFile(path: string, token: string, post?: string): Promise<unknown> { return fetch(\`\${apiBaseUrl()}\${path}\`, { headers: { a: token }, ...(post ? { method: "POST", body: post } : {}) }); }
  `,
  "lib/api/chat-queue.ts": `
    import { apiRequest } from "./client";
    const bad = (): never => { throw new Error("id"); };
    const path = (tenantId: string, leadId: string): string => (leadId === "" ? bad() : \`/v1/tenants/\${tenantId}/conversations/\${leadId}/queued-message\`);
    export const readQueued = (t: string, l: string) => apiRequest(path(t, l), "tok");
    export const cancelQueued = (t: string, l: string, id: string) => apiRequest(\`\${path(t, l)}/\${id}/cancel\`, "tok", { method: "POST", body: "{}" });
  `,
  "lib/api/others.ts": `
    import { apiFile, apiRequest } from "./client";
    const act = (t: string, id: string, action: "pause" | "resume") => apiRequest(\`/v1/tenants/\${t}/jobs/\${encodeURIComponent(id)}/\${action}\`, "tok", { method: "POST" });
    export const pause = (t: string, id: string) => act(t, id, "pause");
    export const resume = (t: string, id: string) => act(t, id, "resume");
    export const remove = (t: string, id: string) => apiRequest(\`/v1/tenants/\${t}/people/\${id}\`, "tok", { method: "DELETE" });
    export const sales = (t: string) => apiFile(\`/v1/tenants/\${t}/reports/run/sales\`, "tok");
    export const leads = (t: string, q: string) => apiRequest(\`/v1/tenants/\${t}/leads\${q ? \`?q=\${q}\` : ""}\`, "tok");
    export const ownRoute = (t: string) => fetch(\`/app/tenants/\${t}/session\`);
  `,
};

let dir = "";
const names = (calls: { method: string; path: string }[]) => calls.map((c) => `${c.method} ${c.path}`);
const trace = () => traceApiCalls({ root: path.join(dir, "apps/web"), repo: dir });
beforeAll(() => {
  dir = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "api-calls-")));
  for (const [name, text] of Object.entries(WEB)) {
    const file = path.join(dir, "apps/web", name);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, text);
  }
});
afterAll(() => fs.rmSync(dir, { recursive: true, force: true }));

describe("a web call without a route in the API", () => {
  it("is found: the Cancel of a waiting chat message, as it was on 23 Dec 2026 (each side's own tests were green)", () => {
    const got = trace();
    expect(names(got.calls)).toEqual([
      "GET /v1/tenants/{x}/conversations/{x}/queued-message",
      "POST /v1/tenants/{x}/conversations/{x}/queued-message/{x}/cancel",
      "POST /v1/tenants/{x}/jobs/{x}/pause",
      "POST /v1/tenants/{x}/jobs/{x}/resume",
      "GET /v1/tenants/{x}/leads",
      "DELETE /v1/tenants/{x}/people/{x}",
      "GET /v1/tenants/{x}/reports/run/sales",
    ]);
    expect({ missed: got.missed, unfollowed: got.unfollowed, capped: got.capped }).toEqual({ missed: [], unfollowed: [], capped: [] });
    const found = problems({ calls: got.calls, routes: ROUTES, exceptions: [], env: new Map() });
    expect(found).toHaveLength(1);
    expect(found[0]).toContain("NO ROUTE  POST /v1/tenants/{x}/conversations/{x}/queued-message/{x}/cancel");
    expect(found[0]).toContain("apps/web/lib/api/chat-queue.ts:6 cancelQueued");
    expect(found[0]).toContain(`POST ${T}/queued-messages/{queued_id}/cancel`);
  });
  it("is found when only the method is wrong", () => {
    const [found] = problems({ calls: [{ method: "POST", path: "/v1/tenants/{x}/people/{x}", from: [["a.ts:1 f"]] }], routes: ROUTES, exceptions: [], env: new Map() });
    expect(found).toContain("the API has this path only as DELETE");
  });
  it("is found when a fixed word stands where the API takes only an id or its own words", () => {
    expect(matching("/v1/tenants/{x}/people/everyone", ROUTES)).toEqual([]);
    expect(matching("/v1/tenants/{x}/queued-messages/newest/cancel", ROUTES)).toEqual([]);
    expect(matching("/v1/tenants/{x}/reports/run/visits", ROUTES)).toEqual([]);
    expect(matching("/v1/tenants/{x}/reports/run/stock", ROUTES)).toHaveLength(1);
  });
});

describe("the exceptions", () => {
  const call = "POST /v1/tenants/{x}/gone";
  const calls = [{ method: "POST", path: "/v1/tenants/{x}/gone", from: [["a.ts:1 f"]] }];
  const check = (exceptions: { call: string; why: string; flag?: string }[], env = "", list = calls) => problems({ calls: list, routes: ROUTES, exceptions, env: parseEnv(env) });
  it("let a named call through, and need a reason", () => {
    expect(check([{ call, why: "dead code, delete after launch" }])).toEqual([]);
    expect(check([{ call, why: "" }])).toEqual([expect.stringContaining("has no reason")]);
  });
  it("must go when they are not needed any more", () => {
    expect(check([{ call, why: "dead code, delete after launch" }], "", [])).toEqual([expect.stringContaining("NOT NEEDED")]);
  });
  it("stop a screen from being switched on in production while its route is missing", () => {
    const one = [{ call, why: "the screen is off in production", flag: "NUMBER_RELEASE" }];
    expect(check(one, "# NUMBER_RELEASE=1\nJOBS=1")).toEqual([]);
    expect(check(one, "NUMBER_RELEASE=0")).toEqual([]);
    for (const v of ["1", "mock", "secret:x:y"]) expect(check(one, `NUMBER_RELEASE=${v}`)).toEqual([expect.stringContaining("BROKEN SCREEN SWITCHED ON")]);
  });
});
