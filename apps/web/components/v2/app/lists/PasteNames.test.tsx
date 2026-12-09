import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Column } from "@/lib/lists/types";

import { PasteNames, parsePasted } from "./PasteNames";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));
afterEach(cleanup);

const col = (key: string | null, label: string, type: string, role: string | null = null) => ({ key, label, type, choices: [], role, billingPeriod: null, quoteDefault: false }) as unknown as Column;
const WORDS = { "wls.paste.open": "Paste a list of names", "wls.paste.title": "Paste a list of names", "wls.paste.help": "help", "wls.paste.placeholder": "ph", "wls.paste.count": "{n} names found", "wls.paste.none": "Nothing to add yet.", "wls.paste.add": "Add {n}", "wls.paste.busy": "Adding…", "wls.paste.close": "Close", "wls.paste.done": "{n} added." };

describe("paste a list of names", () => {
  it("one row for each line; blank lines and repeats are dropped; a note after a dash goes into the list's free-text column when it has one", () => {
    expect(parsePasted("Pure silk meenakari sarees - 100\n\n  Kanchi pattu  \nkanchi pattu\nBridal – 50", "note")).toEqual([
      { name: "Pure silk meenakari sarees", cells: { note: "100" } },
      { name: "Kanchi pattu", cells: {} },
      { name: "Bridal", cells: { note: "50" } },
    ]);
    expect(parsePasted("A - B", null)).toEqual([{ name: "A - B", cells: {} }]);
  });
  it("counts the names, saves them with the list's own call and says how many were added", async () => {
    const commit = vi.fn(async () => ({ ok: true as const, created: 2, updated: 0 }));
    render(<PasteNames words={WORDS} columns={[col(null, "Name", "text"), col("note", "Note", "text")]} commit={commit} />);
    fireEvent.click(screen.getByRole("button", { name: "Paste a list of names" }));
    expect(screen.getByText("Nothing to add yet.")).toBeInTheDocument();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "One - 100\nTwo" } });
    expect(screen.getByText("2 names found")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Add 2" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("2 added."));
    expect(commit).toHaveBeenCalledWith([{ name: "One", cells: { note: "100" } }, { name: "Two", cells: {} }]);
  });
  it("a refusal is said in its own plain sentence and nothing is cleared", async () => {
    const commit = vi.fn(async () => ({ ok: false as const, error: "Too many." }));
    render(<PasteNames words={WORDS} columns={[col(null, "Name", "text")]} commit={commit} />);
    fireEvent.click(screen.getByRole("button", { name: "Paste a list of names" }));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "One" } });
    fireEvent.click(screen.getByRole("button", { name: "Add 1" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Too many."));
    expect((screen.getByRole("textbox") as HTMLTextAreaElement).value).toBe("One");
  });
});
