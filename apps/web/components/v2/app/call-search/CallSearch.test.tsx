import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { SearchHit, SearchPage } from "@/lib/api/call-search";

import { CallSearch, type SearchAction } from "./CallSearch";

const W = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("cs.")));
const C1 = "33333333-3333-4333-8333-333333333333";
const hit = (over: Partial<SearchHit> = {}): SearchHit => ({ callId: C1, createdAt: "2026-12-02T10:00:00Z", direction: "inbound", durationS: 74, language: "te", contactName: "Ravi", matches: [{ i: 3, who: "caller", text: "I want a silk saree", textEn: null }], moreMatches: 0, ...over });
const page = (over: Partial<SearchPage> = {}): SearchPage => ({ items: [hit()], hasMore: false, limited: false, nextOffset: null, ...over });
afterEach(cleanup);
const draw = (search: SearchAction) => render(<CallSearch words={W} lang="en" base="/app/tenants/t1" search={search} keptHref="/kept" />);
const type = (v: string) => fireEvent.change(screen.getByLabelText("Words to look for"), { target: { value: v } });
const go = () => act(async () => void fireEvent.submit(screen.getByRole("search")));

describe("Search inside calls", () => {
  it("the honest line comes first, with the retention link; no results are drawn before a search", () => {
    draw(vi.fn());
    expect(screen.getByText("Search looks inside the text of your calls. Incoming calls keep the last 3 digits of the number only.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "How long call text is kept" })).toHaveAttribute("href", "/kept");
    expect(screen.queryByRole("list")).toBeNull();
    expect(screen.getByText(/not in the page address/)).toBeInTheDocument();
  });
  it("sends the clean words with the two choices; nothing goes into the address", async () => {
    const search = vi.fn<SearchAction>(async () => ({ ok: true, page: page() }));
    draw(search);
    type("  silk   saree ");
    fireEvent.click(screen.getByLabelText("The caller"));
    fireEvent.click(screen.getByLabelText("Outgoing"));
    await go();
    expect(search).toHaveBeenCalledWith({ q: "silk saree", who: "caller", direction: "outbound", offset: 0 });
    expect(window.location.href).not.toContain("silk");
    expect(document.querySelector("form")?.getAttribute("action")).toBeNull();
  });
  it("one card per call: the name, the matching line with the searched words marked, a link that opens the call", async () => {
    draw(vi.fn(async () => ({ ok: true as const, page: page({ items: [hit({ matches: [{ i: 3, who: "caller", text: "I want a silk saree", textEn: null }, { i: 4, who: "assistant", text: "Yes, silk sarees are here", textEn: null }], moreMatches: 2 })] }) })));
    type("silk saree");
    await go();
    expect(screen.getByText("Ravi")).toBeInTheDocument();
    expect([...document.querySelectorAll("mark")].map((m) => m.textContent)).toEqual(["silk", "saree", "silk", "saree"]);
    expect(screen.getByText("and 2 more lines in this call")).toBeInTheDocument();
    cleanup();
    draw(vi.fn(async () => ({ ok: true as const, page: page({ items: [hit({ moreMatches: 1 })] }) })));
    type("silk");
    await go();
    expect(screen.getByText("and 1 more line in this call")).toBeInTheDocument();
    cleanup();
    draw(vi.fn(async () => ({ ok: true as const, page: page({ items: [hit({ matches: [{ i: 3, who: "caller", text: "I want a silk saree", textEn: null }, { i: 4, who: "assistant", text: "Yes, silk sarees are here", textEn: null }], moreMatches: 2 })] }) })));
    type("silk saree");
    await go();
    expect(screen.getByRole("link", { name: "Open the call" })).toHaveAttribute("href", `/app/tenants/t1/calls/${C1}`);
    expect(screen.getByText(/Caller:/)).toBeInTheDocument();
    expect(screen.getByText(/Assistant:/)).toBeInTheDocument();
  });
  it("the English of a line is drawn under it; an unnamed call is 'A caller'", async () => {
    draw(vi.fn(async () => ({ ok: true as const, page: page({ items: [hit({ contactName: null, matches: [{ i: 1, who: "caller", text: "చీరలు కావాలి", textEn: "I want sarees" }] })] }) })));
    type("చీర");
    await go();
    expect(screen.getByText("A caller")).toBeInTheDocument();
    expect(screen.getByText("I want sarees")).toBeInTheDocument();
  });
  it("no match says so; too short and too many words are said before any request", async () => {
    const search = vi.fn<SearchAction>(async () => ({ ok: true, page: page({ items: [] }) }));
    draw(search);
    type("a");
    await go();
    expect(screen.getByRole("alert")).toHaveTextContent("Type at least 2 letters.");
    type("a b c d e f g");
    await go();
    expect(screen.getByRole("alert")).toHaveTextContent("Use at most 6 words");
    expect(search).not.toHaveBeenCalled();
    type("silk");
    await go();
    expect(screen.getByRole("status")).toHaveTextContent("No call has all of these words.");
  });
  it("'Show more calls' asks the next page with the SAME words, even if the box was edited; 'limited' says so", async () => {
    const search = vi.fn<SearchAction>(async ({ offset }) => ({ ok: true, page: offset === 0 ? page({ hasMore: true, nextOffset: 10, limited: true }) : page({ items: [hit({ callId: "44444444-4444-4444-8444-444444444444", contactName: "Sita" })] }) }));
    draw(search);
    type("silk");
    await go();
    expect(screen.getByText(/newest 2,000 calls/)).toBeInTheDocument();
    type("something else");
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Show more calls" })));
    expect(search).toHaveBeenLastCalledWith({ q: "silk", who: "any", direction: "any", offset: 10 });
    expect(screen.getByText("Ravi")).toBeInTheDocument();
    expect(screen.getByText("Sita")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show more calls" })).toBeNull();
  });
  it("a failure has its own sentence and says nothing was changed; a thrown error is the line one", async () => {
    const search = vi.fn<SearchAction>(async () => ({ ok: false, error: "down" }));
    draw(search);
    type("silk");
    await go();
    expect(screen.getByRole("alert")).toHaveTextContent("Search is not available right now. Nothing was changed.");
    search.mockRejectedValueOnce(new Error("lost"));
    await go();
    expect(screen.getByRole("alert")).toHaveTextContent("We could not reach the server. Nothing was changed.");
    search.mockResolvedValueOnce({ ok: false, error: "forbidden" });
    await go();
    expect(screen.getByRole("alert")).toHaveTextContent("Only the owner or an admin can search inside calls.");
  });
});
