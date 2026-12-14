import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { siteT } from "@/i18n/site";
import { SITE_LANGS } from "@/i18n/site-lang";
import { voiceGalleryOn } from "@/lib/site/voice-gallery";
import { parseGallery } from "@/lib/site/voice-gallery-types";

vi.mock("./lazy", async () => ({ GalleryOpenerLazy: (await import("./gallery-opener")).GalleryOpener }));

import { Gallery, type GalleryWords } from "./gallery";
import { GalleryOpener } from "./gallery-opener";
import { V9VoiceGallery } from "./VoiceGallery";

const WEB = path.resolve(__dirname, "../../../..");
const voice = (id: string, over: Record<string, unknown> = {}) => ({ id, language: "te", name: `Voice ${id}`, gender: "female", ...over });
const manifest = (...voices: unknown[]) => ({ version: 1, voices });

const WORDS: GalleryWords = { open: "Hear all the voices", close: "Close", label: "All of these are AI voices.", tag: "AI-generated scripted demo", play: "Play", stop: "Stop", lang: "Language", female: "Woman", male: "Man", loading: "Loading", failed: "The list could not be read.", failedOne: "Could not play." };

type Made = { src: string; preload: string; play: ReturnType<typeof vi.fn>; pause: ReturnType<typeof vi.fn>; onended: (() => void) | null; onerror: (() => void) | null };
const made: Made[] = [];
const answer = (body: unknown, ok = true) => vi.fn(async () => ({ ok, json: async () => body }) as unknown as Response);
beforeEach(() => {
  made.length = 0;
  vi.stubGlobal("Audio", class { src = ""; preload = ""; play = vi.fn(async () => undefined); pause = vi.fn(); onended = null; onerror = null; constructor() { made.push(this as unknown as Made); } });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("the gallery's manifest", () => {
  it("takes good voices, and the sound file's address comes from the id alone", () => {
    expect(parseGallery(manifest(voice("a_1", { src: "https://elsewhere.test/x.mp3", file: "../x.mp3" })))).toEqual([{ id: "a_1", language: "te", name: "Voice a_1", gender: "female", src: "/samples/voices/a_1.mp3" }]);
  });
  it("leaves out anything wrong, and a second voice with the same id", () => {
    for (const over of [{ id: "../a" }, { id: "A" }, { id: "" }, { language: "fr" }, { name: " " }, { name: "x".repeat(41) }, { gender: "other" }]) expect(parseGallery(manifest(voice("a", over))), JSON.stringify(over)).toEqual([]);
    for (const json of [null, [], {}, { version: 2, voices: [voice("a")] }, { version: 1, voices: "a" }]) expect(parseGallery(json)).toEqual([]);
    expect(parseGallery(manifest(voice("a"), voice("a"), null, "b"))).toHaveLength(1);
  });
  it("never shows a removed voice, even when the manifest names it and its file is there", () => {
    expect(parseGallery(manifest(voice("te-pooja_conversation"), voice("a"))).map((v) => v.id)).toEqual(["a"]);
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "gallery-"));
    fs.writeFileSync(path.join(dir, "manifest.json"), JSON.stringify(manifest(voice("te-pooja_conversation"))));
    fs.writeFileSync(path.join(dir, "te-pooja_conversation.mp3"), "x");
    expect(voiceGalleryOn("1", dir)).toBe(false);
    fs.rmSync(dir, { recursive: true, force: true });
  });
  it("switches the section on only with VOICE_GALLERY=1, a readable manifest and at least one sound file", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "gallery-"));
    expect(voiceGalleryOn("1", dir)).toBe(false);
    fs.writeFileSync(path.join(dir, "manifest.json"), JSON.stringify(manifest(voice("a"))));
    expect(voiceGalleryOn("1", dir)).toBe(false);
    fs.writeFileSync(path.join(dir, "a.mp3"), "x");
    expect(voiceGalleryOn("1", dir)).toBe(true);
    for (const flag of ["", "0", "mock", "true"]) expect(voiceGalleryOn(flag, dir), flag).toBe(false);
    vi.stubEnv("VOICE_GALLERY", "");
    expect(voiceGalleryOn(undefined, dir)).toBe(false);
    fs.writeFileSync(path.join(dir, "manifest.json"), "{broken");
    expect(voiceGalleryOn("1", dir)).toBe(false);
    fs.rmSync(dir, { recursive: true, force: true });
  });
  it("cannot be committed by accident, nor can a voice file (the repository is public)", () => {
    for (const file of ["public/samples/voices/manifest.json", "public/samples/voices/a.mp3"]) expect(() => execFileSync("git", ["check-ignore", "-q", file], { cwd: WEB }), file).not.toThrow();
  });
  it("is what the preparing script writes: only listed voices of the catalogue that have a file; a removed voice is neither copied nor left over", () => {
    const catalogue = (JSON.parse(fs.readFileSync(path.resolve(WEB, "../../services/ai-api/app/conversation/data/voices.json"), "utf8")) as { catalogue: { id: string; listed?: boolean }[] }).catalogue;
    const listed = catalogue.filter((v) => v.listed !== false && v.id !== "te-pooja_conversation").slice(0, 2);
    const from = fs.mkdtempSync(path.join(os.tmpdir(), "voices-from-"));
    const to = fs.mkdtempSync(path.join(os.tmpdir(), "voices-to-"));
    for (const v of listed) fs.writeFileSync(path.join(from, `${v.id}.mp3`), "x");
    for (const name of ["not-in-the-catalogue", "te-pooja_conversation"]) fs.writeFileSync(path.join(from, `${name}.mp3`), "x");
    fs.writeFileSync(path.join(to, "te-pooja_conversation.mp3"), "left by an earlier run");
    execFileSync(process.execPath, [path.join(WEB, "scripts/voice-gallery.mjs"), from, to], { stdio: "pipe" });
    const written = parseGallery(JSON.parse(fs.readFileSync(path.join(to, "manifest.json"), "utf8")));
    expect(written.map((v) => v.id)).toEqual(listed.map((v) => v.id));
    expect(fs.readdirSync(to).sort()).toEqual([...listed.map((v) => `${v.id}.mp3`), "manifest.json"].sort());
    for (const dir of [from, to]) fs.rmSync(dir, { recursive: true, force: true });
  });
});

describe("the section", () => {
  it("is not in the page unless it is switched on (the default)", () => {
    vi.stubEnv("VOICE_GALLERY", "");
    expect(renderToStaticMarkup(<V9VoiceGallery t={siteT("en")} lang="en" />)).toBe("");
  });
  it("switched on, is one button in every site language: no voice, no sound element, no file address", () => {
    for (const lang of SITE_LANGS) {
      const out = renderToStaticMarkup(<V9VoiceGallery t={siteT(lang)} lang={lang} on />);
      expect(out, lang).toContain('id="all-voices"');
      expect(out, lang).not.toMatch(/v9\.vg\.|<audio|\.mp3|data-voice/);
      expect(out.match(/<button/g), lang).toHaveLength(1);
      expect(out, lang).toContain(lang === "kn" ? "ಎಐ" : "AI"); // Kannada in Kannada letters (owner, 14 Dec 2026)
    }
  });
});

describe("the opener and the list", () => {
  it("fetches nothing and makes no sound element until pressed, then reads the list once", async () => {
    const fetched = answer(manifest(voice("a")));
    vi.stubGlobal("fetch", fetched);
    render(<GalleryOpener words={WORDS} first="te" />);
    expect(fetched).not.toHaveBeenCalled();
    const open = screen.getByRole("button", { name: "Hear all the voices" });
    expect(open).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(open);
    await screen.findByRole("button", { name: "Play: Voice a" });
    expect(fetched).toHaveBeenCalledTimes(1);
    expect(fetched).toHaveBeenCalledWith("/samples/voices/manifest.json");
    expect(made).toHaveLength(0);
    expect(screen.getByRole("button", { name: "Close" })).toHaveAttribute("aria-expanded", "true");
  });
  it("marks every voice as an AI-generated scripted demo, with no browser audio control and so no download control", async () => {
    vi.stubGlobal("fetch", answer(manifest(voice("a"), voice("b", { gender: "male" }))));
    const { container } = render(<Gallery words={WORDS} first="te" />);
    await screen.findByRole("button", { name: "Play: Voice a" });
    const cards = [...container.querySelectorAll("[data-voice]")];
    expect(cards).toHaveLength(2);
    for (const card of cards) expect(card).toHaveTextContent("AI-generated scripted demo");
    expect(container.querySelector("audio, a[download], a[href$='.mp3']")).toBeNull();
    expect(screen.getByText("All of these are AI voices.")).toBeInTheDocument();
  });
  it("shows one language at a time, starting with the page's when it has voices", async () => {
    vi.stubGlobal("fetch", answer(manifest(voice("a"), voice("h", { language: "hi" }))));
    render(<Gallery words={WORDS} first="hi" />);
    await screen.findByRole("button", { name: "Play: Voice h" });
    expect(screen.queryByRole("button", { name: "Play: Voice a" })).toBeNull();
    expect(screen.getByRole("button", { name: "हिन्दी" })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: "తెలుగు" }));
    expect(screen.getByRole("button", { name: "Play: Voice a" })).toBeInTheDocument();
  });
  it("plays one voice at a time from one sound element, and stops it on a language change and on leaving", async () => {
    vi.stubGlobal("fetch", answer(manifest(voice("a"), voice("b"), voice("h", { language: "hi" }))));
    const view = render(<Gallery words={WORDS} first="te" />);
    fireEvent.click(await screen.findByRole("button", { name: "Play: Voice a" }));
    expect(made).toHaveLength(1);
    expect(made[0]).toMatchObject({ src: "/samples/voices/a.mp3", preload: "none" });
    fireEvent.click(screen.getByRole("button", { name: "Play: Voice b" }));
    expect(made).toHaveLength(1);
    expect(made[0].src).toBe("/samples/voices/b.mp3");
    expect(screen.getAllByRole("button", { name: /^Stop:/ })).toHaveLength(1);
    act(() => made[0].onended!());
    expect(screen.queryByRole("button", { name: /^Stop:/ })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Play: Voice b" }));
    const before = made[0].pause.mock.calls.length;
    fireEvent.click(screen.getByRole("button", { name: "हिन्दी" }));
    expect(made[0].pause.mock.calls.length).toBe(before + 1);
    view.unmount();
    expect(made[0].pause.mock.calls.length).toBe(before + 2);
  });
  it("says when a voice cannot be played, beside that voice", async () => {
    vi.stubGlobal("fetch", answer(manifest(voice("a"), voice("b"))));
    render(<Gallery words={WORDS} first="te" />);
    fireEvent.click(await screen.findByRole("button", { name: "Play: Voice a" }));
    act(() => made[0].onerror!());
    expect(screen.getByRole("alert")).toHaveTextContent("Could not play.");
    expect(screen.getByRole("alert").closest("[data-voice]")).toHaveAttribute("data-voice", "a");
  });
  it("says so when the list cannot be read, whatever the reason", async () => {
    for (const reply of [answer({}, false), answer(manifest()), vi.fn(async () => Promise.reject(new Error("offline")))]) {
      vi.stubGlobal("fetch", reply);
      render(<Gallery words={WORDS} first="te" />);
      await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("The list could not be read."));
      cleanup();
    }
  });
});
