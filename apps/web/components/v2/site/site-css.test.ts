// @vitest-environment node
/**
 * The public website loads its own small stylesheet (design/v2-site.css), not the app's (design/v2.css, 311 KB). Two things must stay true: no website page brings the app's stylesheet back, and every class a website file
 * writes that has a style in the app's stylesheet has the same style in the website's. Both are read from the import graph of the public routes, so a page that starts to use a file of another folder fails here (add an @source line).
 */
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

import { beforeAll, describe, expect, it } from "vitest";

const WEB = path.resolve(import.meta.dirname, "../../..");
const rel = (f: string) => path.relative(WEB, f);
const read = (f: string) => fs.readFileSync(f, "utf8");
const walk = (dir: string): string[] => fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(path.join(dir, e.name)) : [path.join(dir, e.name)]));

const ROUTES = [...["(legal)", "[first]", "acceptable-use", "developers", "docs", "for", "landing", "opening-soon", "questions"].flatMap((d) => walk(path.join(WEB, "app", d))), ...["page.tsx", "layout.tsx", "site-route.tsx", "not-found.tsx", "global-error.tsx"].map((f) => path.join(WEB, "app", f))].filter((f) => /\.tsx?$/.test(f) && !/\.test\./.test(f));
// the app's own constants: only the few the 404 page takes from it are the website's (named in v2-site.css with @source inline)
const APP_UI = path.join(WEB, "components/v2/app/ui.ts");

function resolved(from: string, name: string): string | null {
  const base = name.startsWith("@/") ? path.join(WEB, name.slice(2)) : name.startsWith(".") ? path.resolve(path.dirname(from), name) : null;
  return base ? (["", ".ts", ".tsx", "/index.ts", "/index.tsx"].map((x) => base + x).find((f) => fs.existsSync(f) && fs.statSync(f).isFile()) ?? null) : null;
}
/** Every file the public routes import, static or dynamic (types left out). */
function graph(): string[] {
  const seen = new Set<string>();
  const queue = [...ROUTES];
  for (let f = queue.pop(); f; f = queue.pop()) {
    if (seen.has(f)) continue;
    seen.add(f);
    if (!/\.tsx?$/.test(f)) continue;
    for (const m of read(f).replace(/import type [^;]+;/g, "").matchAll(/(?:from\s+|import\s*\(\s*|import\s+)["']([^"']+)["']/g)) {
      const to = resolved(f, m[1]);
      if (to) queue.push(to);
    }
  }
  return [...seen];
}

const req = createRequire(import.meta.url);
type Names = { classes: Set<string>; data: Set<string> };
/** The class names and the data attributes that have a rule in a stylesheet, as the build compiles it. */
async function namesOf(entry: string): Promise<Names> {
  const tailwind = req("@tailwindcss/postcss") as { default?: () => unknown } & (() => unknown);
  const postcss = createRequire(req.resolve("@tailwindcss/postcss"))("postcss") as (plugins: unknown[]) => { process: (css: string, o: { from: string }) => Promise<{ css: string }> };
  const file = path.join(WEB, "design", entry);
  const { css } = await postcss([(tailwind.default ?? tailwind)()]).process(read(file), { from: file });
  const plain = css.replace(/\/\*[\s\S]*?\*\//g, "");
  const classes = new Set([...plain.matchAll(/\.((?:\\.|[A-Za-z_-])(?:\\.|[A-Za-z0-9_-])*)/g)].map((m) => m[1].replace(/\\(.)/g, "$1")));
  // (rules that need the workspace, the billing page, the chats, a call's lines or the sign-in frame around them cannot reach a website page)
  const selectors = [...plain.matchAll(/([^{};]+)\{/g)].flatMap((m) => m[1].split(/,(?![^(]*\))/)).filter((x) => !/\[data-(ds|jobs|bill)|\[data-screen="(auth|chats)"\]|\[data-part="call-lines"\]/.test(x));
  return { classes, data: new Set(selectors.flatMap((x) => [...x.matchAll(/\[(data-[\w-]+)/g)].map((m) => m[1]))) };
}

describe("the public website's stylesheet", () => {
  const files = graph();
  let app: Names;
  let site: Names;
  beforeAll(async () => {
    [app, site] = [await namesOf("v2.css"), await namesOf("v2-site.css")];
  }, 60_000);

  it("finds the website's files", () => {
    expect(files.map(rel)).toEqual(expect.arrayContaining(["components/v2/site/v9/V9Home.tsx", "components/v2/legal/LegalFrame.tsx", "design/v2-site.css"]));
  });
  it("is the only design-v2 stylesheet a public route loads", () => {
    expect(files.map(rel).filter((f) => f === "design/v2.css" || f === "components/v2/V2Root.tsx")).toEqual([]);
  });
  it("styles every class and data attribute the website's files write that the app's stylesheet styles", () => {
    const missing = new Map<string, string>();
    for (const f of files.filter((x) => /\.tsx?$/.test(x) && /^(app|components)\//.test(rel(x)) && x !== APP_UI))
      for (const token of read(f).replace(/\/\*[\s\S]*?\*\/|^\s*\/\/.*$/gm, "").split(/[\s"'`{}<>=;]+/)) if ((app.classes.has(token) && !site.classes.has(token)) || (app.data.has(token) && !site.data.has(token))) missing.set(token, rel(f));
    expect([...missing]).toEqual([]);
  });
  it("styles the classes the shared 404 page takes from the app's constants", async () => {
    const ui = (await import("@/components/v2/app/ui")) as unknown as Record<string, string>;
    const used = ["app/not-found.tsx", "components/v2/app/robust/ProblemView.tsx"].flatMap((f) => (/import \{([^}]+)\} from "[^"]*\/ui"/.exec(read(path.join(WEB, f)))?.[1] ?? "").split(",").map((s) => s.trim()).filter(Boolean));
    expect(used.length).toBeGreaterThan(3);
    expect(used.flatMap((name) => ui[name].split(" ")).filter((c) => !site.classes.has(c))).toEqual([]);
  });
  it("is well under half of the app's", () => {
    expect(site.classes.size).toBeLessThan(app.classes.size / 2);
  });
});
