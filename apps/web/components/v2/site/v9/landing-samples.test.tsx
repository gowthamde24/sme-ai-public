import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { siteT } from "@/i18n/site";
import type { LandingSample } from "@/lib/site/landing-samples-types";

import { LandingSamplesClient } from "./landing-samples-client";
import { V9LandingSamples } from "./LandingSamples";

const mk = (kind: LandingSample["kind"], language: LandingSample["language"], slot: number, over: Partial<LandingSample> = {}): LandingSample => ({
  id: `${kind}-${language}`, file: `${kind}-${language}.mp3`, src: `/samples/${kind}-${language}.mp3`, language, kind, slot, seconds: 70.4, outbound: false, assistant: "Bhavani", type: `type ${kind}`, what: `what ${kind} ${language}`, ...over,
});
const words = { play: "Play: {what}", pause: "Pause: {what}", voice: "Voice: {name}", tagIn: "Inbound", tagOut: "Outbound", langAria: "Language" };
const SAMPLES = [mk("saree", "te", 1), mk("clinic", "te", 2), mk("car", "te", 8, { outbound: true }), mk("saree", "en", 1, { assistant: "Simran" }), mk("saree", "hi", 1)];

let instances: FakeAudio[];
class FakeAudio {
  src = "";
  currentTime = 0;
  preload = "";
  paused = true;
  listeners: Record<string, (() => void)[]> = {};
  constructor() { instances.push(this); }
  addEventListener(n: string, f: () => void) { (this.listeners[n] ??= []).push(f); }
  play() { this.paused = false; return Promise.resolve(); }
  pause() { this.paused = true; }
  fire(n: string) { for (const f of this.listeners[n] ?? []) f(); }
}
beforeEach(() => { instances = []; vi.stubGlobal("Audio", FakeAudio); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("the compact sample cards", () => {
  it("shows the pills in their own script, the page's language first, and only that language's cards", () => {
    render(<LandingSamplesClient samples={SAMPLES} first="en" words={words} />);
    expect(screen.getAllByRole("button", { pressed: true })[0]).toHaveTextContent("English");
    expect(screen.getByRole("button", { name: "తెలుగు" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "हिन्दी" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "ಕನ್ನಡ" })).toBeNull(); // no Kannada sample is approved: no pill
    expect(document.querySelectorAll(".lsp-card")).toHaveLength(1);
  });
  it("switches language and draws that language's cards with business, length, direction and the voice name, and no transcript", () => {
    render(<LandingSamplesClient samples={SAMPLES} first="en" words={words} />);
    fireEvent.click(screen.getByRole("button", { name: "తెలుగు" }));
    const cards = document.querySelectorAll(".lsp-card");
    expect(cards).toHaveLength(3);
    expect(cards[0]).toHaveTextContent("type saree");
    expect(cards[0]).toHaveTextContent("1:10");
    expect(cards[0]).toHaveTextContent("Inbound");
    expect(cards[0]).toHaveTextContent("Voice: Bhavani");
    expect(cards[2]).toHaveTextContent("Outbound");
    expect(document.querySelector(".lsp")?.textContent).not.toMatch(/transcript/i);
  });
  it("plays one call at a time: a second press stops the first, a press on the playing one pauses it, the strip fills while it plays", () => {
    render(<LandingSamplesClient samples={SAMPLES} first="te" words={words} />);
    const first = screen.getByRole("button", { name: "Play: what saree te" });
    fireEvent.click(first);
    expect(instances).toHaveLength(1);
    expect(instances[0].src).toBe("/samples/saree-te.mp3");
    expect(screen.getByRole("button", { name: "Pause: what saree te" })).toHaveAttribute("aria-pressed", "true");
    act(() => { instances[0].currentTime = 35.2; instances[0].fire("timeupdate"); });
    expect((document.querySelector(".lsp-card[data-playing='1'] progress") as HTMLProgressElement).value).toBe(35.2);
    fireEvent.click(screen.getByRole("button", { name: "Play: what clinic te" }));
    expect(instances).toHaveLength(1); // the same audio element
    expect(instances[0].src).toBe("/samples/clinic-te.mp3");
    expect(document.querySelectorAll(".lsp-card[data-playing='1']")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Pause: what clinic te" }));
    expect(instances[0].paused).toBe(true);
    expect(document.querySelectorAll(".lsp-card[data-playing='1']")).toHaveLength(0);
  });
  it("stops when the call ends, and when the language is changed", () => {
    render(<LandingSamplesClient samples={SAMPLES} first="te" words={words} />);
    fireEvent.click(screen.getByRole("button", { name: "Play: what saree te" }));
    act(() => instances[0].fire("ended"));
    expect(document.querySelectorAll(".lsp-card[data-playing='1']")).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "Play: what saree te" }));
    fireEvent.click(screen.getByRole("button", { name: "English" }));
    expect(instances[0].paused).toBe(true);
  });
  it("has no inline style next to a class in the cards", () => {
    render(<LandingSamplesClient samples={SAMPLES} first="te" words={words} />);
    expect(document.querySelectorAll("[style]")).toHaveLength(0);
  });
});

describe("the section on the home page", () => {
  const t = siteT("en");
  it("is not drawn without an approved sample", () => {
    expect(render(<V9LandingSamples t={t} lang="en" samples={[]} />).container).toBeEmptyDOMElement();
  });
  it("is drawn with the one short line under it, and the id the hero link scrolls to", () => {
    const { container } = render(<V9LandingSamples t={t} lang="te" samples={SAMPLES} />);
    expect(container.querySelector("#sample-calls")).not.toBeNull();
    expect(container).toHaveTextContent("Scripted AI demos with made-up businesses. Both voices are AI.");
    expect(container.querySelectorAll(".lsp-grid, .smp-list")).toBeDefined();
  });
});
