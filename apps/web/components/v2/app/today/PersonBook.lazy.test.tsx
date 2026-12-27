import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));
vi.mock("../calls/LazyCallBackBox", async () => ({ CallBackBox: (await import("../calls/CallBackBox")).CallBackBox }));
// the chunk itself: never arrives (a slow phone) or fails to load (a deploy swapped it). LazyPersonBook is NOT mocked: its real next/dynamic wrapper is under test.
const chunk = vi.hoisted(() => ({ mode: "pending" as "pending" | "fail" }));
vi.mock("./PersonBook", () => (chunk.mode === "pending" ? new Promise(() => {}) : Promise.reject(new Error("chunk failed"))));

import { CALL_ID, NOW, WORDS, fakeActions } from "./today-test-kit";
import type { NeedsCard } from "./types";

const BOOK = "/app/tenants/T/visits?date=2026-11-03&time=10:00";
const asked = { at: "2026-11-03T04:30:00Z", dayText: "Monday", timeText: null, bookable: true, reason: null };
const card = (over: Partial<Extract<NeedsCard, { type: "person" }>> = {}): NeedsCard => ({ type: "person", key: `visit_requested-${CALL_ID}`, at: new Date(NOW - 10 * 60_000).toISOString(), id: CALL_ID, customer: "Ravi K.", city: "Guntur", leadHref: null, gist: null, visitAt: "2026-11-03T04:30:00Z", bookHref: BOOK, book: { asked, name: "Ravi", base: "/app/tenants/T" }, ...over });
const booking = () => vi.fn(async () => ({ ok: true as const, message: "Visit booked", existing: null }));
// each test loads Today afresh (vi.resetModules): the chunk's fate is decided when it is first asked for, and next/dynamic keeps it
const draw = async (cards: NeedsCard[], compact = false) => {
  vi.resetModules();
  const { NeedsProvider } = await import("./needs-store");
  const { NeedsYou } = await import("./NeedsYou");
  return render(
    <NeedsProvider initial={cards} waiting={cards.length}>
      <NeedsYou words={WORDS} role="owner" actions={fakeActions({ bookFromCall: booking() })} now={NOW} lang="en" compact={compact} />
    </NeedsProvider>,
  );
};

afterEach(() => cleanup());

describe.each(["pending", "fail"] as const)("Today's 'Book this visit' chunk %s", (mode) => {
  it("the card still says the caller wants to visit; no button yet, and no Visits link that would vanish when the button comes", async () => {
    chunk.mode = mode;
    await draw([card()]);
    await act(async () => {
      await new Promise((r) => setTimeout(r, 20));
    });
    const a = screen.getByRole("article", { name: /Ravi K\. wants to visit/ });
    expect(within(a).getByRole("heading", { name: /Ravi K\. wants to visit/ })).toBeInTheDocument();
    expect(within(a).queryByRole("button", { name: "Book this visit" })).toBeNull();
    expect(within(a).queryByRole("link", { name: "Book" })).toBeNull();
    expect(within(a).getByRole("button", { name: "Done, we called back" })).toBeInTheDocument();
  });
  it("a card that cannot be booked here keeps its Visits link from the first paint", async () => {
    chunk.mode = mode;
    await draw([card({ book: { asked: { ...asked, bookable: false, reason: "test_call" }, name: null, base: "/app/tenants/T" } })]);
    await act(async () => {
      await new Promise((r) => setTimeout(r, 20));
    });
    expect(screen.getByRole("link", { name: "Book" })).toHaveAttribute("href", BOOK);
  });
  it("as a row: the title, Done, and no Visits link in place of the button", async () => {
    chunk.mode = mode;
    await draw([card()], true);
    await act(async () => {
      await new Promise((r) => setTimeout(r, 20));
    });
    const row = document.querySelector(`[data-needs-row="visit_requested-${CALL_ID}"]`) as HTMLElement;
    expect(row.textContent).toMatch(/Ravi K\., visit Tue 3 Nov, 10 am/);
    expect(within(row).queryByRole("link", { name: "Book" })).toBeNull();
    expect(within(row).getByRole("button", { name: "Book visit" })).toBeEnabled(); // (27 Dec 2026: the row's button is not in the chunk, so it is there from the first paint)
  });
});
