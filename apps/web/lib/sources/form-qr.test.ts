import fs from "node:fs";
import path from "node:path";

import qrcode from "qrcode-generator";
import { describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ website: vi.fn() }));
vi.mock("@/lib/api/source-cards", async (orig) => ({ ...(await orig<typeof import("@/lib/api/source-cards")>()), getWebsite: (...a: unknown[]) => api.website(...a) }));

import { formQr } from "./form-qr";
import { liveApi } from "./server";

const LINK = "https://api.example.test/v1/lead-intake/abcdefabcdefabcdefabcdef/form";

/** The dark squares the path paints, as rows of 0 and 1 (every move is `M<x> <y>h<n>v1h-<n>z`). */
function painted(qr: { size: number; path: string }): string[] {
  const rows = Array.from({ length: qr.size }, () => Array<string>(qr.size).fill("0"));
  const moves = [...qr.path.matchAll(/M(\d+) (\d+)h(\d+)v1h-(\d+)z/g)];
  expect(moves.map((m) => m[0]).join("")).toBe(qr.path); // nothing else is in it
  for (const [, x, y, n, back] of moves) {
    expect(back).toBe(n);
    for (let i = 0; i < Number(n); i++) rows[Number(y)][Number(x) + i] = "1";
  }
  return rows.map((r) => r.join(""));
}
/** The library's own squares for a text, with the empty border of four. */
function expected(text: string): string[] {
  const code = qrcode(0, "M");
  code.addData(text);
  code.make();
  const n = code.getModuleCount();
  const dark = (r: number, c: number) => r >= 0 && c >= 0 && r < n && c < n && code.isDark(r, c);
  return Array.from({ length: n + 8 }, (_, r) => Array.from({ length: n + 8 }, (_, c) => (dark(r - 4, c - 4) ? "1" : "0")).join(""));
}

describe("formQr", () => {
  it("holds exactly the link, with four empty modules around it", () => {
    const qr = formQr(LINK);
    expect(qr).not.toBeNull();
    const got = painted(qr!);
    expect(got).toEqual(expected(LINK));
    expect(got).not.toEqual(expected(`${LINK}/`)); // one character more is another code
    for (const edge of [...got.slice(0, 4), ...got.slice(-4)]) expect(edge).not.toContain("1");
    for (const row of got) expect(row.slice(0, 4) + row.slice(-4)).toBe("00000000");
  });
  it("no code without a link, for anything but https, for a link with odd characters, or for one too long", () => {
    for (const bad of [null, "", "http://example.test/form", "javascript:alert(1)", "HTTPS//x", "https://", "https://example.test/a b", "https://example.test/ఫారం", ` ${LINK}`, `https://example.test/${"a".repeat(3000)}`]) expect(formQr(bad), String(bad).slice(0, 40)).toBeNull();
  });
  it("the live answer of the website form carries it, made from the API's link", async () => {
    api.website.mockResolvedValueOnce({ snippet: "S", formLink: LINK, webhookUrl: null }).mockResolvedValueOnce({ snippet: "S", formLink: null, webhookUrl: null });
    expect(await liveApi("tok", "T").website()).toEqual({ ok: true, data: { snippet: "S", formLink: LINK, webhookUrl: null, qr: formQr(LINK) } });
    expect(await liveApi("tok", "T").website()).toMatchObject({ ok: true, data: { formLink: null, qr: null } });
  });
  it("the encoder stays on the server: only form-qr.ts imports it, and only server.ts imports form-qr.ts", () => {
    const web = path.resolve(__dirname, "../..");
    const files = (dir: string): string[] => fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? files(path.join(dir, e.name)) : /\.tsx?$/.test(e.name) && !/\.test\./.test(e.name) ? [path.join(dir, e.name)] : []));
    const users = (what: RegExp) => ["app", "components", "lib", "i18n", "design"].flatMap((d) => files(path.join(web, d))).filter((f) => what.test(fs.readFileSync(f, "utf8"))).map((f) => path.relative(web, f));
    expect(users(/["']qrcode-generator["']/)).toEqual(["lib/sources/form-qr.ts"]);
    expect(users(/["'][^"']*\/form-qr["']/)).toEqual(["lib/sources/server.ts"]);
    expect(users(/["'][^"']*sources\/server["']/).filter((f) => /^\s*["']use client["']/.test(fs.readFileSync(path.join(web, f), "utf8")))).toEqual([]);
  });
});
