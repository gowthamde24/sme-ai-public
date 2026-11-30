import fs from "node:fs";
import path from "node:path";
import { cleanup, render } from "@testing-library/react";
import ts from "typescript";
import { afterEach, describe, expect, it } from "vitest";

import { StatusSwitch } from "@/components/v2/app/ds/StatusSwitch";

/**
 * A switch's knob stays inside its track (owner's screenshot, 30 Nov 2026: the white knob sat to the RIGHT of the green track, over the "O" of "On"). jsdom has no layout, so the geometry is checked from the
 * classes: a knob that is `absolute` must say where it starts (a button centres its content here, so "no left" means "from the middle"), and the shared switch's numbers must fit its track.
 */
const WEB = path.resolve(__dirname, "..");
afterEach(cleanup);

const walk = (dir: string): string[] =>
  fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.name === "node_modules" || e.name.startsWith(".") ? [] : e.isDirectory() ? walk(path.join(dir, e.name)) : /\.tsx$/.test(e.name) && !/\.test\./.test(e.name) ? [path.join(dir, e.name)] : []));
const ANCHOR = /(?<![\w-])(left|right|start|end|inset|inset-x)-(?!y-)/;

/** Every `absolute` element inside an element with role="switch" whose class gives it no horizontal start. */
function loose(file: string, source: string): string[] {
  const sf = ts.createSourceFile(file, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const out: string[] = [];
  const attr = (n: ts.JsxOpeningElement | ts.JsxSelfClosingElement, name: string) => n.attributes.properties.filter(ts.isJsxAttribute).find((a) => a.name.getText() === name)?.initializer?.getText() ?? "";
  const visit = (node: ts.Node, inSwitch: boolean) => {
    let inside = inSwitch;
    if (ts.isJsxElement(node) || ts.isJsxSelfClosingElement(node)) {
      const open = ts.isJsxElement(node) ? node.openingElement : node;
      const cls = attr(open, "className");
      if (inSwitch && /(?<![\w:-])absolute(?![\w-])/.test(cls) && !ANCHOR.test(cls)) out.push(`${path.relative(WEB, file)}:${sf.getLineAndCharacterOfPosition(open.pos).line + 1}`);
      if (attr(open, "role").includes("switch")) inside = true;
    }
    ts.forEachChild(node, (c) => visit(c, inside));
  };
  visit(sf, false);
  return out;
}

describe("every switch of the app", () => {
  it("no knob is placed without a horizontal start", () => {
    expect([...walk(path.join(WEB, "components")), ...walk(path.join(WEB, "app"))].flatMap((f) => loose(f, fs.readFileSync(f, "utf8")))).toEqual([]);
  });
  it("the check catches the fault it was written for", () => {
    const bad = 'export const A = () => <button role="switch"><span aria-hidden="true" className="relative h-6 w-11"><span className="absolute top-0.5 size-5 translate-x-[22px]" /></span></button>;';
    expect(loose("a.tsx", bad)).toHaveLength(1);
    expect(loose("a.tsx", bad.replace("absolute top-0.5", "absolute left-0 top-0.5"))).toEqual([]);
  });
  it("the job switch (drawn by CSS) starts its knob at the track's start and moves it no further than the track allows", () => {
    const css = fs.readFileSync(path.join(WEB, "design/jobs.css"), "utf8");
    const px = (re: RegExp) => Number(css.match(re)?.[1]);
    const track = px(/\.jb-switch \{[^}]*?inline-size: (\d+)px/);
    const knob = px(/\.jb-switch::after \{[^}]*?inline-size: (\d+)px/);
    const start = px(/\.jb-switch::after \{[^}]*?inset-inline-start: (\d+)px/);
    const move = px(/\.jb-switch\[data-on\]::after \{ transform: translateX\((\d+)px\)/);
    expect([track, knob, start, move].every(Number.isFinite)).toBe(true);
    expect(start + move + knob).toBeLessThanOrEqual(track - 2);
  });
  it.each([true, false])("the shared On/Off switch: the knob's start, move and size fit inside the 44 px track with 2 px to spare (on: %s)", (on) => {
    const { container } = render(<StatusSwitch on={on} label="Quick responder" onText="On" offText="Off" onChange={() => undefined} />);
    const knob = container.querySelector('[data-part="switch-knob"]') as HTMLElement;
    const track = knob.parentElement as HTMLElement;
    const spacing = (el: HTMLElement, prefix: string) => {
      const m = el.className.match(new RegExp(`(?<![\\w-])${prefix}-(\\[(\\d+)px\\]|[\\d.]+)(?![\\w-])`));
      return m ? (m[2] ? Number(m[2]) : Number(m[1]) * 4) : NaN;
    };
    const width = spacing(track, "w");
    const size = spacing(knob, "size");
    const from = spacing(knob, "left") + spacing(knob, "translate-x");
    expect([width, size]).toEqual([44, 20]);
    expect(from).toBe(on ? 22 : 2);
    expect(from).toBeGreaterThanOrEqual(2);
    expect(from + size).toBeLessThanOrEqual(width - 2);
    // the word is a separate box after the track, with the button's own gap
    expect(track.nextElementSibling).toHaveTextContent(on ? "On" : "Off");
    expect(container.querySelector("button")?.className).toContain("gap-2");
  });
});
