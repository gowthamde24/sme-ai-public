import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }) }));
vi.mock("@/components/v2/app/ds/talk/use-talk-live", () => ({ useTalkLive: () => ({ active: false, finished: false, outcome: null, followUp: null, start: vi.fn(), end: vi.fn() }) }));

import { CopyForm } from "@/components/v2/app/employees/copy/CopyForm";
import { NumbersList } from "@/components/v2/app/employees/copy/NumbersList";
import { Card } from "@/components/v2/app/employees/page/shared";
import type { BrowserVoice } from "@/components/v2/app/today/ask/browser-voice";
import { AskVoiceContext } from "@/components/v2/app/today/ask/ask-store";
import { appDict } from "@/i18n/app";
import type { Lang } from "@/i18n/lang";
import { parseCopyStart, parseLines } from "@/lib/api/employee-copy";
import { parseEmployee } from "@/lib/api/employees";

/**
 * No sideways overflow at 360, 390 and 1280 px, in the four languages, for every state of "New AI employee" (EMPLOYEE_COPY) and "Who answers which number": the same way as tell-phone-overflow.test.tsx (the real components, a real headless Chromium,
 * the app's own stylesheet). Skipped where there is no Chromium. `SHOTS=<folder>` also writes the pictures (made-up data).
 */
const CACHE = path.join(os.homedir(), "Library", "Caches", "ms-playwright");
function chromiumPath(): string | null {
  if (process.env.CHROMIUM_PATH && fs.existsSync(process.env.CHROMIUM_PATH)) return process.env.CHROMIUM_PATH;
  try {
    for (const d of fs.readdirSync(CACHE).filter((x) => x.startsWith("chromium_headless_shell-")).sort().reverse())
      for (const sub of fs.readdirSync(path.join(CACHE, d)).filter((x) => x.startsWith("chrome-headless-shell"))) {
        const bin = path.join(CACHE, d, sub, "chrome-headless-shell");
        if (fs.existsSync(bin)) return bin;
      }
  } catch {
    // no cache folder: no browser
  }
  return null;
}
const BROWSER = chromiumPath();

const MAIN = "66666666-6666-4666-8666-666666666666";
const NEW = "11111111-2222-4333-8444-555555555555";
const RAVI = "55555555-5555-4555-8555-555555555555";
const START = parseCopyStart({ main: { id: MAIN, name: "Vijaya" }, language: "te", business_type: "textiles", gender: "male", names: { male: ["Arjun", "Kiran", "Suresh"], female: ["Anjali", "Priya", "Meera"] }, voices: [{ id: "te-arun", name: "Arun", gender: "male", language: "te", suggested: true }], rules: ["prices", "discounts", "refunds"] });
const LINES = parseLines({ lines: [{ id: "77777777-7777-4777-8777-777777777771", number: "+919000000001", employee_id: null, answering: false }, { id: "77777777-7777-4777-8777-777777777772", number: "+919000000002", employee_id: RAVI, answering: false }], calls_at_once: 1 });
const team = [{ id: MAIN, name: "Vijaya", isDefault: true, on: true }, { id: RAVI, name: "Ravi", isDefault: false, on: false }];
const made = parseEmployee({ id: NEW, name: "Arjun", role_code: "custom", status: "on", is_default: false });
const no = async () => ({ ok: false as const, error: "unavailable" as const });

type Shot = { name: string; lang: Lang; html: string };
const DOC = (s: Shot, css: string) =>
  `<!doctype html><html lang="${s.lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>${css}</style></head><body style="margin:0"><div data-ui="v2" data-ds="6" data-jobs="1" data-theme="light" lang="${s.lang}"><main class="mx-auto w-full max-w-[1200px] px-4 pb-28 pt-6 md:px-8 md:py-6">${s.html}</main></div></body></html>`;
const shots: Shot[] = [];
/** The HTML as a person sees it: what is typed, chosen and ticked is a property, not an attribute, so it is written into the markup first. */
function take(name: string, lang: Lang, container: HTMLElement) {
  container.querySelectorAll("input").forEach((i) => (i.type === "radio" || i.type === "checkbox" ? i.toggleAttribute("checked", i.checked) : i.setAttribute("value", i.value)));
  container.querySelectorAll("textarea").forEach((a) => (a.textContent = a.value));
  container.querySelectorAll("option").forEach((o) => o.toggleAttribute("selected", o.selected));
  shots.push({ name, lang, html: container.innerHTML });
}
async function draw(lang: Lang) {
  const words = appDict(lang) as Record<string, string>;
  const voice = { language: lang, words: {} } as unknown as BrowserVoice;
  const form = (create: () => Promise<unknown>) =>
    render(
      <AskVoiceContext.Provider value={voice}>
        <h1 className="m-0 mb-5 font-display text-3xl font-bold">{words["emp.new"]}</h1>
        <CopyForm start={START} lines={LINES} team={team} words={words} base="/b" sampleEndpoint="/s" actions={{ create: create as never, answeredBy: no, look: no }} />
      </AskVoiceContext.Provider>,
    );
  const a = form(async () => ({ ok: true, data: made }));
  const part = (p: string) => a.container.querySelector(`[data-part="${p}"]`) as HTMLElement;
  take("1-form", lang, a.container);
  const ex = part("copy-examples").querySelectorAll("button");
  fireEvent.click(ex[0]);
  fireEvent.click(ex[2]);
  fireEvent.click(a.container.querySelectorAll('input[type="checkbox"]')[1]);
  const word = a.container.querySelector("[data-part=copy-step-3] input:not([type=checkbox])") as HTMLInputElement;
  fireEvent.change(word, { target: { value: "guarantee" } });
  fireEvent.keyDown(word, { key: "Enter" });
  take("2-form-filled", lang, a.container);
  fireEvent.click(part("copy-create"));
  await screen.findByRole("heading", { level: 2, name: words["emp.copy.ready"].replace("{name}", "Arjun") });
  take("3-ready", lang, a.container);
  fireEvent.click(a.container.querySelectorAll('[data-part="who-let"]')[0]);
  take("4-ready-ask", lang, a.container);
  cleanup();
  const b = form(no);
  fireEvent.click(b.container.querySelector('[data-part="copy-create"]') as HTMLElement);
  await screen.findByRole("alert");
  take("5-form-lost-answer", lang, b.container);
  cleanup();
  const c = render(
    <Card title={words["emp.copy.who.h"]} desc={words["emp.copy.who.d"].replace("{main}", "Vijaya")}>
      <NumbersList first={LINES} team={[...team, { id: NEW, name: "Arjun", isDefault: false, on: true }]} mainName="Vijaya" words={words} canEdit actions={{ answeredBy: no, look: no }} />
    </Card>,
  );
  take("6-numbers", lang, c.container);
  fireEvent.change(c.container.querySelectorAll("select")[0], { target: { value: NEW } });
  take("7-numbers-ask", lang, c.container);
  cleanup();
}
beforeAll(async () => {
  for (const lang of ["en", "te", "hi", "kn"] as const) await draw(lang);
}, 60_000);
afterAll(cleanup);

describe("no sideways overflow: New AI employee, Who answers which number", () => {
  it.skipIf(BROWSER === null)(
    "at 360, 390 and 1280 px in the four languages",
    async () => {
      const { default: postcss } = await import("postcss");
      const { default: tailwind } = await import("@tailwindcss/postcss");
      const entry = path.resolve("design/v2.css");
      const css = (await postcss([tailwind({ base: process.cwd() })]).process(fs.readFileSync(entry, "utf8"), { from: entry })).css;
      const { chromium } = await import("playwright-core");
      const browser = await chromium.launch({ executablePath: BROWSER as string });
      const bad: string[] = [];
      try {
        const page = await browser.newPage();
        for (const width of [360, 390, 1280]) {
          await page.setViewportSize({ width, height: 900 });
          for (const shot of shots) {
            await page.setContent(DOC(shot, css), { waitUntil: "load" });
            const found = await page.evaluate(() => {
              const vw = window.innerWidth;
              const out: string[] = [];
              if (document.documentElement.scrollWidth > vw + 1) out.push(`page scrolls sideways (${document.documentElement.scrollWidth} > ${vw})`);
              for (const el of Array.from(document.querySelectorAll("main *"))) {
                const r = el.getBoundingClientRect();
                if (r.width > 0 && r.right > vw + 1) out.push(`${el.tagName.toLowerCase()} "${(el.textContent ?? "").slice(0, 40)}" ends at ${Math.round(r.right)}`);
                if (out.length > 3) break;
              }
              return out;
            });
            if (found.length > 0) bad.push(`${shot.name}/${shot.lang} at ${width}: ${found.join("; ")}`);
            if (process.env.SHOTS && width !== 360 && (width === 390 || shot.lang === "en")) await page.screenshot({ path: path.join(process.env.SHOTS, `${shot.name}-${shot.lang}-${width === 390 ? "phone" : "desktop"}.png`), fullPage: true });
          }
        }
      } finally {
        await browser.close();
      }
      expect(bad).toEqual([]);
    },
    180_000,
  );
  it("has drawn every state it measures", () => {
    expect(shots.length).toBe(4 * 7);
  });
});
