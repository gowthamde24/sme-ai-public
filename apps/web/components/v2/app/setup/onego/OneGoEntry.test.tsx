import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: vi.fn() }) }));

import { wordsFor } from "@/i18n/app-words";
import { parseSetupDraft } from "@/lib/api/setup-draft";

import { ONEGO_WORDS, type OneGoActions } from "./logic";
import { OneGoEntry, preloadOneGo, resetOneGoEntry } from "./OneGoEntry";

const T = "t1";
const draftOf = () => parseSetupDraft({ draft_id: "d1", answers: [{ field: "town", value: "Guntur", words: "Guntur" }], missing: [] })!;

function mount(actions: Partial<OneGoActions> = {}) {
  const all: OneGoActions = { draft: vi.fn(async () => ({ ok: true as const, draft: draftOf() })), confirm: vi.fn(async () => ({ ok: true as const, knows: null })), knows: vi.fn(async () => null), ...actions };
  render(<OneGoEntry tenantId={T} base="/app/tenants/t1" lang="en" words={wordsFor("en", ONEGO_WORDS)} actions={all} profile={{ name: "Sri Silks", town: "" }} />);
  return all;
}
const tell = () => {
  fireEvent.change(screen.getByLabelText("About your business"), { target: { value: "We are in Guntur" } });
  fireEvent.click(screen.getByRole("button", { name: "Write down my answers" }));
};

beforeAll(() => preloadOneGo());
beforeEach(() => {
  resetOneGoEntry();
  refresh.mockReset();
});

describe("OneGoEntry (the one-go start in /setup)", () => {
  it("draws the start with a line that the step-by-step questions are below", () => {
    mount();
    expect(document.querySelector('[data-setup="onego"]')).not.toBeNull();
    expect(document.querySelector('[data-part="onego-or"]')).toHaveTextContent("Or answer one question at a time, starting below.");
  });
  it("an older API (the draft answers unavailable): the start goes away with one plain line, and stays away when the first screen is drawn again", async () => {
    mount({ draft: vi.fn(async () => ({ ok: false as const, code: "unavailable" as const })) });
    tell();
    await waitFor(() => expect(document.querySelector('[data-setup="onego"]')).toBeNull());
    expect(screen.getByRole("status")).toHaveTextContent("Telling it all in one go is not ready yet.");
    cleanup();
    mount();
    expect(document.querySelector('[data-setup="onego"]')).toBeNull();
    expect(document.querySelector('[data-part="onego-gone"]')).toBeNull(); // said once, not on every step
  });
  it("Finish takes the start away and reads the page again, so the questions after it show what was saved", async () => {
    mount();
    tell();
    await waitFor(() => expect(document.querySelector('[data-part="onego-review"]')).not.toBeNull());
    fireEvent.click(screen.getByRole("button", { name: "All correct, save" }));
    fireEvent.click(await screen.findByRole("button", { name: "Finish" }));
    expect(document.querySelector('[data-setup="onego"]')).toBeNull();
    expect(refresh).toHaveBeenCalledOnce();
  });
});
