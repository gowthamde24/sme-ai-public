import { describe, expect, it, vi } from "vitest";

vi.mock("../../me-read", () => ({ readMyProfileCached: vi.fn() }));

import { visitChangeView } from "./today-data";

const FROM = "2026-12-28T05:30:00+00:00"; // Mon 28 Dec, 11:00 in India
const TO = "2026-12-29T10:30:00+00:00"; // Tue 29 Dec, 16:00 in India
const c = (over: Record<string, unknown>) => ({ id: "x", wish: "move", clear: true, open: true, fromAt: FROM, toAt: TO, ...over }) as never;

describe("what a caller's wish changes, worded on the server (the planner, 27 Dec 2026)", () => {
  it("a move says from and to; a cancel says Cancel and the time; a move with no agreed new time says so and is not acceptable", () => {
    expect(visitChangeView(c({}), "en")).toEqual({ wish: "move", clear: true, line: "Mon 28 Dec, 11 am → Tue 29 Dec, 4 pm", acceptable: true });
    expect(visitChangeView(c({ wish: "cancel", toAt: null }), "en")).toMatchObject({ line: "Cancel Mon 28 Dec, 11 am", acceptable: true });
    expect(visitChangeView(c({ toAt: null }), "en")).toMatchObject({ line: "Wants another time: call to agree", acceptable: false });
    expect(visitChangeView(c({ fromAt: null }), "en").line).toBeNull();
  });
  it("is worded in the person's language", () => {
    expect(visitChangeView(c({ wish: "cancel", toAt: null }), "te").line).toMatch(/రద్దు/);
  });
});
