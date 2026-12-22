import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appT } from "@/i18n/app";
import { needsSentence } from "@/lib/today-needs-sentence";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));

import { NOW, classic, fakeActions } from "./today-test-kit";
import { todayWords } from "./today-word-keys";
import type { NeedsCard } from "./types";

const te = appT("te");
const WORDS_TE = todayWords((k) => te(k as "frame.notyet"));
const SUMMARY = "Quote 3 for ₹14,175.00 is ready for your approval.";
const card = classic({ ref: "3" }) as Extract<NeedsCard, { type: "item" }>;
const TELUGU = needsSentence(card.item, WORDS_TE, () => "") as string;

// the chunk itself: arrives, never arrives (a slow phone) or fails to load (a deploy swapped it). LazyCardSentence is NOT mocked: its real next/dynamic wrapper is under test.
// Each test loads Today afresh (vi.resetModules, then vi.doMock): the chunk's fate is decided when it is first asked for, and next/dynamic keeps it.
const draw = async (lang: string, mode: "real" | "pending" | "fail") => {
  vi.resetModules();
  vi.doUnmock("./CardSentence");
  if (mode !== "real") vi.doMock("./CardSentence", () => (mode === "pending" ? new Promise(() => {}) : Promise.reject(new Error("chunk failed"))));
  const { NeedsProvider } = await import("./needs-store");
  const { NeedsYou } = await import("./NeedsYou");
  render(
    <NeedsProvider initial={[card]} waiting={1}>
      <NeedsYou words={WORDS_TE} role="owner" actions={fakeActions()} now={NOW} lang={lang} compact={false} />
    </NeedsProvider>,
  );
  await act(async () => {
    await new Promise((r) => setTimeout(r, 20));
  });
  return screen.getByRole("article");
};

afterEach(() => cleanup());

describe("the opened card's sentence in the person's language, a chunk of its own", () => {
  it("the words know the kind: a Telugu sentence, not the API's English", async () => {
    expect(TELUGU).toBeTruthy();
    const a = await draw("te", "real");
    expect(a.textContent).toContain(TELUGU);
    expect(a.textContent).not.toContain(SUMMARY);
  });
  it("while it loads the line is empty: never the English sentence first; the title and the buttons are there", async () => {
    const a = await draw("te", "pending");
    expect(a.textContent).not.toContain(SUMMARY);
    expect(a.textContent).not.toContain(TELUGU);
    expect(a.querySelector("h3")?.textContent).toContain("SYNTHETIC Textiles");
    expect(a.querySelector("a[href='/app/tenants/T/enquiries/E']")).not.toBeNull();
  });
  it("if it fails to load: the API's own sentence, as when the words do not know the kind; the page does not break", async () => {
    const a = await draw("te", "fail");
    expect(a.textContent).toContain(SUMMARY);
  });
  it("English never asks for the chunk: the API's sentence at once", async () => {
    const a = await draw("en", "pending");
    expect(a.textContent).toContain(SUMMARY);
  });
});
