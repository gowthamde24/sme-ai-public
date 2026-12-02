import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("./transport", () => ({ routeTransport: () => ({ undoAction: vi.fn() }) }));

import { appDict } from "@/i18n/app";
import type { Entry } from "@/lib/everything/model";

import { EverythingView } from "./EverythingView";

const W = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("ev.")));
const E = (n: number, at = "2026-12-02T10:00:00Z", kind: Entry["kind"] = "calls"): Entry => ({ id: `c:${n}`, kind, at, key: "ev.call.in", vars: { who: `Person ${n}` }, detail: null, href: null, undo: null, outcome: null });
afterEach(cleanup);
type Older = NonNullable<Parameters<typeof EverythingView>[0]["older"]>;
const draw = (older: Older | undefined, over: Partial<Parameters<typeof EverythingView>[0]> = {}) =>
  render(<EverythingView entries={[E(1), E(2)]} words={W} base="/app/tenants/T" lang="en" missing={[]} example={false} cursors={{ calls: "c1" }} older={older} {...over} />);
const names = () => screen.getAllByRole("listitem").map((l) => l.textContent ?? "");

describe("Everything it did: Show older", () => {
  it("no button when nothing is older or paging is not wired", () => {
    draw(vi.fn(), { cursors: {} });
    expect(screen.queryByRole("button", { name: "Show older entries" })).toBeNull();
    cleanup();
    draw(undefined);
    expect(screen.queryByRole("button", { name: "Show older entries" })).toBeNull();
  });
  it("one press asks for the next page with the cursors, adds the older entries under the rest and keeps the button while there are more", async () => {
    const older = vi.fn(async () => ({ ok: true as const, entries: [E(3, "2026-11-20T10:00:00Z"), E(4, "2026-11-19T10:00:00Z")], cursors: { calls: "c2" }, missing: [] }));
    draw(older);
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Show older entries" })));
    expect(older).toHaveBeenCalledWith({ calls: "c1" });
    expect(names().filter((n) => n.includes("Person"))).toHaveLength(4);
    expect(screen.getByRole("button", { name: "Show older entries" })).toBeInTheDocument();
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Show older entries" })));
    expect(older).toHaveBeenLastCalledWith({ calls: "c2" });
  });
  it("when there is nothing older the button goes away and says so; an entry already shown is not added twice", async () => {
    draw(vi.fn(async () => ({ ok: true as const, entries: [E(2), E(3, "2026-11-20T10:00:00Z")], cursors: {}, missing: [] })));
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Show older entries" })));
    expect(names().filter((n) => n.includes("Person"))).toHaveLength(3);
    expect(screen.queryByRole("button", { name: "Show older entries" })).toBeNull();
    expect(screen.getByText("That is everything there is.")).toBeInTheDocument();
  });
  it("a failure says so and keeps the button (the same page is asked again); a kind that failed keeps going", async () => {
    const older = vi.fn(async () => ({ ok: false as const, error: "down" }));
    draw(older);
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Show older entries" })));
    expect(screen.getByRole("alert")).toHaveTextContent("We could not load some older entries.");
    older.mockResolvedValueOnce({ ok: true, entries: [E(3, "2026-11-20T10:00:00Z")], cursors: {}, missing: [] } as never);
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Show older entries" })));
    expect(older).toHaveBeenLastCalledWith({ calls: "c1" });
    expect(screen.queryByRole("alert")).toBeNull();
  });
  it("while loading the button is off (one page at a time)", async () => {
    let finish: (v: unknown) => void = () => undefined;
    draw(vi.fn(() => new Promise((r) => (finish = r))) as never);
    fireEvent.click(screen.getByRole("button", { name: "Show older entries" }));
    expect(await screen.findByRole("button", { name: "Loading…" })).toBeDisabled();
    await act(async () => finish({ ok: true, entries: [], cursors: {}, missing: [] }));
  });
});
