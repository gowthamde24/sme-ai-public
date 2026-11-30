import fs from "node:fs";
import path from "node:path";
import ts from "typescript";
import { describe, expect, it } from "vitest";

/**
 * The app's utility classes are `!important` (design/v2.css), so `hidden={…}` does NOT hide an element that also has a display class: the class wins. This was the AI employee page showing every tab's
 * content one under another (owner, 30 Nov 2026). jsdom has no stylesheet, so ordinary tests cannot see it; this one reads the source. Write the class conditionally: `className={open ? "flex …" : "hidden"}`.
 */
const WEB = path.resolve(__dirname, "..");
const DISPLAY = /(?<![\w:-])(flex|grid|block|inline-flex|inline-block|inline-grid|table|contents|inline)(?![\w-])/;
const walk = (dir: string): string[] =>
  fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.name === "node_modules" || e.name.startsWith(".") ? [] : e.isDirectory() ? walk(path.join(dir, e.name)) : /\.tsx$/.test(e.name) && !/\.test\./.test(e.name) ? [path.join(dir, e.name)] : []));

function offenders(file: string, source: string): string[] {
  const sf = ts.createSourceFile(file, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const out: string[] = [];
  const visit = (node: ts.Node) => {
    if (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) {
      const attrs = node.attributes.properties.filter(ts.isJsxAttribute);
      const hidden = attrs.find((a) => a.name.getText() === "hidden");
      const cls = attrs.find((a) => a.name.getText() === "className")?.initializer?.getText() ?? "";
      // a class that switches to "hidden" itself is right
      if (hidden && DISPLAY.test(cls) && !/["'`]hidden["'`]/.test(cls)) out.push(`${path.relative(WEB, file)}:${sf.getLineAndCharacterOfPosition(node.pos).line + 1}`);
    }
    ts.forEachChild(node, visit);
  };
  visit(sf);
  return out;
}

describe("the hidden attribute", () => {
  it("is never beaten by a display class on the same element", () => {
    expect([...walk(path.join(WEB, "components")), ...walk(path.join(WEB, "app"))].flatMap((f) => offenders(f, fs.readFileSync(f, "utf8")))).toEqual([]);
  });
  it("the check sees the mistake and accepts the right way", () => {
    expect(offenders("a.tsx", 'export const A = () => <div hidden={x} className="flex gap-4" />;')).toHaveLength(1);
    expect(offenders("a.tsx", 'export const A = () => <div hidden={x} className={x ? "hidden" : "flex gap-4"} />;')).toEqual([]);
    expect(offenders("a.tsx", 'export const A = () => <div hidden={x} className="gap-4 sm:flex" />;')).toEqual([]);
  });
});
