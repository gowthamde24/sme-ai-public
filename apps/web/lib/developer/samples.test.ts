import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { GUIDES, mailFor } from "@/lib/lead-desk/guides";
import snippets from "@/lib/lead-desk/guide-snippets.json";

import { developerApiBase, NO_ADDRESS } from "./base";
import { LANGS, sampleFor } from "./overview";
import samples from "./samples.json";

const ROOT = resolve(__dirname, "../../../..");
const contract = JSON.parse(readFileSync(join(ROOT, "docs/contracts/developer-api.openapi.json"), "utf8")) as {
  paths: Record<string, Record<string, unknown>>;
  components: { schemas: Record<string, { required?: string[]; properties: Record<string, unknown> }> };
};
const BODY: Record<string, string> = { "/leads": "LeadIn", "/calls": "CallIn" };
const BASE = "https://api.example/api/v1";

/** The objects a sample sends, in the order it sends them (curl `-d`, Node `JSON.stringify`, Python `json=`). */
function bodies(text: string): Record<string, unknown>[] {
  const found = [...text.matchAll(/(?:-d '|JSON\.stringify\(|json=)(\{.*\})(?=['),\n]|$)/g)].map((m) => m[1]);
  return found.map((raw) => JSON.parse(raw.replace(/\bTrue\b/g, "true").replace(/lead\.id|lead\["id"\]/g, '"LEAD_ID"')) as Record<string, unknown>);
}
const paths = (text: string): string[] => [...text.matchAll(/https:\/\/api\.example\/api\/v1(\/[a-z_]+)/g)].map((m) => m[1]);

describe("the developer API's address", () => {
  it("is this environment's own public API, with the developer prefix", () => {
    expect(developerApiBase("https://sme-api-1.example.run.app/")).toBe("https://sme-api-1.example.run.app/api/v1");
  });
  it("falls back to a reserved name for anything a customer could not call", () => {
    for (const value of [undefined, "", "not an address", "http://api.stack19.com", "https://localhost:8000", "https://127.0.0.1", "https://10.0.0.5", "https://api.internal", "https://user:pw@host.com", "https://host.com/?k=1"])
      expect(developerApiBase(value)).toBe(`${NO_ADDRESS}/api/v1`);
  });
});

describe("what people are given to copy", () => {
  const texts: [string, string][] = [...LANGS.map((l): [string, string] => [l, sampleFor(l, BASE)]), ["guide dev", snippets.dev.replaceAll("{BASE}", BASE)]];

  it("types no web address of its own: the only address is the environment's", () => {
    for (const raw of [...Object.values(samples), ...Object.values(snippets)]) expect(raw).not.toMatch(/https?:\/\//);
  });
  it("names no host but the one it is given, in the samples, the guide and the mail to a developer", () => {
    for (const text of [...LANGS.map((l) => sampleFor(l, BASE)), GUIDES.dev.code ?? "", mailFor("Developers", "dev").body])
      for (const m of text.matchAll(/https?:\/\/([^/\s"']+)/g)) expect(m[1]).toBe("api.example");
  });
  it("calls only routes of the developer API contract", () => {
    for (const [name, text] of texts) {
      const used = paths(text);
      expect(used.length, name).toBeGreaterThan(0);
      for (const path of used) expect(contract.paths[`/api/v1${path}`]?.[path === "/me" ? "get" : "post"], `${name} ${path}`).toBeDefined();
    }
  });
  it("sends bodies the API accepts: every required field, no unknown one", () => {
    for (const [name, text] of texts) {
      const posts = paths(text).filter((p) => p !== "/me");
      const sent = bodies(text);
      expect(sent, name).toHaveLength(posts.length);
      posts.forEach((path, i) => {
        const schema = contract.components.schemas[BODY[path]];
        expect(Object.keys(sent[i]).filter((k) => !(k in schema.properties)), `${name} ${path} unknown`).toEqual([]);
        expect((schema.required ?? []).filter((k) => !(k in sent[i])), `${name} ${path} missing`).toEqual([]);
      });
    }
  });
  it("sends the headers a write needs: JSON for curl and Node, and the key that stops a second lead", () => {
    for (const [name, text] of texts) {
      if (name !== "python") expect(text, name).toContain("Content-Type");
      expect(text, name).toContain("Idempotency-Key");
      expect(text, name).toContain("Authorization");
    }
  });
});

describe("our own name", () => {
  const SKIP = /node_modules|\.next|coverage|\.test\.tsx?$|__text__/;
  function files(dir: string): string[] {
    return readdirSync(dir).flatMap((n) => {
      const p = join(dir, n);
      if (SKIP.test(p)) return [];
      return statSync(p).isDirectory() ? files(p) : /\.(tsx?|jsx?|json|md|txt)$/.test(p) ? [p] : [];
    });
  }
  it("appears as a web address only under stack19.com, which we hold", () => {
    const foreign = /(?:\/\/|@|\b[a-z0-9-]+\.)stack19\.(?!com\b)[a-z]{2,}\b|\bstack19\.in\b/i;
    const bad = ["apps/web/app", "apps/web/components", "apps/web/lib", "apps/web/i18n", "docs/contracts"].flatMap((d) => files(join(ROOT, d))).filter((f) => foreign.test(readFileSync(f, "utf8")));
    expect(bad.map((f) => f.slice(ROOT.length + 1))).toEqual([]);
  });
});
