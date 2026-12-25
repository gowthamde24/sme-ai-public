// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import { siteT } from "@/i18n/site";
import biz from "@/lib/site/biz-panels.json";
import fillers from "@/lib/site/fillers.json";
import counts from "@/lib/site/sample-voice-counts.json";
import { BUSINESS_TYPES } from "@/lib/waitlist/types";
import { waitlistWords } from "@/components/v2/site/WaitlistSection";

import { BizPicker, type BizTile } from "./biz-picker";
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

describe("the first screen (owner, 11 Dec 2026: the headline, big, is enough)", () => {
  it("is the headline, one sentence, the one button and the orb: no sample call, nothing to type into, no middle-dot line", () => {
    for (const lang of LANGS) {
      const t = siteT(lang);
      const out = html(<V9Hero t={t} lang={lang} />);
      expect(out, lang).toContain(t("v9.hero.5"));
      expect(out, lang).toContain('href="#early-access"');
      expect(out, lang).not.toMatch(/<input|<select|<textarea|<audio|call-card|·/);
      expect(out.match(/<h1/g), lang).toHaveLength(1);
    }
    expect(EN("v9.hero.3")).toBe("Every call answered. Every lead followed up.");
    expect(EN("v9.hero.4")).toBe("For any business that gets calls, in Telugu, Hindi, Kannada and English.");
    const en = html(<V9Hero t={EN} lang="en" />);
    expect(en).toContain("Free during early access");
    for (const word of ["నమస్కారం", "नमस्ते", "ನಮಸ್ಕಾರ", "Hello"]) expect(en).toContain(word);
  });
});

describe("what does your business do", () => {
  const tiles: BizTile[] = biz.tiles.map((x) => ({ key: x.key, label: EN(`v9.biz.${x.key}` as "v9.biz.shop"), icon: x.icon, type: x.type, things: x.things.map((k) => ({ key: k, text: EN(`v9.thing.${k}` as "v9.thing.price") })), outcome: { title: EN(`v9.out.${x.key}.t` as "v9.out.shop.t"), detail: EN(`v9.out.${x.key}.d` as "v9.out.shop.d") } }));
  const words = { group: "What does your business do?", today: "On your Today screen after the call", fresh: "New", hear: "Hear sample calls" };
  const draw = () => render(<BizPicker tiles={tiles} words={words} />);

  it("every kind is a tile, one is chosen to start with; its panel names three things and the row on Today; no sound here, a link to the one place with the calls", () => {
    const { container } = draw();
    const radios = screen.getAllByRole("radio");
    expect(radios).toHaveLength(9);
    expect(radios.filter((r) => r.getAttribute("aria-checked") === "true")).toHaveLength(1);
    expect(container.querySelectorAll(".biz9-things li")).toHaveLength(3);
    expect(container.querySelector(".biz9-row b")?.textContent).toBe("Visit tomorrow, after 6 pm");
    expect(container.querySelector("audio, [data-part='biz-player'], button[aria-label*='Play']")).toBeNull();
    expect(screen.getByRole("link", { name: "Hear sample calls" }).getAttribute("href")).toBe("#sample-calls");
  });
  it("an advert's ?biz= chooses that tile and tells the form, as a tap would; an unknown one is ignored (nothing is stored)", () => {
    const heard: { value: string }[] = [];
    const on = (e: Event) => heard.push((e as CustomEvent<{ value: string }>).detail);
    window.addEventListener(BIZ_EVENT, on);
    window.history.replaceState(null, "", "/te?utm_source=fb&biz=restaurant");
    const { container } = draw();
    expect(container.querySelector("[data-part='biz-panel']")?.getAttribute("data-for")).toBe("restaurant");
    expect(heard.map((h) => h.value)).toEqual(["tile-restaurant"]);
    cleanup();
    window.history.replaceState(null, "", "/?biz=nothing");
    const again = draw();
    expect(again.container.querySelector("[data-part='biz-panel']")?.getAttribute("data-for")).toBe("shop");
    window.history.replaceState(null, "", "/");
    window.removeEventListener(BIZ_EVENT, on);
  });
  it("a tap or an arrow key changes the panel in place and tells the form which kind it was", () => {
    const heard: { value: string; label: string }[] = [];
    const on = (e: Event) => heard.push((e as CustomEvent<{ value: string; label: string }>).detail);
    window.addEventListener(BIZ_EVENT, on);
    const { container } = draw();
    fireEvent.click(screen.getByRole("radio", { name: "Restaurant" }));
    expect(container.querySelector(".biz9-row b")?.textContent).toBe("Table for 7, Saturday 7:30 pm");
    fireEvent.click(screen.getByRole("radio", { name: "Coaching centre" }));
    fireEvent.keyDown(screen.getByRole("radio", { name: "Coaching centre" }), { key: "ArrowRight" });
    expect(container.querySelector("[data-part='biz-panel']")?.getAttribute("data-for")).toBe("realestate");
    expect(heard.map((h) => h.value)).toEqual(["tile-restaurant", "education", "tile-realestate"]);
    window.removeEventListener(BIZ_EVENT, on);
  });
  it("each tile has its words and its row in every language, and a business type the form's endpoint already accepts", () => {
    for (const x of biz.tiles) {
      expect(BUSINESS_TYPES, x.key).toContain(x.type);
      expect(x.things, x.key).toHaveLength(3);
      for (const lang of LANGS) for (const key of [`v9.biz.${x.key}`, `v9.out.${x.key}.t`, `v9.out.${x.key}.d`, ...x.things.map((k) => `v9.thing.${k}`)]) expect(siteT(lang)(key as "v9.biz.shop"), `${lang}:${key}`).toBeTruthy();
    }
  });
});

describe("made to sound natural", () => {
  it("three counted figures set large, one call with the four moments the phone line handles, and the small words of the approved calls set as type", () => {
    const out = html(<V9Natural t={EN} />);
    for (const s of ["2,500+", "recordings auditioned", "48+", "voices auditioned in each Indian language", "languages, reviewed with native speakers", "Asks again when it misses you", "Stops when you talk over it", "Checks on you in a silence", "Says goodbye before hanging up", "Sorry, I didn’t catch that.", "Hello, are you there?", "Okay, call us anytime, bye!"]) expect(out, s).toContain(s);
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
    // honest labels (14 Dec 2026): WhatsApp is set up with the business; Facebook leads says "(soon)" and nothing else until Meta approves (owner, 22 Dec 2026)
    expect(flow.querySelector('[data-tool="meta"]')).toHaveTextContent("Facebook leads (soon)");
    expect(flow.querySelector('[data-tool="meta"]')).not.toHaveTextContent("set up with you");
    expect(flow.querySelector('[data-tool="whatsapp"]')).toHaveTextContent("set up with you");
    expect(flow.querySelector('[data-tool="zoho"]')).not.toHaveTextContent("set up with you");
    // the strip: two rows, every name once to a screen reader (the second copy is hidden), "and more" at the end, one quiet note, the webhook line; never "all connectors" or "any tool"
    const strip = container.querySelector("[data-part='connector-strip']") as HTMLElement;
    expect(strip.querySelectorAll(".conn9-row")).toHaveLength(2);
    const heard = [...strip.querySelectorAll("ul:not([aria-hidden]) li")].map((l) => l.textContent);
    for (const name of ["Zoho CRM", "HubSpot", "Pipedrive", "Google Sheets", "Google Calendar", "Zapier", "Make", "n8n", "Pabbly Connect", "LeadSquared", "Sell.Do", "Website forms", "Excel/CSV lists", "Webhooks", "Google Ads lead forms", "Facebook lead forms (soon)", "WhatsApp", "IndiaMART", "JustDial", "Sulekha", "TradeIndia", "99acres", "MagicBricks", "Housing.com"]) expect(heard.filter((x) => x === name), name).toHaveLength(1);
    // "Works with" names only what is proven on real accounts (C1, 14 Dec 2026); everything else is "Set up with you"; Outlook is not named
    const rows = [...strip.querySelectorAll(".conn9-row")].map((r) => [...r.querySelectorAll("ul:not([aria-hidden]) li")].map((l) => l.textContent));
    expect(strip.querySelector('[data-row="works"]')).toHaveTextContent("Works with");
    expect(strip.querySelector('[data-row="setup"]')).toHaveTextContent("Set up with you");
    expect(rows[0]).toEqual(["Zoho CRM", "HubSpot", "Pipedrive", "Google Sheets", "Google Calendar", "Website forms", "Excel/CSV lists", "Webhooks", "Google Ads lead forms"]);
    for (const unproven of ["Zapier", "Make", "n8n", "LeadSquared", "Sell.Do", "Facebook lead forms (soon)", "WhatsApp", "IndiaMART"]) expect(rows[1], unproven).toContain(unproven);
    expect(heard.filter((x) => x === "and more")).toHaveLength(1);
    expect(strip.textContent).not.toMatch(/Outlook|Salesforce/);
    expect(strip.textContent).toContain("If your tool can send a webhook, it can send us leads.");
    expect(strip.textContent).toContain("“Works with” is tested on real accounts.");
    expect(strip.textContent).not.toMatch(/all connectors|any tool/i);
    expect(flow.textContent?.match(/\(soon\)/g)).toHaveLength(1); // only Facebook leads
    for (const svg of flow.querySelectorAll("svg.flow9-lines")) expect(svg.querySelectorAll("path")).toHaveLength(9);
    expect(container.textContent).toContain("Zapier, Make or n8n: we set them up with you.");
    expect(container.querySelector("[data-part='dev-guide-link']")?.getAttribute("href")).toBe("/for/developers");
  });
});

describe("the foot of the page", () => {
  it("late call-backs are two short timelines; the three promises are one icon strip", () => {
    const late = html(<V9Late t={EN} />);
    expect(late).toContain("is-without");
    expect(late).toContain("is-with");
    expect(late).toContain("Nobody calls back, so they go elsewhere.");
    expect(late).not.toMatch(/what we are building|not a promise/i);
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
