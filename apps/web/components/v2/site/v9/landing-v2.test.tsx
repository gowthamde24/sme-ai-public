// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import { siteT } from "@/i18n/site";
import biz from "@/lib/site/biz-panels.json";
import fillers from "@/lib/site/fillers.json";
import captions from "@/lib/site/hero-captions.json";
import counts from "@/lib/site/sample-voice-counts.json";
import { BUSINESS_TYPES } from "@/lib/waitlist/types";
import { waitlistWords } from "@/components/v2/site/WaitlistSection";

import { BizPicker, type BizTile } from "./biz-picker";
import { CallCard, type CallLang, type CallWords } from "./call-card";
import { EarlySheet } from "./early-sheet";
import { BIZ_EVENT } from "./events";
import { V9Band, V9Hero, V9Late, V9Natural, V9Strip, V9Works } from "./home-sections";
import { StickyBar } from "./sticky";

const LANGS = ["en", "te", "hi", "kn", "ta"] as const;
const html = (node: React.ReactElement) => renderToStaticMarkup(node);
const EN = siteT("en");

beforeAll(() => {
  // jsdom has the element but not the modal behaviour
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute("open");
  };
});
afterEach(cleanup);

describe("the first screen (redesign of 11 Dec 2026)", () => {
  it("says the headline and the one line, in every language, with one button and no field to type into", () => {
    for (const lang of LANGS) {
      const t = siteT(lang);
      const out = html(<V9Hero t={t} lang={lang} samples={[]} />);
      expect(out, lang).toContain(t("v9.hero.5"));
      expect(out, lang).toContain('href="#early-access"');
      expect(out, lang).not.toMatch(/<input|<select|<textarea/);
    }
    expect(EN("v9.hero.3")).toBe("Every call answered. Every lead followed up.");
    expect(EN("v9.hero.4")).toBe("For any business that gets calls, in Telugu, Hindi, Kannada and English.");
    expect(EN("v9.hero.6")).toContain("set up with you");
    expect(EN("v9.v2.proof.1")).toBe("Built with a real silk saree shop.");
  });

  const words: CallWords = { title: "Sample call", shop: "Saree shop · made-up business", play: "Play the sample call", pause: "Pause the sample call", summary: "✓ Summary on your Today screen", assistant: "Assistant", caller: "Caller", langAria: "Language", fail: "Could not play it.", silent: "Turn off silent mode." };
  const langs = (withSound: boolean): CallLang[] => (["te", "hi", "en", "kn"] as const).map((code) => ({ code, name: code, id: withSound ? `saree-${code}` : null, seconds: captions.calls[code].seconds, lines: captions.calls[code].lines as CallLang["lines"] }));

  it("the call card: a play button and four languages; the first two lines of the real call before a press; no summary chip yet", () => {
    const { container } = render(<CallCard langs={langs(true)} first="en" words={words} />);
    expect(screen.getByRole("button", { name: "Play the sample call" })).toBeInTheDocument();
    expect(within(screen.getByRole("group", { name: "Language" })).getAllByRole("button")).toHaveLength(4);
    const lines = [...container.querySelectorAll(".call9-lines li")].map((l) => l.textContent);
    expect(lines).toHaveLength(2);
    expect(lines[0]).toContain(captions.calls.en.lines[0].text);
    expect(screen.queryByText(words.summary)).not.toBeInTheDocument();
    expect(container.querySelector("audio, a[href$='.mp3']")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "te" }));
    expect(container.querySelector(".call9-lines")?.getAttribute("lang")).toBe("te");
  });
  it("without a sound file the card still shows the words and offers nothing to press", () => {
    render(<CallCard langs={langs(false)} first="hi" words={words} />);
    expect(screen.queryByRole("button", { name: "Play the sample call" })).not.toBeInTheDocument();
  });
  it("the caption times run forwards and end inside the call", () => {
    for (const [code, call] of Object.entries(captions.calls)) {
      const at = call.lines.map((l) => l.at);
      expect([...at].sort((a, b) => a - b), code).toEqual(at);
      expect(at[at.length - 1], code).toBeLessThan(call.seconds);
    }
  });
});

describe("what does your business do", () => {
  const sounds = (kind: string) => (["te", "hi", "en", "kn"] as const).map((code) => ({ code, id: `${kind}-${code}`, seconds: 50, what: `what ${code}` }));
  const tiles: BizTile[] = biz.tiles.map((x, i) => ({ key: x.key, label: EN(`v9.biz.${x.key}` as "v9.biz.shop"), icon: x.icon, type: x.type, things: x.things.map((k) => ({ key: k, text: EN(`v9.thing.${k}` as "v9.thing.price") })), sounds: i === 2 ? [] : sounds(x.kind) }));
  const words = { group: "What does your business do?", play: "Hear a call like this", pause: "Pause", fail: "no", silent: "silent off", langAria: "Language" };
  const langs = (["te", "hi", "en", "kn"] as const).map((code) => ({ code, name: code }));
  const draw = () => render(<BizPicker tiles={tiles} langs={langs} first="en" words={words} />);

  it("every kind is a tile, one is chosen to start with; its panel names three things and plays that kind's call in any of four languages, with no written conversation", () => {
    const { container } = draw();
    const radios = screen.getAllByRole("radio");
    expect(radios).toHaveLength(9);
    expect(radios.filter((r) => r.getAttribute("aria-checked") === "true")).toHaveLength(1);
    expect(container.querySelectorAll(".biz9-things li")).toHaveLength(3);
    expect(container.querySelector("[data-part='biz-panel'] ol")).toBeNull();
    expect(screen.getByRole("button", { name: "Hear a call like this" })).toBeInTheDocument();
    const chips = within(screen.getByRole("group", { name: "Language" })).getAllByRole("button");
    expect(chips).toHaveLength(4);
    fireEvent.click(chips[0]);
    expect(container.querySelector(".biz9-what")?.textContent).toBe("what te");
  });
  it("a tap or an arrow key changes the panel in place and tells the form which kind it was", () => {
    const heard: { value: string; label: string }[] = [];
    const on = (e: Event) => heard.push((e as CustomEvent<{ value: string; label: string }>).detail);
    window.addEventListener(BIZ_EVENT, on);
    const { container } = draw();
    fireEvent.click(screen.getByRole("radio", { name: "Coaching centre" }));
    expect(container.querySelector("[data-part='biz-panel']")?.getAttribute("data-for")).toBe("coaching");
    expect(screen.queryByRole("button", { name: "Hear a call like this" })).not.toBeInTheDocument(); // no sound for this one: nothing to press
    fireEvent.keyDown(screen.getByRole("radio", { name: "Coaching centre" }), { key: "ArrowRight" });
    expect(container.querySelector("[data-part='biz-panel']")?.getAttribute("data-for")).toBe("realestate");
    expect(heard).toEqual([{ value: "education", label: "Coaching centre" }, { value: "tile-realestate", label: "Real estate" }]);
    window.removeEventListener(BIZ_EVENT, on);
  });
  it("each tile has its words in every language and a business type the form's endpoint already accepts", () => {
    for (const x of biz.tiles) {
      expect(BUSINESS_TYPES, x.key).toContain(x.type);
      expect(x.things, x.key).toHaveLength(3);
      for (const lang of LANGS) for (const key of [`v9.biz.${x.key}`, ...x.things.map((k) => `v9.thing.${k}`)]) expect(siteT(lang)(key as "v9.biz.shop"), `${lang}:${key}`).toBeTruthy();
    }
  });
});

describe("made to sound natural", () => {
  it("three counted figures, the small words from the approved calls, four behaviours; no dot grids and no 'x of y used'", () => {
    const out = html(<V9Natural t={EN} />);
    for (const s of ["2,500+", "recordings auditioned", "48+", "voices auditioned in each Indian language", "languages, reviewed with native speakers", "Asks again when it misses you", "Stops when you talk over it", "Checks on you in a silence", "Says goodbye before hanging up"]) expect(out, s).toContain(s);
    expect(out).not.toMatch(/\d+ of \d+|dots9|every one|laboratory|certified/i);
    for (const f of fillers.fillers) {
      expect(out, f.words).toContain(f.words);
      expect(f.file, f.words).toMatch(/\.mp3$/);
      expect(f.line, f.words).toBeGreaterThan(0);
    }
    expect(Math.min(...Object.values(counts.tried))).toBeGreaterThanOrEqual(counts.headline);
    expect(Object.keys(counts)).not.toContain("used");
  });
});

describe("works with what you already use", () => {
  it("curves with no arrowheads and no dots, one soft light on each drawing; every tool named on its side, the unreleased said once, quietly", () => {
    const { container } = render(<V9Works t={EN} lang="en" />);
    const flow = container.querySelector("[data-part='flow']") as HTMLElement;
    expect(flow.querySelectorAll("marker, [marker-end], [marker-start]")).toHaveLength(0);
    expect(flow.querySelectorAll("svg.flow9-lines circle")).toHaveLength(2); // one light in the wide drawing, one in the tall one
    const names = (side: string) => [...flow.querySelectorAll(`[data-side="${side}"] li`)].map((l) => l.getAttribute("data-tool"));
    expect(names("in")).toEqual(["form", "meta", "uploads", "sheets-in"]);
    expect(names("out")).toEqual(["today", "whatsapp", "sheets-out", "zoho", "hubspot"]);
    expect(flow.textContent?.match(/\(set up with you\)/g)).toHaveLength(2);
    expect(flow.textContent).not.toContain("(soon)");
    for (const svg of flow.querySelectorAll("svg.flow9-lines")) expect(svg.querySelectorAll("path")).toHaveLength(9);
    expect(container.textContent).toContain("Zapier, Make or n8n");
    expect(container.querySelector("[data-part='dev-guide-link']")?.getAttribute("href")).toBe("/for/developers");
  });
});

describe("the foot of the page", () => {
  it("late call-backs are two short timelines; the three promises are one icon strip", () => {
    const late = html(<V9Late t={EN} />);
    expect(late).toContain("is-without");
    expect(late).toContain("is-with");
    expect(late).toContain("Nobody calls back, so they go elsewhere.");
    expect(late).not.toMatch(/next shop/);
    expect(html(<V9Strip t={EN} />).match(/<li/g)).toHaveLength(3);
  });
  it("the last band has the one button (the contact page without script) and says it is free", () => {
    const out = html(<V9Band t={EN} lang="en" />);
    expect(out).toContain('id="early-access"');
    expect(out).toContain('href="/contact" data-early=""');
    expect(out).toContain("Get free early access");
    expect(out).toContain("Free during early access");
  });
  it("one button label everywhere", () => {
    for (const lang of LANGS) {
      const t = siteT(lang);
      for (const key of ["v9.hdr.9", "v9.hdr.9.short", "demo.submit", "demo.title", "h2.nav.early", "v9.try.w.cta", "v9.cta.3", "v9.pricing.12"] as const) expect(t(key), `${lang}:${key}`).toBe(t("v9.hero.5"));
    }
  });
  it("the bar on a phone: hidden to start with (not in the tab order), the one button", () => {
    const bar = html(<StickyBar hear={null} join="#early-access" hearLabel="Hear a call" joinLabel="Get free early access" />);
    expect(bar).toContain('aria-hidden="true"');
    expect(bar).toContain('href="#early-access"');
    expect(bar).not.toContain("Hear a call");
    expect(bar.match(/<a /g)).toHaveLength(1);
  });
});

describe("the early-access sheet", () => {
  const form = { lang: "en", types: [{ slug: "textiles", name: "Textiles" }, { slug: "education", name: "Coaching" }, { slug: "other", name: "Other" }], langs: [{ code: "en" as const, name: "English" }], words: waitlistWords(EN), turnstile: null, action: vi.fn(async () => ({ ok: true as const })) };
  const page = () =>
    render(
      <div className="v9">
        <a href="#early-access">Get free early access</a>
        <EarlySheet title="Get free early access" close="Close" form={form} />
      </div>,
    );
  const press = () => fireEvent.click(screen.getByRole("link", { name: "Get free early access" }));

  it("nothing to type into is on the page until the button is pressed; then the form is in a sheet, and Close closes it", async () => {
    const { container } = page();
    expect(container.querySelector("input, select, dialog")).toBeNull();
    press();
    await waitFor(() => expect(container.querySelector("dialog[open] form")).not.toBeNull());
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(container.querySelector("dialog")?.hasAttribute("open")).toBe(false);
  });
  it("the kind of business tapped on the page is filled in; what was typed is still there on the next opening; Back closes it", async () => {
    const { container } = page();
    act(() => {
      window.dispatchEvent(new CustomEvent(BIZ_EVENT, { detail: { value: "education", label: "Coaching centre" } }));
    });
    press();
    await waitFor(() => expect(container.querySelector("dialog[open] form")).not.toBeNull());
    expect((container.querySelector("#wl-type") as HTMLSelectElement).value).toBe("education");
    fireEvent.change(container.querySelector("#wl-name") as HTMLInputElement, { target: { value: "Example Classes" } });
    act(() => {
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(container.querySelector("dialog")?.hasAttribute("open")).toBe(false);
    press();
    await waitFor(() => expect(container.querySelector("dialog")?.hasAttribute("open")).toBe(true));
    expect((container.querySelector("#wl-name") as HTMLInputElement).value).toBe("Example Classes");
  });
  it("a kind the list does not have is shown by its tile's own name (stored as other by the server)", async () => {
    const { container } = page();
    act(() => {
      window.dispatchEvent(new CustomEvent(BIZ_EVENT, { detail: { value: "tile-clinic", label: "Clinic" } }));
    });
    press();
    await waitFor(() => expect(container.querySelector("dialog[open] form")).not.toBeNull());
    const select = container.querySelector("#wl-type") as HTMLSelectElement;
    expect(select.value).toBe("tile-clinic");
    expect(select.selectedOptions[0].textContent).toBe("Clinic");
  });
  it("a modified click is left alone (open in a new tab still works)", () => {
    const { container } = page();
    fireEvent.click(screen.getByRole("link", { name: "Get free early access" }), { metaKey: true });
    expect(container.querySelector("dialog")).toBeNull();
  });
});
