import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import { parseAccount } from "@/lib/api/whatsapp";

import { IgnoredNumbers, NumberUseCard } from "./NumberUse";

afterEach(cleanup);
const W = wordsFor("en", ["nu.", "ig."], ["nc.err", "nc.unknown", "nc.forbidden", "nc.confirm.cancel", "dta.btn.working", "today.err.mfa"]);
const ACCOUNT = { configured: true, status: "active", waba_id: "1", phone_number_id: "2", display_phone: "+91 98765 43210", coexistence: true, token_ref: "T", token_available: true, updated_at: null };

describe("Do you also use this number for private chats? (C1 #1719)", () => {
  it("reads number_use only in its words; missing = undefined (older API), a word it does not know = not answered", () => {
    expect((parseAccount({ ...ACCOUNT, number_use: "shared" }) as { number_use?: string }).number_use).toBe("shared");
    expect((parseAccount({ ...ACCOUNT }) as { number_use?: string | null }).number_use).toBeUndefined();
    expect((parseAccount({ ...ACCOUNT, number_use: "both" }) as { number_use?: string | null }).number_use).toBeNull();
  });
  it("asks once while not answered; the answer is saved and then said in one line with Change", async () => {
    const set = vi.fn(async (use: "business_only" | "shared") => ({ ok: true as const, use }));
    render(<NumberUseCard words={W} initial={null} set={set} />);
    expect(screen.getByRole("heading", { name: "Do you also use this number for private chats?" })).toBeInTheDocument();
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Also for family and friends" })));
    expect(set).toHaveBeenCalledWith("shared");
    expect(screen.getByText("This number: also for family and friends.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Change" }));
    expect(screen.getByText("A change applies to new chats only.")).toBeInTheDocument();
  });
  it("a lost answer never says 'Nothing was changed' (the question and Undo)", async () => {
    render(<NumberUseCard words={W} initial={null} set={vi.fn(async () => ({ ok: false as const, error: "unknown" }))} />);
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Only for my business" })));
    expect(screen.getByRole("alert")).toHaveTextContent("We could not confirm whether it was done.");
    expect(screen.getByRole("alert")).not.toHaveTextContent("Nothing was changed");
    cleanup();
    render(<IgnoredNumbers words={W} items={[{ id: "11111111-1111-4111-8111-111111111111", last3: "718", createdAt: "2026-12-23T10:00:00Z" }]} undo={vi.fn(async () => ({ ok: false as const, error: "unknown" }))} />);
    fireEvent.click(screen.getByRole("button", { name: "Undo, ending 718" }));
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Yes, undo" })));
    expect(screen.getByRole("alert")).not.toHaveTextContent("Nothing was changed");
  });
  it("Undo: 404 = no longer ignored (the row goes); the second step and forbidden have their own words", async () => {
    const one = [{ id: "11111111-1111-4111-8111-111111111111", last3: "718", createdAt: "2026-12-23T10:00:00Z" }];
    render(<IgnoredNumbers words={W} items={one} undo={vi.fn(async () => ({ ok: false as const, error: "gone" }))} />);
    fireEvent.click(screen.getByRole("button", { name: "Undo, ending 718" }));
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Yes, undo" })));
    expect(screen.getByRole("status")).toHaveTextContent("This number is no longer ignored.");
    expect(screen.queryByText("ending 718, since 23 Dec")).toBeNull();
    cleanup();
    for (const [error, text] of [["mfa", "two-step code"], ["forbidden", "Only the owner can do this."]] as const) {
      render(<IgnoredNumbers words={W} items={one} undo={vi.fn(async () => ({ ok: false as const, error }))} />);
      fireEvent.click(screen.getByRole("button", { name: "Undo, ending 718" }));
      await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Yes, undo" })));
      expect(screen.getByRole("alert")).toHaveTextContent(text);
      cleanup();
    }
    render(<NumberUseCard words={W} initial={null} set={vi.fn(async () => ({ ok: false as const, error: "forbidden" }))} />);
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Only for my business" })));
    expect(screen.getByRole("alert")).toHaveTextContent("Only the owner or an admin can change this.");
  });
  it("a saved answer shows as one line", () => {
    render(<NumberUseCard words={W} initial="business_only" set={vi.fn()} />);
    expect(screen.getByText("This number: only for your business.")).toBeInTheDocument();
    expect(screen.queryByRole("heading")).toBeNull();
  });
});

describe("Numbers you ignore", () => {
  it("shows the last digits and the day, never a name; Undo asks once more, names the digits, and its result stays even for the last one", async () => {
    const undo = vi.fn().mockResolvedValueOnce({ ok: true, canSend: false });
    render(<IgnoredNumbers words={W} items={[{ id: "11111111-1111-4111-8111-111111111111", last3: "718", createdAt: "2026-12-23T10:00:00Z" }]} undo={undo} />);
    expect(screen.getByText("ending 718, since 23 Dec")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Undo, ending 718" }));
    expect(undo).not.toHaveBeenCalled();
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Yes, undo" })));
    expect(screen.getByRole("status")).toHaveTextContent(/can write to you again, but .+ cannot send to them/);
    expect(screen.queryByText("ending 718, since 23 Dec")).toBeNull();
  });
  it("a list that could not be read says so in one line", () => {
    render(<IgnoredNumbers words={W} items={null} undo={vi.fn()} />);
    expect(screen.getByRole("note")).toHaveTextContent("The numbers you ignore can't be shown right now.");
  });
  it("nothing is drawn when nobody is ignored", () => {
    const { container } = render(<IgnoredNumbers words={W} items={[]} undo={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });
});
