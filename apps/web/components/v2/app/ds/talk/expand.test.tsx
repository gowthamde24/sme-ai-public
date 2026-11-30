import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import { TALK_WORDS } from "@/lib/browser-voice/talk-words";

import { TalkLiveBody } from "./TalkLive";
import { EXPANDED_KEY } from "./use-expanded";
import type { TalkLive } from "./use-talk-live";

const live = { real: true, active: true, state: "listening", seconds: 3, muted: false, plan: null, answer: null, connecting: false, problem: null, turnProblem: null, notice: null, analyser: null, step: null, lines: [{ who: "owner", text: "A very long line ".repeat(30) }], start: vi.fn(), end: vi.fn(), toggleMute: vi.fn(), decide: vi.fn(), finished: false, language: "te", setLanguage: vi.fn() } as unknown as TalkLive;
const draw = (variant: "card" | "bar" = "card", lang: "en" | "te" = "en") => render(<TalkLiveBody live={live} words={wordsFor(lang, TALK_WORDS)} language="Telugu" onType={() => undefined} variant={variant} />);
const box = () => document.querySelector('[data-part="talk-lines"]') as HTMLElement;

beforeEach(() => window.localStorage.clear());
afterEach(cleanup);

describe("the conversation of the practice card can be made taller (owner, 30 Nov 2026)", () => {
  it("grows with the talk up to a good part of the screen, never at the old small fixed height", () => {
    draw();
    expect(box()).toHaveAttribute("data-size", "grows");
    expect(box().className).toMatch(/max-h-\[max\(14rem,min\(45dvh/);
    expect(box().className).not.toMatch(/max-h-56/);
  });
  it("Expand makes it tall (and draggable on a wide screen), Collapse puts it back; the choice is kept for next time", () => {
    draw();
    const button = screen.getByRole("button", { name: "Expand" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(button).toHaveAttribute("aria-controls", box().id);
    fireEvent.click(button);
    expect(box()).toHaveAttribute("data-size", "big");
    expect(box().className).toMatch(/sm:resize-y/);
    expect(window.localStorage.getItem(EXPANDED_KEY)).toBe("1");
    cleanup();
    draw();
    expect(box()).toHaveAttribute("data-size", "big");
    box().style.height = "900px"; // dragged by hand
    fireEvent.click(screen.getByRole("button", { name: "Collapse" }));
    expect(box().style.height).toBe("");
    expect(window.localStorage.getItem(EXPANDED_KEY)).toBe("0");
  });
  it("the lines can be reached and scrolled from the keyboard, no line is cut to a fixed number of rows, and the buttons are still there", () => {
    draw("card", "te");
    expect(box()).toHaveAttribute("tabindex", "0");
    expect(box().innerHTML).not.toMatch(/line-clamp|truncate/);
    expect(screen.getByRole("button", { name: "పెద్దది చేయండి" })).toBeInTheDocument();
    expect(document.querySelector('[data-part="talk-controls"]')).not.toBeNull();
  });
  it("Today's bar is as it was (no Expand there)", () => {
    draw("bar");
    expect(screen.queryByRole("button", { name: "Expand" })).toBeNull();
  });
});
