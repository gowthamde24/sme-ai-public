import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { siteT } from "@/i18n/site";
import type { LandingSample } from "@/lib/site/landing-samples-types";
import { silentModeMayMute } from "@/lib/site/sample-player";
import { scramble } from "@/lib/site/scramble";

import { LandingSamplesClient } from "./landing-samples-client";
import { V9LandingSamples } from "./LandingSamples";

const mk = (kind: LandingSample["kind"], language: LandingSample["language"], slot: number, over: Partial<LandingSample> = {}): LandingSample => ({
  id: `${kind}-${language}`, language, kind, slot, seconds: 70.4, outbound: false, type: `type ${kind}`, what: `what ${kind} ${language}`, ...over,
});
const words = { play: "Play: {what}", pause: "Pause: {what}", tagIn: "Inbound", tagOut: "Outbound", langAria: "Language", fail: "Could not play it.", silent: "No sound? Turn off silent mode." };
const SAMPLES = [mk("saree", "te", 1), mk("clinic", "te", 2), mk("car", "te", 8, { outbound: true }), mk("saree", "en", 1), mk("saree", "hi", 1)];

// the browser's sound pieces and this site's own route, faked: what is asked for, and what the one shared player starts and stops
let sources: FakeSource[];
let contexts: FakeContext[];
let asked: string[];
let refuse: number | null;
class FakeSource {
  buffer: { duration: number; id: string } | null = null;
  onended: (() => void) | null = null;
  startedFrom: number | null = null;
  stopped = false;
  connect() {}
  disconnect() {}
  start(_when: number, from: number) { this.startedFrom = from; }
  stop() { this.stopped = true; }
}
// which sounds are started: the one-sample silent start inside each tap is not one of them
const heard = () => sources.filter((x) => x.buffer?.id);
let decodeLater: (() => void)[] | null;
class FakeContext {
  currentTime = 0;
  sampleRate = 48000;
  state = "suspended";
  onstatechange: (() => void) | null = null;
  destination = {};
  createBuffer() { return { duration: 0, id: "" }; }
  closed = false;
  constructor() { contexts.push(this); }
  resume() { this.state = "running"; return Promise.resolve(); }
  close() { this.closed = true; return Promise.resolve(); }
  createBufferSource() { const s = new FakeSource(); sources.push(s); return s; }
  // the callback form, as old iPhones have it
  decodeAudioData(data: ArrayBuffer, done: (b: { duration: number; id: string }) => void) {
    const finish = () => done({ duration: 70, id: new TextDecoder().decode(data) });
    if (decodeLater) decodeLater.push(finish);
    else queueMicrotask(finish);
  }
}
const KEY = new Uint8Array([7, 11, 13]);
beforeEach(() => {
  sources = [];
  contexts = [];
  asked = [];
  refuse = null;
  decodeLater = null;
  vi.stubGlobal("AudioContext", FakeContext);
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    asked.push(`${init?.method ?? "GET"} ${url.replace(/\?t=.*$/, "?t")}`);
    expect(new Headers(init?.headers).get("x-s19-play")).toBe("1");
    if (refuse) return new Response(null, { status: refuse });
    if (init?.method === "POST") return Response.json({ t: "ticket", k: btoa(String.fromCharCode(...KEY)) });
    return new Response(scramble(new TextEncoder().encode(url.split("?")[0]), KEY));
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); });
const press = async (name: string) => { await act(async () => { fireEvent.click(screen.getByRole("button", { name })); await new Promise((r) => setTimeout(r, 0)); }); };
const lit = () => document.querySelectorAll(".lsp-card[data-playing='1']");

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
    expect(document.querySelector(".lsp")?.textContent).not.toMatch(/Voice:|Bhavani|Simran/); // no voice names on the public page (owner, 11 Dec 2026)
    expect(cards[2]).toHaveTextContent("Outbound");
    expect(document.querySelector(".lsp")?.textContent).not.toMatch(/transcript/i);
  });
  it("fetches a sound only on a press, from this site's own route, and plays it from memory: no audio element and no address of a file on the page", async () => {
    render(<LandingSamplesClient samples={SAMPLES} first="te" words={words} />);
    expect(asked).toEqual([]);
    await press("Play: what saree te");
    expect(asked).toEqual(["POST /listen/saree-te", "GET /listen/saree-te?t"]);
    expect(heard()).toHaveLength(1);
    expect(heard()[0].buffer?.id).toBe("/listen/saree-te"); // unscrambled back to what was sent
    expect(screen.getByRole("button", { name: "Pause: what saree te" })).toHaveAttribute("aria-pressed", "true");
    expect(document.querySelectorAll("audio, a[download], source")).toHaveLength(0);
    expect(document.body.innerHTML).not.toMatch(/\.mp3|blob:|\/samples\//);
    expect(fireEvent.contextMenu(document.querySelector(".lsp") as Element)).toBe(false);
  });
  it("plays one call at a time: the strip fills, a pause keeps its place without asking again, another card stops the first", async () => {
    render(<LandingSamplesClient samples={SAMPLES} first="te" words={words} />);
    await press("Play: what saree te");
    await act(async () => { contexts[0].currentTime = 35.2; await new Promise((r) => setTimeout(r, 260)); });
    expect((lit()[0].querySelector("progress") as HTMLProgressElement).value).toBeCloseTo(35.2);
    await press("Pause: what saree te");
    expect(heard()[0].stopped).toBe(true);
    expect(lit()).toHaveLength(0);
    await press("Play: what saree te");
    expect(heard()[1].startedFrom).toBeCloseTo(35.2);
    expect(asked).toHaveLength(2);
    await press("Play: what clinic te");
    expect(contexts).toHaveLength(1); // one shared player
    expect(heard()[1].stopped).toBe(true);
    expect(heard()[2].startedFrom).toBe(0);
    expect(lit()).toHaveLength(1);
  });
  it("stops when the call ends, when the language is changed, and when the page goes", async () => {
    const view = render(<LandingSamplesClient samples={SAMPLES} first="te" words={words} />);
    await press("Play: what saree te");
    act(() => heard()[0].onended?.());
    expect(lit()).toHaveLength(0);
    await press("Play: what saree te");
    await press("English");
    expect(heard()[1].stopped).toBe(true);
    view.unmount();
    expect(contexts[0].closed).toBe(true);
  });
  it("says so on the card when the sound cannot be had, and a second press while it is loading cancels", async () => {
    render(<LandingSamplesClient samples={SAMPLES} first="te" words={words} />);
    refuse = 429;
    await press("Play: what saree te");
    expect(screen.getByRole("status")).toHaveTextContent("Could not play it.");
    expect(lit()).toHaveLength(0);
    refuse = null;
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Play: what clinic te" }));
    });
    // still loading or already playing: the next press never leaves two sounding
    await press("Pause: what clinic te");
    expect(lit()).toHaveLength(0);
    expect(heard().filter((x) => !x.stopped)).toHaveLength(0);
  });
  it("a slower, older press never silences the newer one: A is still decoding when B is pressed, and B is what sounds", async () => {
    render(<LandingSamplesClient samples={SAMPLES} first="te" words={words} />);
    decodeLater = [];
    await press("Play: what saree te");
    await press("Play: what clinic te");
    expect(decodeLater).toHaveLength(2);
    await act(async () => { decodeLater![1](); await new Promise((r) => setTimeout(r, 0)); });
    await act(async () => { decodeLater![0](); await new Promise((r) => setTimeout(r, 0)); });
    expect(heard().map((x) => [x.buffer?.id, x.stopped])).toEqual([["/listen/clinic-te", false]]);
    expect(screen.getByRole("button", { name: "Pause: what clinic te" })).toBeInTheDocument();
    expect(lit()).toHaveLength(1);
  });
  it("shows the call as paused, with its place kept, when the device itself stops the sound", async () => {
    render(<LandingSamplesClient samples={SAMPLES} first="te" words={words} />);
    await press("Play: what saree te");
    act(() => { contexts[0].currentTime = 12; contexts[0].state = "interrupted"; contexts[0].onstatechange?.(); });
    expect(heard()[0].stopped).toBe(true);
    expect(lit()).toHaveLength(0);
    await press("Play: what saree te");
    expect(heard()[1].startedFrom).toBeCloseTo(12);
    expect(asked).toHaveLength(2);
  });
  it("tells only an iPhone that cannot be asked to play as media to leave silent mode", async () => {
    render(<LandingSamplesClient samples={SAMPLES} first="te" words={words} />);
    await press("Play: what saree te");
    expect(screen.queryByText("No sound? Turn off silent mode.")).toBeNull();
    cleanup();
    vi.stubGlobal("navigator", { userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 15_6 like Mac OS X)", maxTouchPoints: 5 });
    render(<LandingSamplesClient samples={SAMPLES} first="te" words={words} />);
    await press("Play: what saree te");
    expect(screen.getByText("No sound? Turn off silent mode.")).toBeInTheDocument();
    expect(silentModeMayMute()).toBe(true);
    vi.stubGlobal("navigator", { userAgent: "iPhone", maxTouchPoints: 5, audioSession: {} });
    expect(silentModeMayMute()).toBe(false);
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
