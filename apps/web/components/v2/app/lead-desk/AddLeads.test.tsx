import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { ImportResult, ReadResult, SheetLink } from "@/lib/lead-desk/imports/types";

import { AddLeads, kindOfText } from "./AddLeads";
import type { ImportActions } from "./ImportScreen";

const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("li.") || k.startsWith("al.") || k.startsWith("sc.")));
const URL_ = "https://docs.google.com/spreadsheets/d/abc/edit";
const COLS = [
  { index: 0, header: "Name", samples: ["Ravi"], field: "name" as const, confidence: "exact" as const },
  { index: 1, header: "Phone", samples: ["9000000001"], field: "phone" as const, confidence: "exact" as const },
  { index: 2, header: "City", samples: ["Guntur"], field: "city" as const, confidence: "partial" as const },
];
const READ_SURE: ReadResult = { kind: "sheet", rows: 6, columns: COLS, fields: [], mapping: { name: 0, phone: 1, city: 2 }, mapped_by: "rules", needs_confirmation: false, warnings: [] };
const READ_UNSURE: ReadResult = { ...READ_SURE, columns: [{ ...COLS[0] }, { index: 1, header: "Mob. No.", samples: ["9000000001"], field: null, confidence: "none" as const }], mapping: { name: 0 }, needs_confirmation: true };
const COUNTS = { ready: 3, duplicates_merged: 1, duplicates_in_file: 0, already_imported: 1, invalid: 1, dnd: 0, no_consent: 0, blocked: 0 };
const RESULT: ImportResult = { import_id: "11111111-1111-4111-8111-111111111111", status: "done", source: "google_sheet", consent_id: null, counts: COUNTS, problems: [{ row: 5, reason: "invalid_number" }], created_at: "2026-12-02T10:00:00Z" };
const LINK: SheetLink = { id: "22222222-2222-4222-8222-222222222222", status: "active", source: "google_sheet", last_synced_at: null, last_row_count: null, last_result: null, last_error: null, created_at: new Date().toISOString(), next_sync_at: null, sync_every_min: 5, report: null };
const actions = (over: Partial<ImportActions> = {}) => ({
  read: vi.fn(async () => ({ ok: true as const, data: READ_SURE })),
  preview: vi.fn(),
  import: vi.fn(async () => ({ ok: true as const, data: RESULT })),
  createLink: vi.fn(async () => ({ ok: true as const, data: LINK })),
  linkAct: vi.fn(async () => ({ ok: true as const, data: LINK })),
  ...over,
});
const draw = (a: ReturnType<typeof actions>, role: "owner" | "admin" | "sales" = "owner", extra: Record<string, unknown> = {}) =>
  render(<AddLeads words={words} base="/app/tenants/T" role={role} test={false} fileEndpoint="/app/tenants/T/import/send" actions={a as unknown as ImportActions} sheets={role === "sales" ? null : ({ access: { modes: [] }, links: [] } as never)} {...extra} />);
const box = () => document.getElementById("al-box") as HTMLTextAreaElement;
const pasteIn = async (value: string) => {
  fireEvent.paste(box());
  await act(async () => void fireEvent.change(box(), { target: { value } }));
};
const addBtn = () => document.querySelector('[data-part="al-add"]') as HTMLButtonElement;
const pick = async (which: "al-yes" | "al-keep") => act(async () => void fireEvent.click(document.querySelector(`[data-part="${which}"]`)!));

beforeEach(() => vi.stubGlobal("crypto", { randomUUID: () => "77777777-7777-4777-8777-777777777777" }));
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("ONE box: a Google Sheet link, a pasted list or a dropped file (owner, 2 Dec 2026)", () => {
  it("a Google Sheets link on its own is a sheet; any other text is a list", () => {
    expect(kindOfText(URL_)).toBe("sheet");
    expect(kindOfText(`  ${URL_}  `)).toBe("sheet");
    expect(kindOfText("Ravi, 9000000001")).toBe("paste");
    expect(kindOfText(`${URL_}\nRavi, 90000`)).toBe("paste");
    expect(kindOfText("http://docs.google.com/spreadsheets/d/x")).toBe("paste");
  });
  it("pasting a sheet link reads it AT ONCE as a sheet, with no second press", async () => {
    const a = actions();
    draw(a);
    await pasteIn(URL_);
    expect(a.read).toHaveBeenCalledTimes(1);
    expect(a.read).toHaveBeenCalledWith(expect.objectContaining({ kind: "sheet", sheet_url: URL_, text: null }));
    expect(screen.getByText("This is a Google Sheet.")).toBeInTheDocument(); // the page worked out what it is: no mode button was pressed
  });
  it("typing (not pasting) a list waits for 'Read the list'; pasting a list reads at once", async () => {
    const a = actions({ read: vi.fn(async () => ({ ok: true as const, data: { ...READ_SURE, kind: "paste" as const, columns: [], mapping: null, rows: 2 } })) });
    draw(a);
    await act(async () => void fireEvent.change(box(), { target: { value: "Ravi, 9000000001" } }));
    expect(a.read).not.toHaveBeenCalled();
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Read the list" })));
    expect(a.read).toHaveBeenCalledWith(expect.objectContaining({ kind: "paste", text: "Ravi, 9000000001" }));
    cleanup();
    const b = actions({ read: vi.fn(async () => ({ ok: true as const, data: { ...READ_SURE, kind: "paste" as const, columns: [], mapping: null, rows: 2 } })) });
    draw(b);
    await pasteIn("Ravi, 9000000001\nAnitha, 9000000002");
    expect(b.read).toHaveBeenCalledTimes(1);
    expect(screen.getByText("2 leads found.")).toBeInTheDocument();
  });
  it("ONE box and ONE 'Choose a file': no source buttons at all (owner-approved picture, 3 Dec); the page can still open on a sheet (?source=)", () => {
    draw(actions(), "owner", { start: "sheet" });
    expect(screen.queryByRole("radiogroup")).toBeNull();
    expect(screen.queryByRole("radio")).toBeNull();
    expect(screen.getAllByRole("button", { name: /Choose a file/ })).toHaveLength(1);
    expect(screen.getByText("Choose your list")).toBeInTheDocument();
    expect(screen.getByText(/we check the columns, you confirm they agreed to be contacted/)).toBeInTheDocument();
    expect(box().placeholder).toBe("Paste the link of your Google Sheet");
  });
  it("a dropped file is read at once through the file route; a .vcf is a contacts file", async () => {
    const fetchMock = vi.fn(async () => ({ json: async () => ({ ok: true, data: { ...READ_SURE, kind: "file" } }) }) as Response);
    vi.stubGlobal("fetch", fetchMock);
    class FR { result = ""; onload: (() => void) | null = null; onerror: (() => void) | null = null; readAsDataURL() { this.result = "data:text/csv;base64,QUJD"; queueMicrotask(() => this.onload?.()); } }
    vi.stubGlobal("FileReader", FR);
    draw(actions());
    const zone = document.querySelector('[data-part="al-box"]') as HTMLElement;
    await act(async () => void fireEvent.drop(zone, { dataTransfer: { files: [new File(["a,b"], "leads.csv", { type: "text/csv" })] } }));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect((fetchMock.mock.calls[0] as unknown as [string, RequestInit])[0]).toBe("/app/tenants/T/import/send/read");
    expect(JSON.parse(((fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1].body as string))).toMatchObject({ kind: "file", filename: "leads.csv", content_base64: "QUJD" });
    expect(screen.getByText("File: leads.csv")).toBeInTheDocument();
    cleanup();
    const b = actions({ read: vi.fn(async () => ({ ok: true as const, data: { ...READ_SURE, kind: "vcard" as const } })) });
    draw(b);
    await act(async () => void fireEvent.drop(document.querySelector('[data-part="al-box"]')!, { dataTransfer: { files: [new File(["BEGIN:VCARD"], "contacts.vcf")] } }));
    expect(b.read).toHaveBeenCalledWith(expect.objectContaining({ kind: "vcard", filename: "contacts.vcf" }));
  });
  it("a file over 3 MB is refused with its own sentence, nothing is read", async () => {
    const a = actions();
    draw(a);
    const big = new File(["x"], "big.csv");
    Object.defineProperty(big, "size", { value: 4 * 1024 * 1024 });
    await act(async () => void fireEvent.drop(document.querySelector('[data-part="al-box"]')!, { dataTransfer: { files: [big] } }));
    expect(screen.getByRole("alert")).toHaveTextContent("That file is over 3 MB.");
    expect(a.read).not.toHaveBeenCalled();
  });
});

describe("after the first read: ONE line, and the columns only when one is unsure", () => {
  it("'6 rows found. Name, Phone, City look right.' and the table is collapsed under 'Change columns'", async () => {
    draw(actions());
    await pasteIn(URL_);
    expect(screen.getByText("6 rows found. Name, Phone, City look right.")).toBeInTheDocument();
    const cols = document.querySelector('[data-part="al-columns"]') as HTMLDetailsElement;
    expect(cols.open).toBe(false);
    expect(within(cols).getByText("Change columns")).toBeInTheDocument();
  });
  it("a column that is not sure (or no phone column) opens the table at once and says to check it", async () => {
    draw(actions({ read: vi.fn(async () => ({ ok: true as const, data: READ_UNSURE })) }));
    await pasteIn(URL_);
    expect(screen.getByText("6 rows found. Check the columns below.")).toBeInTheDocument();
    expect((document.querySelector('[data-part="al-columns"]') as HTMLDetailsElement).open).toBe(true);
    expect(screen.getByRole("alert")).toHaveTextContent("Match one column to Phone or to E-mail");
    expect(addBtn()).toBeDisabled();
  });
  it("when EVERY used column is sure (exact or partial) only the one line shows and the table stays collapsed, even if the server still says needs_confirmation (planner: the mapping table must not open when all are sure)", async () => {
    draw(actions({ read: vi.fn(async () => ({ ok: true as const, data: { ...READ_SURE, needs_confirmation: true } })) }));
    await pasteIn(URL_);
    expect(screen.getByText("6 rows found. Name, Phone, City look right.")).toBeInTheDocument();
    expect((document.querySelector('[data-part="al-columns"]') as HTMLDetailsElement).open).toBe(false);
    expect(screen.queryByRole("alert")).toBeNull();
  });
  it("a used column that is only a weak or AI guess opens the table", async () => {
    for (const confidence of ["weak", "ai"] as const) {
      cleanup();
      draw(actions({ read: vi.fn(async () => ({ ok: true as const, data: { ...READ_SURE, columns: [COLS[0], { ...COLS[1], confidence }, COLS[2]] } })) }));
      await pasteIn(URL_);
      expect((document.querySelector('[data-part="al-columns"]') as HTMLDetailsElement).open).toBe(true);
    }
  });
  it("fixing the column in the table makes the line sure again and the permission question can go on", async () => {
    draw(actions({ read: vi.fn(async () => ({ ok: true as const, data: READ_UNSURE })) }));
    await pasteIn(URL_);
    fireEvent.change(screen.getByLabelText("This column is: Mob. No."), { target: { value: "phone" } });
    await pick("al-keep");
    expect(addBtn()).not.toBeDisabled();
  });
  it("a read that failed says so plainly; nothing else is drawn", async () => {
    draw(actions({ read: vi.fn(async () => ({ ok: false as const, error: "sheet_not_public" as const })) }));
    await pasteIn(URL_);
    expect(screen.getByRole("alert")).toHaveTextContent("The sheet is private.");
    expect(document.querySelector('[data-part="al-ask"]')).toBeNull();
  });
});

describe("ONE plain permission question; the statement is next to the buttons; nothing is chosen for the person", () => {
  it("shows the question, both answers and their lines; the final button stays OFF until one is pressed", async () => {
    draw(actions());
    await pasteIn(URL_);
    const ask = document.querySelector('[data-part="al-ask"]') as HTMLElement;
    expect(within(ask).getByText("Did these people ask you to contact them?")).toBeInTheDocument();
    expect(within(ask).getByText("For example they filled in your form, messaged you or called you. We record that you confirmed this, with the date.")).toBeInTheDocument(); // never hidden under Details
    expect(within(ask).getByText("They are saved, but nobody is called or messaged.")).toBeInTheDocument();
    expect(within(ask).getAllByRole("radio").every((r) => r.getAttribute("aria-checked") === "false")).toBe(true);
    expect(addBtn()).toBeDisabled();
    expect(screen.getByText("Choose one of the two answers above to continue.")).toBeInTheDocument();
  });
  it("the chosen answer is filled and has a tick; the other is not", async () => {
    draw(actions());
    await pasteIn(URL_);
    await pick("al-yes");
    const yes = document.querySelector('[data-part="al-yes"]') as HTMLElement;
    expect(yes.getAttribute("aria-checked")).toBe("true");
    expect(yes.textContent).toContain("✓");
    expect(yes.className).toContain("bg-ink");
    expect((document.querySelector('[data-part="al-keep"]') as HTMLElement).textContent).not.toContain("✓");
  });
  it("'Yes' sends the CLOSED CHOICE 'asked' and no consent details at all (the server writes the versioned words and its own defaults)", async () => {
    const a = actions();
    draw(a);
    await pasteIn(URL_);
    await pick("al-yes");
    fireEvent.click(screen.getByLabelText(/Keep adding new rows automatically/)); // off: a plain import
    await act(async () => void fireEvent.click(addBtn()));
    expect(a.import).toHaveBeenCalledTimes(1);
    const sent = ((a.import as unknown as { mock: { calls: [Record<string, unknown>][] } }).mock.calls[0])[0];
    expect(sent).toMatchObject({ consent_choice: "asked", consent: null, consent_confirmed: true });
    expect(JSON.stringify(sent)).not.toMatch(/list_name|how_collected|purpose|explicit_consent|legitimate_use/);
  });
  it("'Not sure: just keep them' sends 'keep_only': the contacts are kept and nobody is contacted", async () => {
    const a = actions();
    draw(a);
    await pasteIn(URL_);
    await pick("al-keep");
    fireEvent.click(screen.getByLabelText(/Keep adding new rows automatically/));
    await act(async () => void fireEvent.click(addBtn()));
    expect(a.import).toHaveBeenCalledWith(expect.objectContaining({ consent_choice: "keep_only", consent: null, consent_confirmed: false }));
  });
  it("Details (optional) holds only where the leads came from and what a lead cost: no list name, purpose or basis fields (the server fills those)", async () => {
    const a = actions();
    draw(a);
    await pasteIn(URL_);
    await pick("al-yes");
    const details = document.querySelector('[data-part="al-details"]') as HTMLDetailsElement;
    expect(details.open).toBe(false);
    expect(within(details).queryByLabelText("Name of this list")).toBeNull();
    expect(within(details).queryByLabelText("What you will contact them about")).toBeNull();
    expect(within(details).queryByLabelText("How you got these numbers")).toBeNull();
    fireEvent.click(screen.getByLabelText(/Keep adding new rows automatically/));
    fireEvent.change(screen.getByLabelText("Cost per lead in rupees (optional)"), { target: { value: "12.50" } });
    await act(async () => void fireEvent.click(addBtn()));
    expect(a.import).toHaveBeenCalledWith(expect.objectContaining({ cost_per_lead_paise: 1250, consent_choice: "asked" }));
  });
  it("a bad cost keeps Add off with the reason", async () => {
    draw(actions());
    await pasteIn(URL_);
    await pick("al-yes");
    fireEvent.change(screen.getByLabelText("Cost per lead in rupees (optional)"), { target: { value: "abc" } });
    expect(addBtn()).toBeDisabled();
    expect(screen.getByText("Write an amount like 12 or 12.50.")).toBeInTheDocument();
  });
  it("a Sales member sees no question: leads are kept, nobody is contacted, and there is no keep-in-sync", async () => {
    const a = actions();
    draw(a, "sales");
    await pasteIn(URL_);
    expect(document.querySelector('[data-part="al-yes"]')).toBeNull();
    expect(document.querySelector('[data-part="al-sales"]')).toHaveTextContent("Only the Owner or an Admin can record this.");
    expect(screen.queryByLabelText(/Keep adding new rows automatically/)).toBeNull();
    expect(addBtn()).not.toBeDisabled();
    await act(async () => void fireEvent.click(addBtn()));
    expect(a.import).toHaveBeenCalledWith(expect.objectContaining({ consent_choice: "keep_only", consent: null, consent_confirmed: false }));
  });
});

describe("one final button; a sheet is kept in sync by default", () => {
  it("a sheet: 'Keep adding new rows automatically (every few minutes)' is ON for Owner and Admin, and the button says 'Add and keep in sync'", async () => {
    draw(actions());
    await pasteIn(URL_);
    expect((screen.getByLabelText("Keep adding new rows automatically (every few minutes)") as HTMLInputElement).checked).toBe(true);
    expect(addBtn()).toHaveTextContent("Add and keep in sync");
  });
  it("the number of minutes follows the server (from a sheet already linked)", async () => {
    render(<AddLeads words={words} base="/app/tenants/T" role="owner" test={false} fileEndpoint="/x" actions={actions() as unknown as ImportActions} sheets={{ access: { modes: [] } as never, links: [{ ...LINK, sync_every_min: 5 }] }} />);
    await pasteIn(URL_);
    expect(screen.getByLabelText("Keep adding new rows automatically (every 5 minutes)")).toBeInTheDocument();
  });
  it("'Add and keep in sync' creates the link with the mapping from the read, the consent and ONE link id; no separate import", async () => {
    const a = actions();
    draw(a);
    await pasteIn(URL_);
    await pick("al-yes");
    await act(async () => void fireEvent.click(addBtn()));
    expect(a.createLink).toHaveBeenCalledTimes(1);
    expect(a.createLink).toHaveBeenCalledWith({ link_id: "77777777-7777-4777-8777-777777777777", sheet_url: URL_, mapping: { name: 0, phone: 1, city: 2 }, consent: null, consent_choice: "asked", cost_per_lead_paise: null });
    expect(a.import).not.toHaveBeenCalled();
    expect(screen.getByText("Done. This sheet is linked.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sync now" })).toBeInTheDocument(); // the linked sheet, with Sync now / Pause
    expect(screen.getByRole("button", { name: "Pause" })).toBeInTheDocument();
  });
  it("with keep-in-sync switched off, a sheet is a plain import ('Add leads')", async () => {
    const a = actions();
    draw(a);
    await pasteIn(URL_);
    fireEvent.click(screen.getByLabelText(/Keep adding new rows automatically/));
    expect(addBtn()).toHaveTextContent("Add leads");
    await pick("al-keep");
    await act(async () => void fireEvent.click(addBtn()));
    expect(a.import).toHaveBeenCalledWith(expect.objectContaining({ kind: "sheet", sheet_url: URL_, source: "google_sheet", mapping: { name: 0, phone: 1, city: 2 } }));
    expect(a.createLink).not.toHaveBeenCalled();
  });
});

describe("a clear result, and a save the server did not confirm", () => {
  it("'Added 3, already in 2, skipped 1' with 'See why' (row numbers and reasons), then Go to Leads / Add more leads", async () => {
    draw(actions());
    await pasteIn(URL_);
    fireEvent.click(screen.getByLabelText(/Keep adding new rows automatically/));
    await pick("al-keep");
    await act(async () => void fireEvent.click(addBtn()));
    expect(screen.getByText("Added 3, already in 2, skipped 1")).toBeInTheDocument();
    const why = document.querySelector('[data-part="al-why"]') as HTMLElement;
    expect(why).toHaveTextContent("See why");
    expect(within(why).getByText(/Row 5/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to Leads" })).toHaveAttribute("href", "/app/tenants/T/lead-desk");
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Add more leads" })));
    expect(document.querySelector('[data-part="al-done"]')).toBeNull();
    expect(box().value).toBe("");
  });
  it("a failed or lost import says it may have been saved, offers Reload, and the retry sends the SAME import id", async () => {
    const imp = vi.fn(async () => ({ ok: false as const, error: "unconfirmed" as const }));
    draw(actions({ import: imp as never }));
    await pasteIn(URL_);
    fireEvent.click(screen.getByLabelText(/Keep adding new rows automatically/));
    await pick("al-keep");
    await act(async () => void fireEvent.click(addBtn()));
    expect(screen.getByRole("alert")).toHaveTextContent("We could not confirm it. It may have been saved");
    expect(screen.getByRole("button", { name: "Reload the page" })).toBeInTheDocument();
    await act(async () => void fireEvent.click(addBtn()));
    const ids = imp.mock.calls.map((c) => (c as unknown as [{ import_id: string }])[0].import_id);
    expect(ids).toHaveLength(2);
    expect(ids[0]).toBe(ids[1]);
  });
  it("a failed link create reuses the SAME link id on the retry", async () => {
    const createLink = vi.fn(async () => ({ ok: false as const, error: "unconfirmed" as const }));
    draw(actions({ createLink: createLink as never }));
    await pasteIn(URL_);
    await pick("al-keep");
    await act(async () => void fireEvent.click(addBtn()));
    await act(async () => void fireEvent.click(addBtn()));
    const ids = createLink.mock.calls.map((c) => (c as unknown as [{ link_id: string }])[0].link_id);
    expect(ids[0]).toBe(ids[1]);
  });
  it("a refusal that changed nothing keeps its own sentence (no Reload)", async () => {
    draw(actions({ import: vi.fn(async () => ({ ok: false as const, error: "real_data_gate" as const })) as never }));
    await pasteIn(URL_);
    fireEvent.click(screen.getByLabelText(/Keep adding new rows automatically/));
    await pick("al-keep");
    await act(async () => void fireEvent.click(addBtn()));
    expect(screen.queryByRole("button", { name: "Reload the page" })).toBeNull();
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
});

describe("the sheets already linked are still on the page", () => {
  it("each with Sync now and Pause, from the same row as after a create", () => {
    render(<AddLeads words={words} base="/app/tenants/T" role="admin" test={false} fileEndpoint="/x" actions={actions() as unknown as ImportActions} sheets={{ access: { modes: [] } as never, links: [LINK] }} />);
    expect(screen.getByText("Your lists")).toBeInTheDocument();
    expect(screen.queryByText("Sheets kept in sync")).toBeNull();
    expect(screen.getByRole("button", { name: "Sync now" })).toBeInTheDocument();
  });
  it("a Sales member does not see them", () => {
    render(<AddLeads words={words} base="/app/tenants/T" role="sales" test={false} fileEndpoint="/x" actions={actions() as unknown as ImportActions} sheets={null} />);
    expect(screen.queryByText("Your lists")).toBeNull();
  });
  it("ONE list holds the linked sheets (with Sync now) and the lists added before, newest first, as lines not a table", () => {
    render(<AddLeads words={words} base="/app/tenants/T" role="admin" test={false} fileEndpoint="/x" actions={actions() as unknown as ImportActions} sheets={{ access: { modes: [] } as never, links: [LINK] }} recent={[{ id: "i1", at: "2026-11-28T05:10:00Z", source: "excel_upload", added: 41, already: 5, invalid: 2 }, { id: "i2", at: "2026-11-25T05:10:00Z", source: "paste", added: 6, already: 0, invalid: 0 }]} />);
    expect(screen.getAllByText("Your lists")).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Sync now" })).toBeInTheDocument();
    const rows = document.querySelectorAll('[data-part="al-list-import"]');
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("41 added · 5 already here · 2 not valid");
    expect(rows[1]).toHaveTextContent("6 added");
    expect(rows[1].textContent).not.toMatch(/already here|not valid/);
    expect(document.querySelector("table")).toBeNull();
  });
  it("a Sales member sees the earlier lists but no sheets", () => {
    render(<AddLeads words={words} base="/app/tenants/T" role="sales" test={false} fileEndpoint="/x" actions={actions() as unknown as ImportActions} sheets={null} recent={[{ id: "i1", at: "2026-11-28T05:10:00Z", source: "paste", added: 3, already: 0, invalid: 0 }]} />);
    expect(screen.getByText("Your lists")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sync now" })).toBeNull();
  });
  it("test mode says nothing is sent", () => {
    render(<AddLeads words={words} base="/app/tenants/T" role="owner" test fileEndpoint="/x" actions={actions() as unknown as ImportActions} sheets={null} />);
    expect(screen.getByRole("note")).toHaveTextContent("Test mode:");
  });
});
