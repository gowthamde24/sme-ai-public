import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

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
  it("what the mic says (language chip, timer, Undo, refusals) is a label fixed away from the field, never under it: at the bottom for a field in the upper half, at the top for one in the lower half", async () => {
    Object.defineProperty(window, "innerHeight", { value: 800, configurable: true });
    const at = (top: number) => (e: HTMLElement | null) => {
      if (e) e.getBoundingClientRect = () => ({ left: 10, top, width: 300, height: 48, right: 310, bottom: top + 48, x: 10, y: top, toJSON: () => ({}) }) as DOMRect;
    };
    draw(
      <>
        <input aria-label="upper" type="text" ref={at(100)} />
        <input aria-label="lower" type="text" ref={at(700)} />
      </>,
    );
    act(() => screen.getByLabelText("upper").focus());
    await waitFor(() => expect(document.querySelector("[data-global-mic]")).not.toBeNull());
    const up = document.querySelector("[data-global-mic]") as HTMLElement;
    expect(up.getAttribute("data-toast")).toBe("bottom");
    expect(up.className).toContain("[&_[data-part=mic-panel]]:!fixed");
    expect(up.className).toContain("!bottom-20");
    act(() => screen.getByLabelText("lower").focus());
    await waitFor(() => expect(document.querySelector("[data-global-mic]")?.getAttribute("data-toast")).toBe("top"));
    expect(document.querySelector("[data-global-mic]")?.className).toContain("!top-16");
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
    expect((screen.getByLabelText("Notes") as HTMLElement).style.paddingRight).toBe("56px");
    act(() => screen.getByLabelText("Find").focus());
    await waitFor(() => expect(document.querySelectorAll("[data-global-mic]")).toHaveLength(1));
    expect(mic()).not.toBeNull();
    expect((screen.getByLabelText("Notes") as HTMLElement).style.paddingRight).toBe(""); // given back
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
});

void fireEvent;
