import { act, cleanup, render, screen } from "@testing-library/react";
import * as React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: nav.refresh, push: nav.push }) }));
vi.mock("./LazyLive", () => ({ LiveControls: () => null }));

import { wordsFor } from "@/i18n/app-words";

import { PanelIslands, type IslandsProps, type Line } from "./PanelIslands";

const W = wordsFor("en", ["calls6.", "ph."], []);
const T = "66666666-6666-4666-8666-666666666666";
const C = "33333333-3333-4333-8333-333333333333";
const props = (over: Partial<IslandsProps> = {}): IslandsProps => ({ words: W, base: `/app/tenants/${T}`, callId: C, live: true, speaker: "Ravi", language: "te", lines: [{ who: "assistant", text: "Namaste", textEn: null }], canRead: true, whenText: null, outcome: { kind: "none" } as IslandsProps["outcome"], leadId: null, approve: null, teach: null, liveControls: null, ...over });
const body = (over: Record<string, unknown> = {}) => ({ live: true, state: "in_progress", ended: false, can_whisper: true, source: "memory", lines: [], next: 1, ...over });
const reply = (json: unknown, status = 200) => ({ ok: status >= 200 && status < 300, status, json: async () => json }) as Response;
const fetchMock = vi.fn();
const tick = async (ms = 2000) => {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
};
const shown = () => Array.from(document.querySelectorAll('[data-part="call-transcript"] li')).map((li) => li.textContent ?? "");

beforeEach(() => {
  vi.useFakeTimers();
  nav.refresh.mockReset();
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "visible" });
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("the live panel asks for new lines by itself (owner, 2 Dec: faster live updates)", () => {
  it("every 2 seconds it asks the web's own route with how many lines it holds, and a new line shows without a page read", async () => {
    fetchMock.mockResolvedValue(reply(body({ lines: [{ i: 0, who: "assistant", text: "Namaste", text_en: null }, { i: 1, who: "caller", text: "Hi", text_en: null }], next: 2 })));
    render(<PanelIslands {...props()} />);
    expect(fetchMock).not.toHaveBeenCalled();
    await tick(1999);
    expect(fetchMock).not.toHaveBeenCalled();
    await tick(1);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe(`/app/tenants/${T}/calls/${C}/lines?after=1`);
    expect(shown().join("|")).toContain("Hi");
    expect(nav.refresh).not.toHaveBeenCalled();
    fetchMock.mockResolvedValue(reply(body({ lines: [{ i: 0, who: "assistant", text: "Namaste", text_en: null }, { i: 1, who: "caller", text: "Hi", text_en: null }], next: 2 })));
    await tick();
    expect(fetchMock.mock.calls[1][0]).toBe(`/app/tenants/${T}/calls/${C}/lines?after=2`);
  });
  it("a late English gloss replaces its line (no new line)", async () => {
    fetchMock.mockResolvedValue(reply(body({ lines: [{ i: 0, who: "assistant", text: "Namaste", text_en: "Hello" }], next: 1 })));
    render(<PanelIslands {...props()} />);
    await tick();
    expect(shown()).toHaveLength(1);
    expect(shown()[0]).toContain("Hello");
  });
  it("a tab that is not in view asks nothing", async () => {
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "hidden" });
    fetchMock.mockResolvedValue(reply(body()));
    render(<PanelIslands {...props()} />);
    await tick(10000);
    expect(fetchMock).not.toHaveBeenCalled();
  });
  it("a finished call, or a person who may not read, asks nothing", async () => {
    render(<PanelIslands {...props({ live: false })} />);
    render(<PanelIslands {...props({ canRead: false, lines: null })} />);
    await tick(10000);
    expect(fetchMock).not.toHaveBeenCalled();
  });
  it("a failure waits twice as long each time (2, 4, 8 s) and a good answer goes back to 2 s", async () => {
    fetchMock.mockRejectedValue(new Error("down"));
    render(<PanelIslands {...props()} />);
    await tick(2000);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    await tick(3999);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    await tick(1);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    await tick(7999);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    await tick(1);
    expect(fetchMock).toHaveBeenCalledTimes(3);
    fetchMock.mockResolvedValue(reply(body()));
    await tick(16000);
    expect(fetchMock).toHaveBeenCalledTimes(4);
    await tick(2000);
    expect(fetchMock).toHaveBeenCalledTimes(5);
  });
  it("a body that is not the contract counts as a failure and draws nothing", async () => {
    fetchMock.mockResolvedValue(reply({ nonsense: true }));
    render(<PanelIslands {...props()} />);
    await tick();
    expect(shown()).toHaveLength(1);
    await tick(3000);
    expect(fetchMock).toHaveBeenCalledTimes(1); // waiting 4 s now
  });
  it("401, 403 and 404 stop it for good (the page's own 5 s read goes on)", async () => {
    for (const status of [401, 403, 404]) {
      cleanup();
      fetchMock.mockReset().mockResolvedValue(reply({}, status));
      render(<PanelIslands {...props()} />);
      await tick();
      await tick(30000);
      expect(fetchMock).toHaveBeenCalledTimes(1);
      expect(nav.refresh).not.toHaveBeenCalled();
    }
  });
  it("hang-up (live:false, state ending) does NOT stop it; ended:true reads the page once and stops", async () => {
    fetchMock.mockResolvedValueOnce(reply(body({ live: false, state: "ending", next: 1 })));
    render(<PanelIslands {...props()} />);
    await tick();
    expect(nav.refresh).not.toHaveBeenCalled();
    fetchMock.mockResolvedValueOnce(reply(body({ live: false, state: "completed", ended: true, lines: [{ i: 1, who: "assistant", text: "Bye", text_en: null }], next: 2 })));
    await tick();
    expect(nav.refresh).toHaveBeenCalledTimes(1);
    expect(shown().join("|")).toContain("Bye");
    await tick(30000);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
  it("when the page says 'not live' before the record is closed it keeps asking, then reads the page and gives up after 15 asks", async () => {
    fetchMock.mockResolvedValue(reply(body({ live: false, state: "ending" })));
    const view = render(<PanelIslands {...props()} />);
    await tick(); // first ask while the page still says live
    view.rerender(<PanelIslands {...props({ live: false })} />);
    for (let i = 0; i < 20; i++) await tick();
    expect(nav.refresh).toHaveBeenCalledTimes(1);
    const asked = fetchMock.mock.calls.length;
    await tick(30000);
    expect(fetchMock.mock.calls.length).toBe(asked);
  });
  it("the page's own full read merges in: its lines win, an English gloss already held is kept, extra live lines stay", async () => {
    fetchMock.mockResolvedValue(reply(body({ lines: [{ i: 0, who: "assistant", text: "Namaste", text_en: "Hello" }, { i: 1, who: "caller", text: "Hi", text_en: null }], next: 2 })));
    const view = render(<PanelIslands {...props()} />);
    await tick();
    const fromPage: Line[] = [{ who: "assistant", text: "Namaste", textEn: null }];
    view.rerender(<PanelIslands {...props({ lines: fromPage })} />);
    const text = shown().join("|");
    expect(text).toContain("Hello");
    expect(text).toContain("Hi");
  });
  it("a live call shows its last eight lines; a finished call shows them all", async () => {
    const many: Line[] = Array.from({ length: 12 }, (_, i) => ({ who: i % 2 ? "caller" : "assistant", text: `Line ${i}`, textEn: null }));
    const live = render(<PanelIslands {...props({ lines: many })} />);
    expect(shown()).toHaveLength(8);
    expect(shown()[0]).toContain("Line 4");
    live.unmount();
    render(<PanelIslands {...props({ lines: many, live: false })} />);
    expect(screen.getAllByText(/^Line \d+$/)).toHaveLength(12);
  });
});
