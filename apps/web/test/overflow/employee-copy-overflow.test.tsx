import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }) }));
vi.mock("@/components/v2/app/ds/talk/use-talk-live", () => ({ useTalkLive: () => ({ active: false, finished: false, outcome: null, followUp: null, start: vi.fn(), end: vi.fn() }) }));

import { CopyForm } from "@/components/v2/app/employees/copy/CopyForm";
import { WhoCard } from "@/components/v2/app/employees/copy/WhoCard";
import { CallsAtOnce } from "@/components/v2/app/calls/panel/CallsAtOnce";
import { EmployeeList } from "@/components/v2/app/employees/EmployeeList";
import { EmployeePage } from "@/components/v2/app/employees/page/EmployeePage";
import { ResultsCard } from "@/components/v2/app/employees/page/ResultsCard";
import { cardNumbers } from "@/components/v2/app/phone/card-model";
import { NumberCards } from "@/components/v2/app/phone/NumberCards";
import type { BrowserVoice } from "@/components/v2/app/today/ask/browser-voice";
import { TellBox } from "@/components/v2/app/employees/page/TellBox";
import { AskVoiceContext, publishSession } from "@/components/v2/app/today/ask/ask-store";
import { appDict } from "@/i18n/app";
import type { Lang } from "@/i18n/lang";
import { parseCopyStart, parseLines } from "@/lib/api/employee-copy";
import { parseResults } from "@/lib/api/employee-results";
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
const START = parseCopyStart({ main: { id: MAIN, name: "Vijaya", gender: "female" }, language: "te", business_type: "textiles", gender: "male", names: { male: ["Arjun", "Kiran", "Suresh"], female: ["Anjali", "Priya", "Meera"] }, voices: [{ id: "te-arun", name: "Arun", gender: "male", language: "te", suggested: true }], rules: ["prices", "discounts", "refunds"] });
const LINES = parseLines({ lines: [{ id: "77777777-7777-4777-8777-777777777771", number: "+919000000001", employee_id: null, answering: false }, { id: "77777777-7777-4777-8777-777777777772", number: "+919000000002", employee_id: RAVI, answering: false }], calls_at_once: 1 });
const team = [{ id: MAIN, name: "Vijaya", isDefault: true, on: true, gender: "female" as const }, { id: RAVI, name: "Ravi", isDefault: false, on: false, gender: "male" as const }];
const made = parseEmployee({ id: NEW, name: "Arjun", role_code: "custom", status: "on", is_default: false, copy_of_main: true, voice_gender: "male", copy_rules: ["discounts"], voices: { te: "te-arun" } });
const MORE = { href: "/b/phone-number#cpn-once-h", price: 199 };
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
        <CopyForm start={START} lines={LINES} team={team} words={words} base="/b" sampleEndpoint="/s" actions={{ create: create as never, answeredBy: no, look: no }} more={MORE} />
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
  const card = (paused: "shop" | null) => <WhoCard who={{ lines: LINES, team: [...team, { id: NEW, name: "Arjun", isDefault: false, on: true, gender: "male" }], actions: { answeredBy: no, look: no }, paused, more: MORE }} words={words} base="/b" canEdit />;
  const c = render(card(null));
  take("6-numbers", lang, c.container);
  fireEvent.change(c.container.querySelectorAll("select")[0], { target: { value: NEW } });
  take("7-numbers-ask", lang, c.container);
  cleanup();
  // the Phone numbers page's own blocks, in its order
  const own = LINES.lines.map((l, i) => ({ id: l.id, number: `+91900000000${i + 1}`, display: l.display, type: i === 0 ? ("mobile" as const) : ("landline" as const), state: i === 0 ? ("calls_on" as const) : ("kyc_pending" as const), label: null, monthlyPricePaise: 49900, paidUntil: "2027-01-18T00:00:00+05:30" }));
  const p = render(
    <>
      <h1 className="m-0 mb-5 font-display text-3xl font-bold">{words["nav.phone"] ?? words["phone.title"]}</h1>
      <NumberCards words={words} cards={cardNumbers(own, [], LINES)} addHref="/b?add=1" verifyHref="/b?verify=1" locale="en-IN" fallbackPrice="₹499" proven who={{ team, mainName: "Vijaya", actions: { answeredBy: no, look: no } }} release={{ number: "+919000000001", act: no as never }} />
      <CallsAtOnce words={words} lines={{ total: 1, inUse: 0, lines: [{ n: 1, state: "open" }] } as never} owner extra={{ overview: { enabled: true, priceRupees: 199, cap: 10, numbers: 2, included: 1, total: 1, canAdd: true, extra: [] }, actions: { add: no, cancel: no, keep: no } as never, creditsHref: "/b/billing", locale: "en-IN", test: false }} />
    </>,
  );
  // (who answers is a lazy chunk; one card with its choice and its More open)
  await waitFor(() => expect(p.container.querySelectorAll('[data-part="who-change"]').length).toBeGreaterThan(0), { timeout: 4000 });
  for (const part of ["who-change", "card-more", "add-line"]) fireEvent.click(p.container.querySelector(`[data-part="${part}"]`) as HTMLElement);
  take("8-phone-numbers", lang, p.container);
  cleanup();
  take("9-numbers-paused", lang, render(card("shop")).container);
  cleanup();
  const { container: edit } = render(<CopyForm start={START} words={words} sampleEndpoint="/s" edit={{ employee: { ...made, extraInstructions: "Bulk orders" }, save: no, onSaved: () => undefined }} />);
  take("10-edit", lang, edit);
  cleanup();
  // the questions made from the job: the price and the two longest ones of the real list, one of them refused
  const topics = (JSON.parse(fs.readFileSync(path.resolve("../../packages/packs/job_questions.json"), "utf8")) as { topics: { code: string; ask: Record<Lang, string>; eg: Record<Lang, string> }[] }).topics;
  const long = topics.slice(1).sort((x, y) => y.ask[lang].length - x.ask[lang].length).slice(0, 2);
  const three = [topics[0], ...long].map((q) => ({ code: q.code, kind: q.code === "price" ? ("price" as const) : ("text" as const), question: q.ask[lang], example: q.eg[lang] }));
  const q = render(<CopyForm start={START} lines={LINES} team={team} words={words} base="/b" sampleEndpoint="/s" actions={{ create: no, answeredBy: no, look: no }} questions={{ ask: async () => three, save: async () => ({ ok: true, data: [{ code: long[0].code, saved: false, reason: "not_for_schools", calls: null }] }) }} />);
  fireEvent.change(q.container.querySelector("textarea") as HTMLTextAreaElement, { target: { value: "Admission" } });
  const box = await waitFor(() => { const el = q.container.querySelector(`[data-part="copy-q-${long[0].code}"] input`); if (!el) throw new Error("not asked yet"); return el as HTMLInputElement; }, { timeout: 4000 });
  fireEvent.change(box, { target: { value: "x" } });
  fireEvent.click(q.container.querySelector('[data-part="copy-create"]') as HTMLElement);
  await screen.findByRole("alert");
  take("11-questions", lang, q.container);
  cleanup();
  // what its calls came to: large numbers and long times
  const day = { calls_answered: 1240, visits_booked: 312, call_backs: 108, not_answered: 97, average_seconds: 725 };
  const results = parseResults({ employees: [{ employee_id: NEW, is_default: true, today: day, days_7: day, days_30: day }] });
  take("12-results", lang, render(<ResultsCard results={results[NEW]} words={words} main openCalls={() => undefined} />).container);
  cleanup();
  take("13-results-line", lang, render(<EmployeeList employees={[{ ...made, isDefault: true }]} limit={1} words={words} base="/b" actions={null} canAdd={false} results={results} lang={lang} />).container);
  cleanup();
  // "Tell Arjun what to change" on its page, with long texts
  publishSession({ live: true, phase: "idle", mode: "ask", earlier: [], finished: 0, plan: null } as never);
  const longText = "Answer wholesale buyers and ask how many sarees a shop needs every month. ".repeat(3).trim();
  const items = (["name", "voice", "greeting", "tone", "job", "never_say"] as const).map((part) => ({ part, shown: part === "tone" ? "calm_caring" : part === "never_say" ? ["freegiftwithoutanyspaceinthisverylongword", "discount"] : part === "name" ? "Arjun" : longText, fromMain: part === "greeting" }));
  const tell = render(
    <AskVoiceContext.Provider value={voice}>
      <TellBox id={NEW} name="Arjun" now={{ byChat: true, items }} words={words} />
    </AskVoiceContext.Provider>,
  );
  take("14-tell", lang, tell.container);
  cleanup();
  // the top of its page as a phone shows it: name and switch, results, what it has now, the box, and the rest folded
  const page = render(
    <AskVoiceContext.Provider value={voice}>
      <EmployeePage employee={made} words={words} lang={lang} base="/b" canEdit initialTab="overview" catalogue={null} sampleEndpoint="/s" lines={[]} takenBy={{}} actions={{ patch: no, setStatus: no, setVoice: no, setPhone: no, preview: no as never, activity: no as never }} now={{ byChat: true, items }} results={{ of: results[NEW], beside: true }} />
    </AskVoiceContext.Provider>,
  );
  take("15-page", lang, page.container);
  cleanup();
  publishSession(null);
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
    expect(shots.length).toBe(4 * 15);
  });
});
