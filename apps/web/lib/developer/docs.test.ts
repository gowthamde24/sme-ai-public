import { readFileSync } from "node:fs";
import { join, resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { developerApiBase } from "./base";
import samples from "./docs-samples.json";
import { answerSample, ERRORS, errorSample, EVENTS, hookSample, REQUESTS, requestSample, rootAddress, ROUTES } from "./docs";
import { LANGS } from "./overview";

const WEB = resolve(__dirname, "../..");
const ROOT = resolve(WEB, "../..");
type Schema = { required?: string[]; properties: Record<string, unknown> };
const contract = JSON.parse(readFileSync(join(ROOT, "docs/contracts/developer-api.openapi.json"), "utf8")) as { paths: Record<string, Record<string, unknown>>; components: { schemas: Record<string, Schema> } };
const BASE = "https://api.example/api/v1";
const generic = (path: string): string => path.replace(/\{[^}]+\}/g, "{}");
const operations = Object.entries(contract.paths).flatMap(([path, ops]) => Object.keys(ops).map((m) => `${m.toUpperCase()} ${generic(path.replace("/api/v1", ""))}`));
/** a sample's path (`/leads/LEAD_ID`) against the contract's templates (`/leads/{lead_id}`) */
const matches = (method: string, path: string): boolean => operations.some((o) => o.split(" ")[0] === method && new RegExp(`^${o.split(" ")[1].replace("{}", "[^/]+")}$`).test(path));

describe("the downloads", () => {
  it("are the generated contract files, byte for byte (copy them again after `make contracts`)", () => {
    expect(readFileSync(join(WEB, "public/developer-api/openapi.json"), "utf8")).toBe(readFileSync(join(ROOT, "docs/contracts/developer-api.openapi.json"), "utf8"));
    expect(readFileSync(join(WEB, "public/developer-api/postman_collection.json"), "utf8")).toBe(readFileSync(join(ROOT, "docs/contracts/developer-api.postman_collection.json"), "utf8"));
  });
  it("hold no key: the Postman api_key variable is empty", () => {
    const postman = JSON.parse(readFileSync(join(WEB, "public/developer-api/postman_collection.json"), "utf8")) as { variable: { key: string; value: string }[] };
    expect(postman.variable.find((v) => v.key === "api_key")?.value).toBe("");
  });
});

describe("the routes the docs name are the contract's, no more and no fewer", () => {
  it("lists every operation of the generated OpenAPI file once, and invents none", () => {
    expect(ROUTES.map((r) => generic(r.route)).sort()).toEqual([...operations].sort());
  });
  it("shows each example request in all three languages, calling a route that exists", () => {
    for (const r of REQUESTS) {
      for (const lang of LANGS) {
        const text = requestSample(r.id, lang, BASE);
        expect(text, `${r.id} ${lang}`).toContain("Bearer YOUR_KEY");
        const found = [...text.matchAll(/api\.example\/api\/v1(\/[A-Za-z_/]+)/g)].map((m) => m[1]);
        expect(found, `${r.id} ${lang}`).toHaveLength(1);
        const method = lang === "curl" ? (/-X (\w+)/.exec(text)?.[1] ?? "GET") : lang === "node" ? (/method: "(\w+)"/.exec(text)?.[1] ?? "GET") : /requests\.(\w+)\(/.exec(text)![1].toUpperCase();
        expect(matches(method, found[0]), `${r.id} ${lang}: ${method} ${found[0]}`).toBe(true);
        if (method === "POST" && r.id !== "call_check") expect(text, `${r.id} ${lang}`).toContain("Idempotency-Key");
        expect(text).not.toMatch(/\{BASE\}/);
      }
    }
  });
  it("sends bodies the API accepts: every required field, no unknown one", () => {
    const BODY: Record<string, string> = { lead: "LeadIn", call_check: "CallIn", call: "CallIn", campaign: "CampaignIn" };
    for (const [id, name] of Object.entries(BODY)) {
      const sent = JSON.parse(/-d '([\s\S]*)'/.exec(samples.requests[id as keyof typeof samples.requests].curl)![1]) as Record<string, unknown>;
      const schema = contract.components.schemas[name];
      expect(Object.keys(sent).filter((k) => !(k in schema.properties)), `${id} unknown`).toEqual([]);
      expect((schema.required ?? []).filter((k) => !(k in sent)), `${id} missing`).toEqual([]);
    }
  });
  it("uses a test phone number that is not on the made-up do-not-disturb list (it ends 0000)", () => {
    expect(JSON.stringify(samples)).not.toMatch(/\+91\d*0000\b/);
  });
});

describe("the example answers have the shapes the contract names", () => {
  const SHAPE: Record<string, string> = { me: "MeOut", lead: "LeadOut", call: "CallOut", call_get: "CallOut", call_check: "DryRunOut", usage: "UsageOut" };
  it.each(Object.entries(SHAPE))("%s has every field of %s", (id, schema) => {
    const body = JSON.parse(answerSample(id as never)) as Record<string, unknown>;
    expect((contract.components.schemas[schema].required ?? []).filter((k) => !(k in body))).toEqual([]);
    expect(Object.keys(body).filter((k) => !(k in contract.components.schemas[schema].properties))).toEqual([]);
  });
  it("the campaign answer and the error have the contract's shape", () => {
    const campaign = JSON.parse(answerSample("campaign")) as { campaign: Record<string, unknown>; refused: unknown[] };
    expect(contract.components.schemas.CampaignOut.required!.filter((k) => !(k in campaign.campaign))).toEqual([]);
    const err = JSON.parse(errorSample()) as { error: Record<string, unknown> };
    expect(Object.keys(err.error).sort()).toEqual(["code", "message", "request_id", "retry_after"]);
  });
});

describe("webhooks, as docs/contracts/webhooks-out.md has them", () => {
  it("names the five events and the test event", () => {
    expect(EVENTS.map((e) => e.event)).toEqual(["call.completed", "call.missed", "lead.created", "lead.updated", "job.outcome", "test.ping"]);
  });
  it("the example events carry id, type, created_at and data, and the id is evt_ and 32 hex characters", () => {
    for (const name of ["lead_created", "call_completed"] as const) {
      const body = JSON.parse(hookSample(name)) as { id: string; type: string; created_at: string; data: unknown };
      expect(body.id).toMatch(/^evt_[0-9a-f]{32}$/);
      expect(EVENTS.map((e) => e.event)).toContain(body.type);
      expect(Object.keys(body).sort()).toEqual(["created_at", "data", "id", "type"]);
    }
  });
  it("both signature checks use HMAC-SHA256 over '<t>.<raw body>', compare in constant time and allow 5 minutes", () => {
    for (const code of [hookSample("verify_node"), hookSample("verify_python")]) {
      expect(code).toMatch(/sha256/i);
      expect(code).toMatch(/timingSafeEqual|compare_digest/);
      expect(code).toContain("300");
    }
  });
});

describe("errors and limits", () => {
  it("every error code is in the contract's code list", () => {
    const list = readFileSync(join(ROOT, "docs/contracts/developer-api.md"), "utf8") + readFileSync(join(ROOT, "docs/contracts/error-codes.md"), "utf8");
    for (const e of ERRORS) expect(list, e.code).toContain(e.code);
  });
});

describe("what people copy", () => {
  it("types no web address of its own and holds no key or secret", () => {
    expect(JSON.stringify(samples)).not.toMatch(/https?:\/\//);
    expect(JSON.stringify(samples)).not.toMatch(/sk_(test|live)_[A-Za-z0-9]{12,}|whsec_[A-Za-z0-9]{12,}/);
  });
  it("gives Postman the API's address without the /api/v1 prefix (the file's routes include it)", () => {
    expect(rootAddress("https://api.example/api/v1")).toBe("https://api.example");
    expect(rootAddress(developerApiBase(undefined))).toBe("https://api.example");
  });
});
