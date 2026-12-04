import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { enhanceText, parseEnhance, type EnhanceReply } from "@/lib/api/enhance";

import { EnhanceBox } from "./EnhanceBox";

const W = appDict("en") as Record<string, string>;
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
const applied: EnhanceReply = { ok: true, result: { text: "Namaste, we open at 9:30 am.", applied: true, reason: null, changes: [{ from: "hi", to: "Namaste", rule: "polite" }] } };
const show = (reply: EnhanceReply, text = "hi, we open at 9:30 am") => {
  const enhance = vi.fn(async () => reply);
  const onUse = vi.fn();
  render(<EnhanceBox words={W} text={text} defaultLang="en" enhance={enhance} onUse={onUse} />);
  fireEvent.click(screen.getByRole("button", { name: "Make it better" }));
  return { enhance, onUse };
};

describe("the Enhance answer (C1's enhance.md)", () => {
  it("reads the rewrite and each real edit; a change with a rule id that is not a word is dropped; not applied keeps no changes", () => {
    expect(parseEnhance({ text: "x", applied: true, reason: null, changes: [{ from: "a", to: "b", rule: "polite" }, { from: "a", to: "b", rule: "Bad Rule!" }] })?.changes).toEqual([{ from: "a", to: "b", rule: "polite" }]);
    expect(parseEnhance({ text: "same", applied: false, reason: "numbers_changed", changes: [{ from: "a", to: "b", rule: "polite" }] })).toEqual({ text: "same", applied: false, reason: "numbers_changed", changes: [] });
    expect(parseEnhance({ text: "same", applied: false, reason: "weird" })?.reason).toBe("nothing_to_change");
    for (const bad of [null, [], { text: 1, applied: true }, { text: "x" }]) expect(parseEnhance(bad)).toBeNull();
  });
  it("refuses a text outside 3 to 1500 characters or a language it does not know before asking; the closed errors are words", async () => {
    const T = "11111111-1111-4111-8111-111111111111";
    expect(await enhanceText("t", T, "en", "ab")).toEqual({ ok: false, error: "invalid" });
    expect(await enhanceText("t", T, "fr", "hello there")).toEqual({ ok: false, error: "invalid" });
    expect(await enhanceText("t", T, "en", "x".repeat(1501))).toEqual({ ok: false, error: "invalid" });
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ error: { code: "enhance_busy", message: "x" } }), { status: 429, headers: { "content-type": "application/json" } })));
    expect(await enhanceText("t", T, "en", "hello there")).toEqual({ ok: false, error: "busy" });
  });
});

describe("Make it better", () => {
  it("shows the rewrite with each edit and its rule in plain words; Use this hands the new words back, Keep mine does not", async () => {
    const { enhance, onUse } = show(applied);
    expect(enhance).toHaveBeenCalledWith("en", "hi, we open at 9:30 am");
    const box = await screen.findByText("Namaste, we open at 9:30 am.");
    expect(box).toBeInTheDocument();
    const li = document.querySelector('[data-rule="polite"]') as HTMLElement;
    expect(li).toHaveTextContent("hi → Namaste");
    expect(li).toHaveTextContent("more polite");
    fireEvent.click(screen.getByRole("button", { name: "Use this" }));
    expect(onUse).toHaveBeenCalledWith("Namaste, we open at 9:30 am.");
  });
  it("when it was not applied it says why in one plain sentence and changes nothing", async () => {
    const { onUse } = show({ ok: true, result: { text: "hi", applied: false, reason: "numbers_changed", changes: [] } });
    expect(await screen.findByText("The rewrite changed a number, amount or date, so it was not used. Your words are unchanged.")).toBeInTheDocument();
    expect(onUse).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "Use this" })).toBeNull();
  });
  it("a refusal is a closed sentence; too short or too long switches the button off", async () => {
    show({ ok: false, error: "busy" });
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Too many tries this hour. Try again later."));
    cleanup();
    render(<EnhanceBox words={W} text="ab" defaultLang="en" enhance={vi.fn()} onUse={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Make it better" })).toBeDisabled();
    cleanup();
    render(<EnhanceBox words={W} text={"x".repeat(1501)} defaultLang="en" enhance={vi.fn()} onUse={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Make it better" })).toBeDisabled();
    expect(within(document.body).getByText("Too long for this: at most 1500 characters.")).toBeInTheDocument();
  });
});
