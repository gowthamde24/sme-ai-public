import { act, cleanup, configure, fireEvent, render, screen, waitFor } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

// the mic follows the focus in a frame or two (its box, then its button): waits are for that, never fixed sleeps; a loaded CI machine needs more than the 1 s default (flaky red on main, 5 Dec 2026)
configure({ asyncUtilTimeout: 5000 });

import { NO_FRAME_DATA } from "../contract";
import { FrameDataSlot } from "../frame-store";
import { AskVoiceContext } from "../today/ask/ask-store";
import { DictationAttach } from "./DictationAttach";
import GlobalDictation, { eligible } from "./GlobalDictation";
import { VoiceInputOptionsContext } from "./use-voice-input";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const VOICE = { words: {}, url: "wss://x", language: "te" as const, languageNames: { te: "తెలుగు", en: "English", hi: "हिन्दी", kn: "ಕನ್ನಡ", ta: "தமிழ்", ml: "മലയാളം", mr: "मराठी" }, tokenUrl: "/t", speechUrl: "/s" };
const recorder = { start: vi.fn(async () => undefined), stop: vi.fn(async () => new Blob([new Uint8Array(64)], { type: "audio/webm" })), cancel: vi.fn(), level: () => 0 };
const draw = (children: React.ReactNode, o: { supported?: boolean; school?: boolean } = {}) =>
  render(
    <>
      <FrameDataSlot data={{ ...NO_FRAME_DATA, v4: true, pack: o.school ? ({ modules: ["programmes"] } as never) : null }} />
      <AskVoiceContext.Provider value={VOICE}>
        <VoiceInputOptionsContext.Provider value={{ recorderFactory: () => recorder, supported: o.supported !== false }}>
          {children}
          <GlobalDictation />
        </VoiceInputOptionsContext.Provider>
      </AskVoiceContext.Provider>
    </>,
  );
const mic = () => document.querySelector("[data-global-mic] [data-part=mic]");
const sized = (el: HTMLElement) => {
  el.getBoundingClientRect = () => ({ left: 10, top: 10, width: 300, height: 48, right: 310, bottom: 58, x: 10, y: 10, toJSON: () => ({}) }) as DOMRect;
  return el;
};

describe("the microphone on every text box", () => {
  it("a plain text box gets ONE microphone when it is focused, and loses it when the focus goes elsewhere", async () => {
    draw(
      <>
        <input aria-label="Business name" type="text" ref={(e) => void (e && sized(e))} />
        <button type="button">other</button>
      </>,
    );
    expect(mic()).toBeNull();
    act(() => screen.getByLabelText("Business name").focus());
    await waitFor(() => expect(mic()).not.toBeNull());
    expect(document.querySelectorAll("[data-global-mic] [data-part=mic]")).toHaveLength(1);
    expect(mic()).toHaveAttribute("aria-label", "Speak instead of typing");
    act(() => screen.getByRole("button", { name: "other" }).focus());
    await waitFor(() => expect(mic()).toBeNull());
  });
  it("the language is a small button INSIDE the field's own row beside the mic (the field keeps room for both); nothing hangs under the field", async () => {
    draw(<input aria-label="first" type="text" ref={(e) => void (e && sized(e))} />);
    act(() => screen.getByLabelText("first").focus());
    await waitFor(() => expect(mic()).not.toBeNull());
    const chip = document.querySelector("[data-global-mic] [data-part=hear]") as HTMLElement;
    expect(chip).not.toBeNull();
    expect(chip.className).toContain("right-12"); // left of the mic, inside the field
    expect(chip).toHaveTextContent("తెలుగు"); // just the language, no sentence
    expect(screen.getByLabelText("first").style.paddingRight).toBe("176px");
    expect(document.querySelector("[data-global-mic] [data-part=mic-panel]")).toBeNull(); // idle: no label under or over anything
    expect(screen.getByLabelText("first").style.marginBottom).toBe("");
  });
  it("a textarea and a search box get it too; the field keeps room for the button", async () => {
    draw(
      <>
        <textarea aria-label="Notes" ref={(e) => void (e && sized(e))} />
        <input aria-label="Find" type="search" ref={(e) => void (e && sized(e))} />
      </>,
    );
    act(() => screen.getByLabelText("Notes").focus());
    await waitFor(() => expect(mic()).not.toBeNull());
    await waitFor(() => expect((screen.getByLabelText("Notes") as HTMLElement).style.paddingRight).toBe("176px"));
    act(() => screen.getByLabelText("Find").focus());
    // the mic follows the focus in two steps (its box, then its button): wait for the button itself, never for a fixed time
    await waitFor(() => expect(document.querySelectorAll("[data-global-mic]")).toHaveLength(1));
    await waitFor(() => expect(mic()).not.toBeNull());
    await waitFor(() => expect((screen.getByLabelText("Notes") as HTMLElement).style.paddingRight).toBe("")); // given back
  });

  // the exclusion list: the same rule as every other microphone (voiceAllowed), checked again on the global one
  const EXCLUDED: [string, Record<string, string>][] = [
    ["password", { type: "password" }],
    ["one-time code (autocomplete)", { type: "text", autoComplete: "one-time-code" }],
    ["one-time code (name)", { type: "text", name: "otp" }],
    ["phone number (type)", { type: "tel" }],
    ["phone number (name)", { type: "text", name: "mobile" }],
    ["e-mail (type)", { type: "email" }],
    ["e-mail (name)", { type: "text", name: "email" }],
    ["number", { type: "number" }],
    ["number (inputmode)", { type: "text", inputMode: "numeric" }],
    ["web address", { type: "url" }],
    ["card number", { type: "text", autoComplete: "cc-number" }],
    ["bank account", { type: "text", name: "bank_account" }],
    ["UPI id", { type: "text", name: "upi" }],
    ["IFSC", { type: "text", name: "ifsc" }],
    ["GSTIN", { type: "text", name: "gstin" }],
    ["PAN", { type: "text", name: "pan" }],
    ["opted out", { type: "text", "data-voice": "never" }],
    ["checkbox", { type: "checkbox" }],
    ["file", { type: "file" }],
    ["date", { type: "date" }],
  ];
  for (const [what, attrs] of EXCLUDED)
    it(`${what}: no microphone`, async () => {
      draw(<input aria-label="field" ref={(e) => void (e && sized(e))} {...(attrs as React.InputHTMLAttributes<HTMLInputElement>)} />);
      expect(eligible(screen.getByLabelText("field"))).toBe(false);
      act(() => screen.getByLabelText("field").focus());
      await new Promise((r) => setTimeout(r, 40));
      expect(mic()).toBeNull();
    });
  it("a disabled or read-only box, and a box that already has a microphone of its own, get none", async () => {
    draw(
      <>
        <input aria-label="off" disabled />
        <input aria-label="ro" readOnly />
        <div>
          <input aria-label="own" type="text" ref={(e) => void (e && sized(e))} />
          <button type="button" data-voice-mic="" aria-label="Speak instead of typing">mic</button>
        </div>
      </>,
    );
    for (const name of ["ro", "own"]) {
      act(() => screen.getByLabelText(name).focus());
      await new Promise((r) => setTimeout(r, 40));
      expect(document.querySelector("[data-global-mic]")).toBeNull();
    }
  });
  it("where the browser cannot record there is no microphone at all; in a school workspace only a box marked allow gets one", async () => {
    draw(<input aria-label="x" type="text" ref={(e) => void (e && sized(e))} />, { supported: false });
    act(() => screen.getByLabelText("x").focus());
    await new Promise((r) => setTimeout(r, 40));
    expect(mic()).toBeNull();
    cleanup();
    draw(<input aria-label="y" type="text" ref={(e) => void (e && sized(e))} />, { school: true });
    act(() => screen.getByLabelText("y").focus());
    await new Promise((r) => setTimeout(r, 40));
    expect(mic()).toBeNull();
  });
});

describe("DictationAttach: nothing is loaded until the first focus in a text box", () => {
  it("draws nothing before; a focus in a button does not load it; a focus in a text box does", async () => {
    draw(
      <>
        <DictationAttach />
        <button type="button">b</button>
        <input aria-label="t" type="text" ref={(e) => void (e && sized(e))} />
      </>,
    );
    act(() => screen.getByRole("button", { name: "b" }).focus());
    await new Promise((r) => setTimeout(r, 30));
    expect(mic()).toBeNull();
    act(() => screen.getByLabelText("t").focus());
    await waitFor(() => expect(mic()).not.toBeNull());
  });

  it("the field is at least 40 px tall and its focus ring touches its border (one ring) while the mic is on it, and both are given back", async () => {
    draw(<input aria-label="short" type="text" ref={(e) => void (e && sized(e))} />);
    const f = screen.getByLabelText("short");
    act(() => f.focus());
    await waitFor(() => expect(mic()).not.toBeNull());
    expect(f.style.getPropertyValue("outline-offset")).toBe("0px");
    expect(f.style.getPropertyPriority("padding-right")).toBe("important");
    act(() => f.blur());
    await waitFor(() => expect(f.style.getPropertyValue("outline-offset")).toBe(""));
    expect(f.style.getPropertyValue("padding-right")).toBe("");
  });
});

void fireEvent;

describe("the field never becomes wider than its column (owner bug on staging, 5 Dec 2026: the test-call box ran past its card)", () => {
  const inRow = (rowWidth: number, fieldWidth: number) => {
    const row = document.createElement("div");
    Object.defineProperty(row, "clientWidth", { value: rowWidth, configurable: true });
    document.body.appendChild(row);
    const input = document.createElement("textarea");
    input.setAttribute("aria-label", "About");
    input.getBoundingClientRect = () => ({ left: 10, top: 10, width: fieldWidth, height: 80, right: 10 + fieldWidth, bottom: 90, x: 10, y: 10, toJSON: () => ({}) }) as DOMRect;
    row.appendChild(input);
    return { row, input };
  };
  it("a field that fills its row keeps its own width (only the right padding grows, for the controls)", async () => {
    draw(<span />);
    const { input } = inRow(400, 400);
    act(() => input.focus());
    await waitFor(() => expect(mic()).not.toBeNull());
    await waitFor(() => expect(input.style.getPropertyValue("padding-right")).not.toBe(""));
    expect(input.style.getPropertyValue("width")).toBe(""); // never a wider box
  });
  it("a field that is only as wide as its text (a field inside a sentence) grows by what the controls take", async () => {
    draw(<span />);
    const { input } = inRow(900, 120);
    act(() => input.focus());
    await waitFor(() => expect(mic()).not.toBeNull());
    await waitFor(() => expect(input.style.getPropertyValue("width")).not.toBe(""));
  });
  it("when no mic ever comes (the browser cannot record) the room kept for it is given back: no blank gap in the field", async () => {
    // fake timers for the retries (the component looks for its button for about 3 s): the test takes milliseconds, not seconds (the CI slow-test guard allows 3 s per test)
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    try {
      draw(<span />, { supported: false });
      const { input } = inRow(400, 400);
      act(() => input.focus());
      await act(async () => {
        await vi.advanceTimersByTimeAsync(10);
      });
      expect(input.style.getPropertyValue("padding-right")).not.toBe(""); // the room is kept while the button may still come
      await act(async () => {
        await vi.advanceTimersByTimeAsync(4000);
      });
      expect(input.style.getPropertyValue("padding-right")).toBe(""); // and given back when it never does
    } finally {
      vi.useRealTimers();
    }
  });
});
