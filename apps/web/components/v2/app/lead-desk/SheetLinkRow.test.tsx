import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { Out, SheetLink } from "@/lib/lead-desk/imports/types";

import { SheetLinkRow, type SheetLinkActions } from "./SheetLinkRow";

const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("li.")));
const ID = "11111111-1111-4111-8111-111111111112";
const NOW = new Date("2026-12-02T12:00:00Z").getTime();
const LINK: SheetLink = { id: ID, status: "active", source: "google_sheet", last_synced_at: "2026-12-02T11:00:00Z", last_row_count: 7, last_result: null, last_error: null, created_at: "2026-12-01T10:00:00Z", next_sync_at: null, sync_every_min: 5, report: null };
const REPORT = { rows_read: 7, added: 3, merged: 1, already_imported: 1, other_not_added: 0, skipped_total: 2, skipped: [{ row: 7, reason: "no_phone" as const, kept_by_email: false }, { row: 9, reason: "phone_unreadable" as const, kept_by_email: true }] };
const whenOf = (iso: string) => `on ${iso.slice(5, 10)}`;

let current: SheetLink;
const setup = (link: SheetLink, over: Partial<SheetLinkActions> = {}) => {
  current = link;
  const linkAct = vi.fn(async (_id: string, what: string): Promise<Out<SheetLink>> => ({ ok: true, data: { ...link, status: what === "pause" ? "paused" : "active" } }));
  const actions: SheetLinkActions = { linkAct: linkAct as never, ...over };
  const onLink = vi.fn((l: SheetLink) => (current = l));
  const view = render(<ul><SheetLinkRow words={words} link={link} actions={actions} whenOf={whenOf} onLink={onLink} now={() => NOW} /></ul>);
  return { linkAct, onLink, actions, view };
};
const press = async (name: string) => act(async () => void fireEvent.click(screen.getByRole("button", { name })));

beforeEach(() => vi.useFakeTimers({ now: NOW }));
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("a linked sheet: how often, Sync now, and what the last pass did (owner, 2 Dec 2026)", () => {
  it("says 'every N minutes' as the server says, and 'every few minutes' when it does not", () => {
    setup(LINK);
    expect(screen.getByText("Checked every 5 minutes.")).toBeInTheDocument();
    cleanup();
    setup({ ...LINK, sync_every_min: null });
    expect(screen.getByText("Checked every few minutes.")).toBeInTheDocument();
    expect(screen.queryByText(/15 minutes/)).toBeNull();
  });
  it("Sync now is the prominent (filled) button on every linked sheet, whatever its status", () => {
    for (const status of ["active", "paused", "needs_attention"] as const) {
      cleanup();
      setup({ ...LINK, status });
      expect(screen.getByRole("button", { name: "Sync now" }).className).toContain("bg-");
    }
  });
  it("shows the last pass in one line: 'Checked just now: 3 added, 2 already in, 2 skipped', with the reasons under 'See why' (row numbers, never cell text)", () => {
    setup({ ...LINK, last_synced_at: "2026-12-02T11:59:00Z", report: REPORT });
    expect(screen.getByText("Checked just now: 3 added, 2 already in, 2 skipped")).toBeInTheDocument();
    const why = document.querySelector('[data-part="link-why"]') as HTMLElement;
    expect(why).toHaveTextContent("See why");
    expect(within(why).getAllByRole("listitem").map((l) => l.textContent)).toEqual(["Row 7 has no phone number.", "Row 9: the phone number could not be read. It was kept by its e-mail."]);
  });
  it("an older pass shows its date, not 'just now'; rows turned away by the database are said apart; more rows than listed say 'and N more'", () => {
    setup({ ...LINK, report: { ...REPORT, other_not_added: 4, skipped_total: 60 } });
    expect(screen.getByText("Checked on 12-02: 3 added, 2 already in, 60 skipped")).toBeInTheDocument();
    expect(screen.getByText("4 were not added: no permission to contact, do-not-call, or not valid.")).toBeInTheDocument();
    expect(screen.getByText("and 58 more")).toBeInTheDocument();
  });
  it("no 'See why' when nothing was skipped; no report = the older line", () => {
    setup({ ...LINK, last_synced_at: "2026-12-02T11:59:00Z", report: { ...REPORT, skipped_total: 0, skipped: [] } });
    expect(document.querySelector('[data-part="link-why"]')).toBeNull();
    cleanup();
    setup(LINK);
    expect(document.querySelector('[data-part="link-report"]')).toBeNull();
    expect(screen.getByText("Last sync: on 12-02, 7 rows")).toBeInTheDocument();
  });
  it("a sheet just made and not read yet says 'Reading your sheet…'; an old one that never synced says 'Not synced yet.'", () => {
    setup({ ...LINK, last_synced_at: null, last_row_count: null, created_at: "2026-12-02T11:58:00Z" });
    expect(screen.getByText("Reading your sheet…")).toBeInTheDocument();
    cleanup();
    setup({ ...LINK, last_synced_at: null, last_row_count: null, created_at: "2026-12-01T10:00:00Z" });
    expect(screen.getByText("Not synced yet.")).toBeInTheDocument();
  });
});

describe("Sync now: wait 30 s, ask for the sheet again every 10 s for up to 90 s", () => {
  const fresh = { ...LINK, last_synced_at: "2026-12-02T12:00:40Z", report: REPORT };
  it("press: 'Reading your sheet…', the button is off; the list is asked every 10 s; when the sheet was read again the report shows and it stops", async () => {
    const listLinks = vi.fn(async (): Promise<Out<SheetLink[]>> => ({ ok: true, data: [LINK] }));
    const { linkAct, onLink } = setup(LINK, { listLinks });
    await press("Sync now");
    expect(linkAct).toHaveBeenCalledWith(ID, "sync");
    expect(screen.getByRole("status")).toHaveTextContent("Reading your sheet…");
    expect(screen.getByRole("button", { name: "Sync now" })).toBeDisabled();
    await act(async () => void vi.advanceTimersByTime(10_000));
    expect(listLinks).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("status")).toHaveTextContent("Reading your sheet…"); // not read again yet
    listLinks.mockResolvedValueOnce({ ok: true, data: [fresh] });
    await act(async () => void vi.advanceTimersByTime(10_000));
    expect(onLink).toHaveBeenLastCalledWith(fresh);
    await act(async () => void vi.advanceTimersByTime(60_000));
    expect(listLinks).toHaveBeenCalledTimes(2); // it stopped asking
  });
  it("the button waits 30 s after a press (the server refuses a second press within 30 s)", async () => {
    const listLinks = vi.fn(async (): Promise<Out<SheetLink[]>> => ({ ok: true, data: [fresh] }));
    setup(LINK, { listLinks });
    await press("Sync now");
    await act(async () => void vi.advanceTimersByTime(10_000)); // read again: the reading state is over...
    expect(screen.getByRole("button", { name: "Sync now" })).toBeDisabled(); // ...but the button still waits
    await act(async () => void vi.advanceTimersByTime(20_000));
    expect(screen.getByRole("button", { name: "Sync now" })).not.toBeDisabled();
  });
  it("after 90 s without a new read it says so plainly and stops asking", async () => {
    const listLinks = vi.fn(async (): Promise<Out<SheetLink[]>> => ({ ok: true, data: [LINK] }));
    setup(LINK, { listLinks });
    await press("Sync now");
    await act(async () => void vi.advanceTimersByTime(90_000));
    expect(screen.getByText("Still reading. It is checked every few minutes: the result shows here when it is done.")).toBeInTheDocument();
    expect(screen.queryByText("Reading your sheet…")).toBeNull();
    const n = listLinks.mock.calls.length;
    await act(async () => void vi.advanceTimersByTime(60_000));
    expect(listLinks.mock.calls.length).toBe(n);
  });
  it("a failed list read while waiting does not stop the wait (it asks again)", async () => {
    const listLinks = vi.fn(async (): Promise<Out<SheetLink[]>> => ({ ok: false, error: "down" }));
    const { onLink } = setup(LINK, { listLinks });
    await press("Sync now");
    await act(async () => void vi.advanceTimersByTime(20_000));
    expect(listLinks).toHaveBeenCalledTimes(2); // two failed reads, still asking
    listLinks.mockResolvedValue({ ok: true, data: [fresh] });
    await act(async () => void vi.advanceTimersByTime(10_000));
    expect(onLink).toHaveBeenLastCalledWith(fresh);
  });
  it("without a list action it says it is queued (the report shows on the next load)", async () => {
    setup(LINK);
    await press("Sync now");
    expect(screen.getByText("Queued. It is pulled within a minute.")).toBeInTheDocument();
  });
  it("429 sync_too_soon says to wait a little; any other failure is its own sentence", async () => {
    const { linkAct } = setup(LINK);
    linkAct.mockResolvedValueOnce({ ok: false, error: "sync_too_soon" } as never);
    await press("Sync now");
    expect(screen.getByText("It was just checked. Please wait a little before pressing Sync now again.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sync now" })).not.toBeDisabled();
    linkAct.mockResolvedValueOnce({ ok: false, error: "forbidden" } as never);
    await press("Sync now");
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
  it("Pause and Resume are the quiet buttons; the link on the page is replaced with what comes back", async () => {
    const { linkAct, onLink } = setup(LINK);
    await press("Pause");
    expect(linkAct).toHaveBeenCalledWith(ID, "pause");
    expect(onLink).toHaveBeenCalledWith(expect.objectContaining({ status: "paused" }));
  });
  it("stops its timers when the row goes away", async () => {
    const listLinks = vi.fn(async (): Promise<Out<SheetLink[]>> => ({ ok: true, data: [LINK] }));
    const { view } = setup(LINK, { listLinks });
    await press("Sync now");
    view.unmount();
    await act(async () => void vi.advanceTimersByTime(120_000));
    expect(listLinks).not.toHaveBeenCalled();
  });
});
