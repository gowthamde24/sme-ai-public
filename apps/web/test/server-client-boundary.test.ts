import fs from "node:fs";
import path from "node:path";
import ts from "typescript";
import { describe, expect, it } from "vitest";

/**
 * A server component may hand a client component data and SERVER ACTIONS, never a function it makes itself (an inline arrow, a function expression, a closure): React refuses it at render time with "Functions cannot be passed directly to Client Components"
 * and the page shows "Something went wrong" (staging 00272 on Billing, 00394 on Connect, 6 Dec 2026). Unit tests render everything on the client side and cannot see that boundary, so this reads the code instead: in every file WITHOUT "use client", no
 * prop of an imported CLIENT component (a file with "use client") may be an inline function. `x.bind(null, id)` (a server action with its first argument) and a plain reference to an imported action are fine.
 */
const WEB = path.resolve(__dirname, "..");
const ROOTS = ["app", "components"].map((d) => path.join(WEB, d));
const skip = (f: string) => /\.(test|spec)\.tsx?$/.test(f) || /[\\/](node_modules|\.next)[\\/]/.test(f);
const walk = (dir: string): string[] =>
  fs.existsSync(dir) ? fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.name.startsWith(".") || e.name === "node_modules" ? [] : e.isDirectory() ? walk(path.join(dir, e.name)) : /\.tsx$/.test(e.name) && !skip(path.join(dir, e.name)) ? [path.join(dir, e.name)] : [])) : [];

/** The file starts with the "use client" directive (leading blank space and comments allowed): a plain scan, no regular expression over the whole text. */
const isClient = (source: string): boolean => {
  let i = 0;
  for (;;) {
    while (i < source.length && /\s/.test(source[i])) i++;
    if (source.startsWith("/*", i)) {
      const end = source.indexOf("*/", i + 2);
      if (end < 0) return false;
      i = end + 2;
    } else if (source.startsWith("//", i)) {
      const end = source.indexOf("\n", i);
      if (end < 0) return false;
      i = end + 1;
    } else break;
  }
  return source.startsWith('"use client"', i) || source.startsWith("'use client'", i);
};
const resolve = (from: string, spec: string): string | null => {
  const base = spec.startsWith("@/") ? path.join(WEB, spec.slice(2)) : spec.startsWith(".") ? path.resolve(path.dirname(from), spec) : null;
  if (!base) return null;
  for (const c of [`${base}.tsx`, `${base}.ts`, path.join(base, "index.tsx"), base]) if (fs.existsSync(c) && fs.statSync(c).isFile()) return c;
  return null;
};

/** The offences of one file: `file:line <Tag prop>`. */
export function inlineFunctionProps(file: string, source: string): string[] {
  if (isClient(source)) return []; // a client file may pass functions to other client parts
  const sf = ts.createSourceFile(file, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const clientNames = new Set<string>();
  for (const s of sf.statements) {
    if (!ts.isImportDeclaration(s) || !ts.isStringLiteral(s.moduleSpecifier) || !s.importClause) continue;
    const target = resolve(file, s.moduleSpecifier.text);
    if (!target || !isClient(fs.readFileSync(target, "utf8"))) continue;
    const c = s.importClause;
    if (c.name) clientNames.add(c.name.text);
    if (c.namedBindings && ts.isNamedImports(c.namedBindings)) for (const e of c.namedBindings.elements) clientNames.add(e.name.text);
  }
  if (clientNames.size === 0) return [];
  const out: string[] = [];
  const visit = (n: ts.Node) => {
    if (ts.isJsxOpeningElement(n) || ts.isJsxSelfClosingElement(n)) {
      const tag = n.tagName.getText();
      if (clientNames.has(tag)) {
        for (const a of n.attributes.properties) {
          if (!ts.isJsxAttribute(a) || !a.initializer || !ts.isJsxExpression(a.initializer) || !a.initializer.expression) continue;
          const e = a.initializer.expression;
          if (ts.isArrowFunction(e) || ts.isFunctionExpression(e)) out.push(`${path.relative(WEB, file)}:${sf.getLineAndCharacterOfPosition(a.getStart()).line + 1} <${tag} ${a.name.getText()}>`);
        }
      }
    }
    ts.forEachChild(n, visit);
  };
  visit(sf);
  return out;
}

describe("a server component passes a client component data and server actions, never a function of its own", () => {
  it("knows a 'use client' file by its first statement, after comments, and not by the word elsewhere", () => {
    expect(isClient('"use client";\nexport const a = 1;')).toBe(true);
    expect(isClient("/* a note */\n// another\n'use client'\nexport const a = 1;")).toBe(true);
    expect(isClient('export const a = "use client";')).toBe(false);
    expect(isClient("/* unfinished")).toBe(false);
    expect(isClient("/*".repeat(5000) + "*/".repeat(10))).toBe(false); // many openers: still instant (the old pattern backtracked)
  });
  it("the checker sees an inline arrow (the Connect page's calendar closure) and lets a bound server action through", () => {
    const client = path.join(WEB, "components/v2/app/connect/OauthButton.tsx"); // a real client file
    const bad = `import { OauthButton } from "@/components/v2/app/connect/OauthButton";\nexport const A = ({ start }: { start: () => void }) => <OauthButton tool="x" start={() => start()} />;`;
    const good = `import { OauthButton } from "@/components/v2/app/connect/OauthButton";\nexport const A = ({ start }: { start: () => void }) => <OauthButton tool="x" start={start} />;`;
    expect(fs.existsSync(client)).toBe(true);
    const file = path.join(WEB, "components/v2/app/connect/__probe.tsx");
    expect(inlineFunctionProps(file, bad)).toEqual([`components/v2/app/connect/__probe.tsx:2 <OauthButton start>`]);
    expect(inlineFunctionProps(file, good)).toEqual([]);
    expect(inlineFunctionProps(file, `"use client";\n${bad}`)).toEqual([]); // a client file is free to
  });
  it("no server file of the app or its components passes an inline function to a client component", () => {
    const offences = ROOTS.flatMap(walk).flatMap((f) => inlineFunctionProps(f, fs.readFileSync(f, "utf8")));
    expect(offences).toEqual([]);
  });
});
