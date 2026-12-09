import sampleTitles from "@/lib/site/sample-titles.json";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { siteT } from "@/i18n/site";
import { SITE_LANGS } from "@/i18n/site-lang";
import { parseSampleManifest, sampleCalls } from "@/lib/site/sample-calls";
import { clock, linesAt, type SampleCall } from "@/lib/site/sample-calls-types";

vi.mock("./lazy", async () => ({ SampleCallsLazy: (await import("./samples")).SampleCallsClient }));

import { V9SampleCalls } from "./SampleCalls";
import { SampleCallsClient, type SampleWords } from "./samples";

const entry = (id: string, over: Record<string, unknown> = {}) => ({ id, card: "textile", language: "te", title: { en: "A saree shop answers a call", te: "చీరల షాప్ కాల్ ఎత్తింది" }, file: `${id}.mp3`, seconds: 52.4, transcript: [{ who: "customer", start_s: 5, end_s: 9, text: "హలో" }, { who: "assistant", start_s: 0.4, end_s: 5.4, text: "నమస్కారం" }, { who: "assistant", start_s: 8, end_s: 8.6, text: "హా." }], ...over });
const manifest = (...samples: unknown[]) => ({ version: 1, samples });
const here = () => true;

describe("the manifest", () => {
  it("keeps good entries, lines in start order", () => {
    const [s] = parseSampleManifest(manifest(entry("saree-shop-te")), here);
    expect(s).toMatchObject({ id: "saree-shop-te", language: "te", src: "/samples/saree-shop-te.mp3", seconds: 52.4 });
    expect(s.lines.map((l) => l.start)).toEqual([0.4, 5, 8]);
  });
  it("drops an entry whose file is not there, or that is wrong in any way (no half transcript, no path outside the folder)", () => {
    expect(parseSampleManifest(manifest(entry("a"), entry("b")), (f) => f === "b.mp3").map((s) => s.id)).toEqual(["b"]);
    const bad = [{ file: "../secret.mp3" }, { file: "https://x.test/a.mp3" }, { file: "a.wav" }, { id: "A B" }, { language: "fr" }, { seconds: 0 }, { seconds: "52" }, { card: "other", title: { te: "x" } }, { card: undefined, title: undefined }, { transcript: [] }, { transcript: [{ who: "owner", start_s: 0, end_s: 1, text: "x" }] }, { transcript: [{ who: "assistant", start_s: 2, end_s: 1, text: "x" }] }, { transcript: [{ who: "assistant", start_s: 0, end_s: 1, text: " " }] }];
    for (const over of bad) expect(parseSampleManifest(manifest(entry("a", over)), here), JSON.stringify(over)).toEqual([]);
    for (const json of [null, [], {}, { version: 2, samples: [entry("a")] }, { version: 1 }]) expect(parseSampleManifest(json, here)).toEqual([]);
    expect(parseSampleManifest(manifest(entry("a"), entry("a")), here)).toHaveLength(1);
  });
  it("keeps an entry without an English title only when its kind is one the website can name, and names it in the page's language", () => {
    const untitled = parseSampleManifest(manifest(entry("a", { title: undefined }), entry("b", { card: "clinic", title: { te: "క్లినిక్ కాల్" } })), here);
    expect(untitled.map((e) => [e.id, e.card])).toEqual([["a", "textile"], ["b", "clinic"]]);
    for (const lang of ["en", "te"] as const) {
      const t = siteT(lang);
      const out = renderToStaticMarkup(<V9SampleCalls t={t} lang={lang} samples={untitled} />);
      expect(out, lang).toContain(t("v9.smp.card.textile"));
      expect(out, lang).toContain(lang === "te" ? "క్లినిక్ కాల్" : t("v9.smp.card.clinic"));
      expect(out, lang).not.toMatch(/v9\.smp\./);
    }
  });
  it("is read only with SAMPLE_CALLS=1; no folder, no manifest or a broken one is simply nothing", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "samples-"));
    fs.writeFileSync(path.join(dir, "manifest.json"), JSON.stringify(manifest(entry("a"), entry("gone"))));
    fs.writeFileSync(path.join(dir, "a.mp3"), "x");
    for (const flag of [undefined, "", "0", "mock", "true"]) expect(sampleCalls(flag as string, dir)).toEqual([]);
    expect(sampleCalls("1", dir).map((s) => s.id)).toEqual(["a"]);
    expect(sampleCalls("1", path.join(dir, "nowhere"))).toEqual([]);
    fs.writeFileSync(path.join(dir, "manifest.json"), "{broken");
    expect(sampleCalls("1", dir)).toEqual([]);
    fs.rmSync(dir, { recursive: true, force: true });
  });
  it("the audio and the manifest cannot be committed by accident (the repository is public, and public/ is served to anybody)", () => {
    const web = path.resolve(__dirname, "../../../..");
    for (const file of ["public/samples/saree-shop-te.mp3", "public/samples/manifest.json"]) expect(() => execFileSync("git", ["check-ignore", "-q", file], { cwd: web }), file).not.toThrow();
    expect(execFileSync("git", ["ls-files", "public/samples"], { cwd: web }).toString().trim()).toBe("public/samples/.gitignore");
  });
  it("marks the lines being said (two may overlap), and the last one said in a pause", () => {
    const lines = [{ start: 0, end: 5 }, { start: 4, end: 4.5 }, { start: 8, end: 9 }].map((l) => ({ ...l, who: "assistant" as const, text: "x" }));
    expect(linesAt(lines, 4.2)).toEqual([0, 1]);
    expect(linesAt(lines, 6)).toEqual([1]);
    expect(linesAt(lines, 8)).toEqual([2]);
    expect(linesAt(lines.slice(2), 1)).toEqual([]);
    expect([clock(0), clock(52.4), clock(61)]).toEqual(["0:00", "0:52", "1:01"]);
  });
});

type Made = { src: string; preload: string; currentTime: number; play: ReturnType<typeof vi.fn>; pause: ReturnType<typeof vi.fn>; ontimeupdate: (() => void) | null; onended: (() => void) | null; onerror: (() => void) | null };
const made: Made[] = [];
beforeEach(() => {
  made.length = 0;
  vi.stubGlobal("Audio", class { src = ""; preload = ""; currentTime = 0; play = vi.fn(async () => undefined); pause = vi.fn(); ontimeupdate = null; onended = null; onerror = null; constructor() { made.push(this as unknown as Made); } });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const WORDS: SampleWords = { groupIn: "Calls your assistant answers", groupOut: "Calling your leads: coming soon", groupOutNote: "Not available yet.", tagIn: "Inbound", tagOut: "Outbound · planned", langAria: "Language", langAll: "All languages", none: "No samples in {language} yet.", soonH: "Coming soon: not available for live calls yet", tagDraft: "Draft", soonNote: "Draft sample. {language} is not available for live calls yet.", prev: "Previous sample", next: "Next sample", dot: "Sample {n} of {total}", voices: "{first} and {second}: voices you can choose in Stack19.", voicesTuned: "{first} and {second}: voices you can choose in Stack19, tuned by Stack19 for delivery, pace, greeting style and background sound.", play: "Play", pause: "Pause", seek: "Position in the recording", time: "{at} of {total}", show: "Read the words", hide: "Hide the words", label: "Sample. Both voices are AI.", failed: "Could not play.", who: { assistant: "Assistant (AI)", customer: "Customer (AI voice, made up)" } };
const two = () => parseSampleManifest(manifest(entry("a"), entry("b", { language: "en", title: { en: "An English call" } })), here);
const played = () => parseSampleManifest(manifest(entry("a"), entry("b", { title: { en: "A second call" } })), here) as unknown as SampleCall[]; // two in one language: the selector shows one language at a time // (what the player gets: every title filled in, as these entries' are)

describe("the players", () => {
  it("each is labelled as a sample; nothing is made or fetched before Play, and there is no volume control", () => {
    const { container } = render(<SampleCallsClient samples={played()} words={WORDS} titleLang="en" />);
    expect(made).toHaveLength(0);
    expect(screen.getAllByText("Sample. Both voices are AI.")).toHaveLength(2);
    expect(container.querySelector("audio")).toBeNull();
    expect(screen.getAllByRole("slider")).toHaveLength(2); // the position bar only
    for (const s of screen.getAllByRole("slider")) expect(s).toHaveAccessibleName(/^Position in the recording/);
  });
  it("one element plays one sample at a time, from the ready file, only after a press; the bar moves and seeks", () => {
    render(<SampleCallsClient samples={played()} words={WORDS} titleLang="en" />);
    const [first, second] = screen.getAllByRole("button", { name: /^Play:/ });
    fireEvent.click(first);
    expect(made).toHaveLength(1);
    expect(made[0]).toMatchObject({ src: "/samples/a.mp3", preload: "none" });
    expect(made[0].play).toHaveBeenCalledTimes(1);
    made[0].currentTime = 8.2;
    act(() => made[0].ontimeupdate!());
    const bar = screen.getByRole("slider", { name: /A saree shop/ });
    expect(bar).toHaveAttribute("aria-valuetext", "0:08 of 0:52");
    fireEvent.change(bar, { target: { value: "5" } });
    expect(made[0].currentTime).toBe(5);
    fireEvent.click(second);
    expect(made).toHaveLength(1);
    expect(made[0].src).toBe("/samples/b.mp3");
    expect(screen.getAllByRole("button", { name: /^Pause:/ })).toHaveLength(1);
    expect(screen.getByRole("slider", { name: /A saree shop/ })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: /^Pause:/ }));
    expect(screen.queryByRole("button", { name: /^Pause:/ })).toBeNull();
  });
  it("shows the words on request with the line being heard marked, in the sample's own language", () => {
    render(<SampleCallsClient samples={played()} words={WORDS} titleLang="te" />);
    const card = document.querySelector('[data-sample="a"]') as HTMLElement;
    expect(within(card).getByRole("heading")).toHaveTextContent("చీరల షాప్ కాల్ ఎత్తింది");
    const more = within(card).getByRole("button", { name: "Read the words" });
    expect(more).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(more);
    fireEvent.click(within(card).getByRole("button", { name: /^Play:/ }));
    made[0].currentTime = 8.3;
    act(() => made[0].ontimeupdate!());
    const lines = [...card.querySelectorAll("ol li")];
    expect(lines.map((l) => l.getAttribute("aria-current"))).toEqual([null, "true", "true"]);
    expect(lines[0].querySelector("span")).toHaveAttribute("lang", "te");
  });
  it("a recording that cannot be played says so", () => {
    render(<SampleCallsClient samples={played()} words={WORDS} titleLang="en" />);
    fireEvent.click(screen.getAllByRole("button", { name: /^Play:/ })[0]);
    act(() => made[0].onerror!());
    expect(screen.getByRole("alert")).toHaveTextContent("Could not play.");
  });
});

describe("the section", () => {
  it("is not there with nothing to play (the default)", () => {
    expect(renderToStaticMarkup(<V9SampleCalls t={siteT("en")} lang="en" samples={[]} />)).toBe("");
    vi.stubEnv("SAMPLE_CALLS", "");
    expect(renderToStaticMarkup(<V9SampleCalls t={siteT("en")} lang="en" />)).toBe("");
    vi.unstubAllEnvs();
  });
  it("says in every site language what these are: a scripted conversation by synthetic voices, not a real customer's recording", () => {
    for (const lang of SITE_LANGS) {
      const out = renderToStaticMarkup(<V9SampleCalls t={siteT(lang)} lang={lang} samples={two()} />);
      expect(out, lang).toContain('id="sample-calls"');
      expect(out, lang).not.toMatch(/v9\.smp\./);
    }
    const en = renderToStaticMarkup(<V9SampleCalls t={siteT("en")} lang="en" samples={two()} />);
    expect(en).toContain("A scripted conversation spoken by synthetic voices, not a recording of a real customer.");
    expect(en).not.toContain("The business is made up"); // the owner said it is fine not to say so (3 Dec 2026); the call is still said to be scripted, synthetic and not a real customer
    expect(en).toContain("Fun fact: nobody picked up a phone for these. We wrote the conversations, and both sides are voices you can choose in Stack19.");
    expect(en).toContain("Hear the voices you can choose in Stack19");
    // the owner's copy direction (1 Dec 2026): not "AI-generated demo", and never a claim of real recordings or real people
    for (const lang of SITE_LANGS) expect(renderToStaticMarkup(<V9SampleCalls t={siteT(lang)} lang={lang} samples={two()} />), lang).not.toMatch(/AI-generated|AI generated|demo/i);
    // the ONE footer line (owner, 3 Dec 2026): once at the bottom of the section, not on every card, and it says "invented", never "AI"
    for (const lang of SITE_LANGS) {
      const html = renderToStaticMarkup(<V9SampleCalls t={siteT(lang)} lang={lang} samples={two()} />);
      expect(html.match(/class="smp-foot"/g)?.length, lang).toBe(1);
      expect(html.lastIndexOf('class="smp-foot"'), lang).toBeGreaterThan(html.lastIndexOf('id="sample-calls-h"'));
    }
    expect(renderToStaticMarkup(<V9SampleCalls t={siteT("en")} lang="en" samples={two()} />)).toContain("Business names and details in the samples are invented.");
  });
  it("every line of the section speaks Telugu, Hindi and Kannada (released 9 Dec 2026: the owner asked for the whole site in the four languages)", () => {
    for (const lang of ["te", "hi", "kn"] as const) {
      const t = siteT(lang);
      for (const key of ["v9.smp.h", "v9.smp.fun", "v9.smp.label", "v9.smp.voices", "v9.smp.voices.tuned", "v9.smp.g.out", "v9.smp.type.clinic"] as const) expect(t(key), `${lang} ${key}`).not.toBe(siteT("en")(key));
    }
  });
});

describe("the manifest's direction, business type and voices (the planner's Hear it section, 1 Dec 2026)", () => {
  const typed = (id: string, over: Record<string, unknown> = {}) => entry(id, { business_type: "clinic", voices: [{ role: "assistant", name: "Bhavani", tuned: true }, { role: "customer", name: "Divya", tuned: true }], ...over });
  it("no direction = incoming; an outgoing one is kept as outgoing; any other word drops the entry (never guessed as incoming)", () => {
    const got = parseSampleManifest(manifest(entry("a"), entry("b", { direction: "outgoing" }), entry("c", { direction: "outbound" }), entry("d", { direction: "incoming" })), here);
    expect(got.map((e) => [e.id, e.direction])).toEqual([["a", "incoming"], ["b", "outgoing"], ["d", "incoming"]]);
  });
  it("reads a business type the website has a word for and the two voices' names; anything else is left empty, the entry stays", () => {
    const [ok, odd] = parseSampleManifest(manifest(typed("a"), typed("b", { business_type: "spaceships", voices: [{ role: "assistant", name: "x".repeat(40) }, { role: "robot", name: "Z" }, "no"] })), here);
    expect(ok).toMatchObject({ type: "clinic", voices: { assistant: "Bhavani", customer: "Divya", tuned: { assistant: true, customer: true } } });
    expect(odd).toMatchObject({ type: null, voices: { assistant: null, customer: null, tuned: { assistant: false, customer: false } } });
  });
  const section = (lang: "en" | "te" = "en") => renderToStaticMarkup(<V9SampleCalls t={siteT(lang)} lang={lang} samples={parseSampleManifest(manifest(typed("in-clinic"), typed("in-shop", { business_type: "textiles" }), typed("out-clinic", { direction: "outgoing" })), here)} />);
  it("incoming samples first under their own heading; outgoing ones apart under 'next on our plan' with a line saying so", () => {
    const out = section();
    expect(out.indexOf('data-group="incoming"')).toBeGreaterThan(-1);
    expect(out.indexOf('data-group="incoming"')).toBeLessThan(out.indexOf('data-group="outgoing"'));
    expect(out).toContain("Next on our plan: calling your leads");
    expect(out).toContain("We switch outgoing calls on with you in early access. These examples show how they sound.");
    expect(out.slice(out.indexOf('data-group="outgoing"'))).toContain('data-sample="out-clinic"');
    expect(out.slice(0, out.indexOf('data-group="outgoing"'))).not.toContain('data-sample="out-clinic"');
  });
  it("each card names the two voices; a pair that are BOTH tuned says the settings were tested for phone calls; nobody can download (no link, no download attribute)", () => {
    const out = section();
    expect(out).toContain("Bhavani and Divya: voices you can choose in Stack19, tuned by Stack19 for delivery, pace, greeting style and background sound.");
    expect(out).not.toMatch(/download|<a /i);
  });
  it("'tuned by Stack19' is said ONLY when BOTH voices are marked tuned; a pair with one tuned voice, none, or a manifest that never says (version 1) gets the plain line and no claim", () => {
    const card = (assistant: unknown, customer: unknown) => renderToStaticMarkup(<V9SampleCalls t={siteT("en")} lang="en" samples={parseSampleManifest(manifest(typed("x", { voices: [{ role: "assistant", name: "Shalini", ...(assistant as object) }, { role: "customer", name: "Divya", ...(customer as object) }] })), here)} />);
    expect(card({ tuned: true }, { tuned: true })).toContain("Shalini and Divya: voices you can choose in Stack19, tuned by Stack19 for delivery, pace, greeting style and background sound.");
    for (const out of [card({}, { tuned: true }), card({ tuned: true }, {}), card({ tuned: false }, { tuned: "yes" }), card({}, {})]) {
      expect(out).toContain("Shalini and Divya: voices you can choose in Stack19.");
      expect(out).not.toMatch(/tuned by|tested/i);
    }
  });
  it("a visitor whose language has no sample is told once ('No samples in Kannada yet.'); every sample of the other languages is still shown; a language that has samples gets no such line", () => {
    const kn = renderToStaticMarkup(<V9SampleCalls t={siteT("en")} lang="kn" samples={two()} />);
    expect(kn).toContain("No samples in Kannada yet.");
    expect(kn).toContain('data-sample="a"'); // the cards stand still, one language at a time: the first language that has samples
    expect(kn).toMatch(/aria-pressed="false"[^>]*lang="[a-z]{2}"|lang="[a-z]{2}"[^>]*aria-pressed="false"/); // and the other language is one press away
    expect(kn).not.toContain("smp-arrow");
    expect(renderToStaticMarkup(<V9SampleCalls t={siteT("en")} lang="en" samples={two()} />)).not.toContain("No samples in");
    expect(renderToStaticMarkup(<V9SampleCalls t={siteT("en")} lang="te" samples={two()} />)).not.toContain("No samples in");
  });
  it("a card's title is in the page's language where the website has a translation of its English title; the manifest's own wins; an unknown title stays English", () => {
    const html = (lang: "en" | "te" | "hi" | "kn", title: Record<string, string>) => renderToStaticMarkup(<V9SampleCalls t={siteT(lang)} lang={lang} samples={parseSampleManifest(manifest(entry("a", { title })), here)} />);
    const en = "Mobile shop: phone screen replacement";
    expect(html("en", { en })).toContain(en);
    expect(html("te", { en })).toContain("మొబైల్ షాప్: ఫోన్ స్క్రీన్ మార్పు");
    expect(html("hi", { en })).toContain("मोबाइल की दुकान: फ़ोन की स्क्रीन बदलना");
    expect(html("kn", { en })).toContain("ಮೊಬೈಲ್ ಅಂಗಡಿ: ಫೋನ್ ಸ್ಕ್ರೀನ್ ಬದಲಾವಣೆ");
    expect(html("te", { en, te: "మానిఫెస్ట్ టైటిల్" })).toContain("మానిఫెస్ట్ టైటిల్");
    expect(html("te", { en: "A title nobody translated" })).toContain("A title nobody translated");
  });
  it("every translated sample title has Telugu, Hindi and Kannada in its own script", () => {
    for (const [en, to] of Object.entries(sampleTitles as Record<string, Record<string, string>>)) {
      expect(to.te, en).toMatch(/[\u0C00-\u0C7F]/);
      expect(to.hi, en).toMatch(/[\u0900-\u097F]/);
      expect(to.kn, en).toMatch(/[\u0C80-\u0CFF]/);
    }
  });
  it("a card whose manifest names no voices says nothing about them", () => {
    const out = renderToStaticMarkup(<V9SampleCalls t={siteT("en")} lang="en" samples={two()} />);
    expect(out).not.toContain("tuned by Stack19");
  });
  it("the language selector opens on the page's own language (owner, 9 Dec 2026); 'All languages' is first with the total and shows every sample, the page's language first; a page whose language has no sample opens on All", () => {
    const samples = parseSampleManifest(manifest(typed("te-1"), typed("te-2", { direction: "outgoing" }), typed("en-1", { language: "en", title: { en: "An English call" } })), here) as unknown as SampleCall[];
    const shown = () => [...document.querySelectorAll("[data-sample]")].map((e) => e.getAttribute("data-sample"));
    render(<SampleCallsClient samples={samples} words={WORDS} titleLang="en" pageLang="en" types={[{ id: "clinic", label: "Clinics" }]} />);
    const group = screen.getByRole("group", { name: "Language" });
    expect(within(group).getAllByRole("button").map((b) => b.textContent)).toEqual(["All languages 3", "తెలుగు 2", "English 1"]);
    expect(within(group).getByRole("button", { name: /English/ })).toHaveAttribute("aria-pressed", "true");
    expect(shown()).toEqual(["en-1"]);
    fireEvent.click(within(group).getByRole("button", { name: /All languages/ }));
    expect(shown()).toEqual(["en-1", "te-1", "te-2"]); // the page's language first, then the others; incoming before outgoing as always
    fireEvent.click(within(group).getByRole("button", { name: /తెలుగు/ }));
    expect(shown()).toEqual(["te-1", "te-2"]);
    cleanup();
    render(<SampleCallsClient samples={samples} words={WORDS} titleLang="en" pageLang="kn" />);
    expect(screen.getByRole("button", { name: /All languages/ })).toHaveAttribute("aria-pressed", "true");
    expect(shown()).toHaveLength(3);
    cleanup();
    render(<SampleCallsClient samples={samples.filter((x) => x.language === "te")} words={WORDS} titleLang="en" />);
    expect(screen.queryByRole("group", { name: "Language" })).toBeNull();
  });
  it("a row of cards has arrows (and dots) so no card is cut off without a clue; the arrow at the end of the row is off", () => {
    const samples = parseSampleManifest(manifest(typed("a"), typed("b"), typed("c")), here) as unknown as SampleCall[];
    render(<SampleCallsClient samples={samples} words={WORDS} titleLang="en" pageLang="te" />);
    const prev = screen.getByRole("button", { name: "Previous sample" });
    const next = screen.getByRole("button", { name: "Next sample" });
    expect(prev).toBeDisabled();
    expect(next).toBeEnabled();
    fireEvent.click(next);
    expect(prev).toBeEnabled();
    fireEvent.click(next);
    expect(next).toBeDisabled();
    expect(screen.getAllByRole("button", { name: /^Sample \d of 3$/ })).toHaveLength(3);
    cleanup();
    render(<SampleCallsClient samples={[samples[0]]} words={WORDS} titleLang="en" pageLang="te" />);
    expect(screen.queryByRole("button", { name: "Next sample" })).toBeNull(); // one card: nothing to move
  });
  it("each card has its business type, an Inbound or Outbound tag, a picture of the sound and, with more than one card in a row, a dot for each", () => {
    const samples = parseSampleManifest(manifest(typed("a"), typed("b"), typed("c", { direction: "outgoing" })), here) as unknown as SampleCall[];
    render(<SampleCallsClient samples={samples} words={WORDS} titleLang="en" pageLang="hi" types={[{ id: "clinic", label: "Clinics" }]} />);
    const a = document.querySelector('[data-sample="a"]') as HTMLElement;
    expect(a).toHaveTextContent("Clinics");
    expect(a.querySelector(".smp-tag")).toHaveTextContent("Inbound");
    expect((document.querySelector('[data-sample="c"]') as HTMLElement).querySelector(".smp-tag")).toHaveTextContent("Outbound · planned");
    expect(a.querySelectorAll(".smp-wave i").length).toBeGreaterThan(20);
    expect(a.querySelector(".smp-wave")).toHaveAttribute("aria-hidden", "true");
    // two inbound cards: two dots; one outbound card: none
    expect(screen.getAllByRole("button", { name: /^Sample \d of 2$/ })).toHaveLength(2);
    expect(document.querySelector('[data-group="outgoing"] .smp-dots')).toBeNull();
  });
});

describe("languages the product does not serve for real calls yet (owner, 3 Dec 2026)", () => {
  const withLang = (id: string, language: string, over: Record<string, unknown> = {}) => entry(id, { language, title: { en: `A ${language} call` }, ...over });
  const all = () => parseSampleManifest(manifest(withLang("hi-1", "hi"), withLang("ta-1", "ta", { product_support: "coming_soon" }), withLang("ml-1", "ml"), withLang("mr-1", "mr", { product_support: "live" }), withLang("te-1", "te")), here);
  it("Tamil, Malayalam and Marathi are coming soon whatever the manifest says (a wrong 'live' never claims a language); Hindi and Telugu are live", () => {
    const by = Object.fromEntries(all().map((e) => [e.id, e.support]));
    expect(by).toEqual({ "hi-1": "live", "ta-1": "coming_soon", "ml-1": "coming_soon", "mr-1": "coming_soon", "te-1": "live" });
  });
  it("a manifest that says coming_soon for a live language is believed (coming soon wins)", () => {
    expect(parseSampleManifest(manifest(withLang("hi-x", "hi", { product_support: "coming_soon" })), here)[0].support).toBe("coming_soon");
  });
  it("Malayalam and Marathi are languages of a sample, with their own names on the chips", () => {
    render(<SampleCallsClient samples={all() as unknown as SampleCall[]} words={WORDS} titleLang="en" pageLang="en" types={[]} />);
    expect(screen.getByRole("button", { name: /മലയാളം/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /मराठी/ })).toBeInTheDocument();
  });
  it("the chips: live languages first, then a labelled group 'Coming soon: not available for live calls yet' holding ta, ml and mr (dashed), never mixed in", () => {
    render(<SampleCallsClient samples={all() as unknown as SampleCall[]} words={WORDS} titleLang="en" pageLang="en" types={[]} />);
    const filter = screen.getByRole("group", { name: "Language" });
    const soon = within(filter).getByRole("group", { name: "Coming soon: not available for live calls yet" });
    expect(within(soon).getAllByRole("button").map((b) => b.getAttribute("lang"))).toEqual(["ta", "ml", "mr"]);
    expect(within(filter).getAllByRole("button").filter((b) => !soon.contains(b)).map((b) => b.getAttribute("lang") ?? "all")).toEqual(["all", "te", "hi"]);
  });
  it("their cards sit last, under the heading 'Coming soon...', each tagged Draft with the line 'Draft sample. Tamil is not available for live calls yet.'; Hindi stays with the live ones with no Draft tag", () => {
    render(<SampleCallsClient samples={all() as unknown as SampleCall[]} words={WORDS} titleLang="en" pageLang="en" types={[]} />);
    const soonSection = document.querySelector('[data-group="soon"]') as HTMLElement;
    expect(within(soonSection).getByRole("heading", { name: "Coming soon: not available for live calls yet" })).toBeInTheDocument();
    expect([...soonSection.querySelectorAll("[data-sample]")].map((x) => x.getAttribute("data-sample"))).toEqual(["ta-1", "ml-1", "mr-1"]);
    for (const card of soonSection.querySelectorAll("[data-sample]")) expect(card.querySelector('[data-tag="draft"]')).toHaveTextContent("Draft");
    expect(soonSection).toHaveTextContent("Draft sample. Tamil is not available for live calls yet.");
    expect(soonSection).toHaveTextContent("Draft sample. Malayalam is not available for live calls yet.");
    const hi = document.querySelector('[data-sample="hi-1"]') as HTMLElement;
    expect(hi.querySelector('[data-tag="draft"]')).toBeNull();
    expect(soonSection.contains(hi)).toBe(false);
    expect(document.querySelector('[data-group="incoming"]')).toContainElement(hi);
  });
  it("a chip narrows to one language, a coming-soon one included, and All brings everything back; no download control anywhere", () => {
    render(<SampleCallsClient samples={all() as unknown as SampleCall[]} words={WORDS} titleLang="en" pageLang="en" types={[]} />);
    fireEvent.click(screen.getByRole("button", { name: /മലയാളം/ }));
    expect([...document.querySelectorAll("[data-sample]")].map((x) => x.getAttribute("data-sample"))).toEqual(["ml-1"]);
    fireEvent.click(screen.getByRole("button", { name: /^All languages/ }));
    expect(document.querySelectorAll("[data-sample]")).toHaveLength(5);
    expect(document.body.innerHTML).not.toMatch(/download/i);
  });
  it("with only coming-soon samples the chips still show (a visitor sees what exists); a page with none says nothing", () => {
    const only = parseSampleManifest(manifest(withLang("ta-1", "ta")), here);
    render(<SampleCallsClient samples={only as unknown as SampleCall[]} words={WORDS} titleLang="en" pageLang="en" types={[]} />);
    expect(screen.getByRole("group", { name: "Coming soon: not available for live calls yet" })).toBeInTheDocument();
    expect(document.querySelector('[data-group="incoming"]')).toBeNull();
  });
});
