import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

/**
 * One person may belong to several workspaces (C1 found the assistant looking people up across them, 7 Dec 2026). On the web side that must be impossible by construction: all data comes from the API, under the workspace of the ADDRESS.
 * These checks read the source, so a new way round is noticed when it is written.
 */
const files = execFileSync("git", ["ls-files", "app", "lib", "components", "proxy.ts"], { encoding: "utf8" })
  .split("\n")
  .filter((f) => /\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f));
const source = (f: string) =>
  readFileSync(f, "utf8")
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/^\s*\/\/.*$/gm, "");
const found = (re: RegExp) => files.flatMap((f) => [...source(f).matchAll(re)].map((m) => `${f}: ${m[1] ?? m[0]}`));

/** API paths that name no workspace: the person's own account, the staff console, sign-up and public pages, and shared files. A NEW one must be added here on purpose, after asking: could it return another workspace's rows to this page? */
const NO_WORKSPACE = [
  /^\/v1\/tenants$/, // the person's own list of workspaces
  /^\/v1\/me($|\/(consents|data-exports|deletion-requests|policy-acceptances|talk-prefs))/,
  /^\/v1\/(account|admin|public|signup|privacy|auth|policies)\//,
  /^\/v1\/(packs|plans|pricing|lead-templates)$/,
  /^\/v1\/invitations\/accept$/,
  /^\/v1\/integrations\/meta-leads\/finish$/,
  /^\/v1\/(job-samples|background-samples)\//,
];

describe("workspace scope", () => {
  it("every API path either names the workspace or is on the short list of those that have none", () => {
    const loose = found(/[`"'](\/(?:v1|api\/v1)\/[^`"'\s]*)/g).filter((hit) => {
      const path = hit.slice(hit.indexOf(": ") + 2).split("?")[0];
      return !/^\/v1\/tenants\/\$\{/.test(path) && !NO_WORKSPACE.some((re) => re.test(path));
    });
    expect(loose).toEqual([]);
  });
  it("the web reads no table, procedure or file store of the database directly (Supabase is for signing in)", () => {
    expect(found(/\bsupabase[A-Za-z]*(?:\(\))?\s*\.\s*(from|rpc|storage|channel)\b/g)).toEqual([]);
  });
  it("a workspace id is never taken from a form field, the query or a request body: only from the address", () => {
    expect(found(/(?:formData|searchParams|query)\.get\(\s*["'](tenant|tenantId|tenant_id|workspace)["']\s*\)|name=["'](tenant|tenantId|tenant_id)["']/g)).toEqual([]);
  });
  it("the person's list of data exports (every workspace's copies) is always asked for ONE workspace", () => {
    const calls = found(/\blistMyExports\(([^()]*)\)/g).filter((hit) => !hit.startsWith("lib/api/"));
    expect(calls.length).toBeGreaterThan(0);
    for (const hit of calls) expect(hit, hit).toMatch(/,\s*tenantId$/);
  });
});
