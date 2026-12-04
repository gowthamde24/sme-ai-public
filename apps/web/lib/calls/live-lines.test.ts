import { describe, expect, it } from "vitest";

import { applyLines, mergeServerLines, nextDelayMs, parseLinesAnswer, type LiveLine } from "./live-lines";

const L = (who: "assistant" | "caller", text: string, textEn: string | null = null): LiveLine => ({ who, text, textEn });
const ans = (over: Record<string, unknown> = {}) => ({ live: true, state: "in_progress", ended: false, can_whisper: true, source: "memory", lines: [], next: 0, ...over });

describe("the cheap live read of a call (C1, calls.md last section)", () => {
  it("reads the answer: flags, state, source and each line by its `i`", () => {
    const a = parseLinesAnswer(ans({ lines: [{ i: 0, who: "assistant", text: "Namaste", t: 1.5, text_en: null }, { i: 1, who: "caller", text: "నమస్తే", t: 3, text_en: "Hello" }], next: 2 }))!;
    expect(a).toMatchObject({ live: true, state: "in_progress", ended: false, canWhisper: true, source: "memory", next: 2 });
    expect(a.lines).toEqual([{ i: 0, line: L("assistant", "Namaste") }, { i: 1, line: L("caller", "నమస్తే", "Hello") }]);
  });
  it("an English gloss equal to the line is no gloss; an empty line and a stranger's role are dropped", () => {
    const a = parseLinesAnswer(ans({ lines: [{ i: 0, who: "caller", text: "Hello", text_en: "Hello" }, { i: 1, who: "bot", text: "x" }, { i: 2, who: "caller", text: "  " }], next: 3 }))!;
    expect(a.lines).toEqual([{ i: 0, line: L("caller", "Hello") }]);
  });
  it("a body that is not the contract is refused whole (never half-drawn)", () => {
    for (const bad of [null, [], {}, ans({ live: "yes" }), ans({ next: -1 }), ans({ next: 1.5 }), ans({ next: 5000 }), ans({ lines: "x" })]) expect(parseLinesAnswer(bad)).toBeNull();
  });
  it("`ended` is true only when the answer says exactly true (hang-up is live:false, state ending, NOT ended)", () => {
    expect(parseLinesAnswer(ans({ live: false, state: "ending" }))!).toMatchObject({ live: false, ended: false, state: "ending" });
    expect(parseLinesAnswer(ans({ live: false, state: "completed", ended: true }))!).toMatchObject({ ended: true });
    expect(parseLinesAnswer(ans({ ended: "true" }))!.ended).toBe(false);
  });
  it("a line is REPLACED BY ITS `i`: the three lines that come again carry a late English gloss, and a new line is added", () => {
    const held = [L("assistant", "a"), L("caller", "b"), L("assistant", "c")];
    const a = parseLinesAnswer(ans({ lines: [{ i: 0, who: "assistant", text: "a", text_en: "A" }, { i: 2, who: "assistant", text: "c", text_en: "C" }, { i: 3, who: "caller", text: "d" }], next: 4 }))!;
    expect(applyLines(held, a)).toEqual([L("assistant", "a", "A"), L("caller", "b"), L("assistant", "c", "C"), L("caller", "d")]);
  });
  it("a line the server puts earlier than the caller's words replaces what was there at that place", () => {
    const held = [L("assistant", "hi"), L("caller", "yes")];
    const a = parseLinesAnswer(ans({ lines: [{ i: 1, who: "assistant", text: "one moment" }, { i: 2, who: "caller", text: "yes" }], next: 3 }))!;
    expect(applyLines(held, a).map((l) => l.text)).toEqual(["hi", "one moment", "yes"]);
  });
  it("a gap is not filled: an `i` beyond the end is left out, so the next ask starts again from what is held", () => {
    const a = parseLinesAnswer(ans({ lines: [{ i: 5, who: "caller", text: "far" }], next: 6 }))!;
    expect(applyLines([L("assistant", "a")], a)).toEqual([L("assistant", "a")]);
  });
  it("a full page read wins, but keeps an English gloss the browser already had and lines only the browser has", () => {
    const held = [L("assistant", "a", "A"), L("caller", "b"), L("assistant", "c")];
    expect(mergeServerLines(held, [L("assistant", "a"), L("caller", "b", "B")])).toEqual([L("assistant", "a", "A"), L("caller", "b", "B"), L("assistant", "c")]);
    expect(mergeServerLines([L("assistant", "x", "X")], [L("assistant", "other")])).toEqual([L("assistant", "other")]); // not the same line: no gloss carried over
  });
  it("2 s while it goes well; doubling after each failure up to 20 s", () => {
    expect([0, 1, 2, 3, 4, 5, 9].map(nextDelayMs)).toEqual([2000, 4000, 8000, 16000, 20000, 20000, 20000]);
  });
});
