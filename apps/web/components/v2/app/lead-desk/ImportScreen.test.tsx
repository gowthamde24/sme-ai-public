import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { ImportResult, PreviewResult, ReadResult, SheetLink } from "@/lib/lead-desk/imports/types";

import { ImportScreen, type ImportActions } from "./ImportScreen";

const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("li.")));
const COUNTS = { ready: 412, duplicates_merged: 20, duplicates_in_file: 3, already_imported: 0, invalid: 9, dnd: 31, no_consent: 0, blocked: 0 };
const READ_PASTE: ReadResult = { kind: "paste", rows: 3, columns: [], fields: [], mapping: null, mapped_by: "none", needs_confirmation: false, warnings: [] };
const READ_FILE: ReadResult = {
  kind: "file", rows: 3, fields: [], mapping: { name: 0 }, mapped_by: "rules", needs_confirmation: true, warnings: ["cells_cut"],
  columns: [{ index: 0, header: "Name", samples: ["Ravi", "Anitha", "Kiran"], field: "name", confidence: "exact" }, { index: 1, header: "Mob. No.", samples: ["9000000001"], field: null, confidence: "none" }],
};
const PREVIEW: PreviewResult = { rows_read: 443, source: "pasted_list", counts: COUNTS, estimate: { messages: 96, call_minutes: 240, cost_paise: 1234, basis: "estimate" }, problems: [{ row: 12, reason: "invalid_number" }, { row: 15, reason: "real_data_gate" }], dnd_lookup: "checked" };
const RESULT: ImportResult = { import_id: "11111111-1111-4111-8111-111111111111", status: "done", source: "pasted_list", consent_id: null, counts: COUNTS, problems: [], created_at: "2026-10-26T10:00:00Z" };
const LINK: SheetLink = { id: "11111111-1111-4111-8111-111111111112", status: "active", source: "google_sheet", last_synced_at: null, last_row_count: null, last_result: null, last_error: null, created_at: "2026-10-26T10:00:00Z", next_sync_at: null };

const actions = (over: Partial<ImportActions> = {}) => ({
  read: vi.fn(async () => ({ ok: true as const, data: READ_PASTE })),
  preview: vi.fn(async () => ({ ok: true as const, data: PREVIEW })),
  import: vi.fn(async () => ({ ok: true as const, data: RESULT })),
  createLink: vi.fn(async () => ({ ok: true as const, data: LINK })),
  linkAct: vi.fn(async (_id: string, what: string) => ({ ok: true as const, data: { ...LINK, status: what === "pause" ? ("paused" as const) : ("active" as const) } })),
  ...over,
});
const draw = (a: ReturnType<typeof actions>, role: "owner" | "admin" | "sales" = "owner", sheets: { access: never; links: SheetLink[] } | null = null) =>
  render(<ImportScreen words={words} base="/app/tenants/T" role={role} test={false} fileEndpoint="/app/tenants/T/import/send" actions={a as unknown as ImportActions} sheets={sheets as never} />);
const paste = async () => {
  fireEvent.click(screen.getByRole("radio", { name: "Paste a list" }));
  fireEvent.change(screen.getByLabelText("Your list, one lead per line"), { target: { value: "Ravi, 9000000001" } });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Read the list" })));
};

beforeEach(() => {
  vi.stubGlobal("crypto", { randomUUID: () => "77777777-7777-4777-8777-777777777777" });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("the import screen (night 4, item 3)", () => {
  it("pasted list: read, confirm consent, check, then the plain preview line and the estimate, then add, then the two ways on", async () => {
    const a = actions();
    draw(a);
    await paste();
    expect(a.read).toHaveBeenCalledWith(expect.objectContaining({ kind: "paste", text: "Ravi, 9000000001", content_base64: null }));
    expect(screen.getByText("3 leads found.")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("These people wrote to me (their enquiry is in writing), or their consent is recorded."));
    expect(screen.getByRole("alert")).toHaveTextContent("Fill in all four to record it.");
    expect(screen.getByRole("button", { name: "Check the list" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Name of this list"), { target: { value: "Open day" } });
    fireEvent.change(screen.getByLabelText("What you will contact them about"), { target: { value: "The new flats" } });
    fireEvent.change(screen.getByLabelText("Why you may contact them"), { target: { value: "legitimate_use" } });
    fireEvent.change(screen.getByLabelText("How you got these numbers"), { target: { value: "Form at the stall" } });
    fireEvent.change(screen.getByLabelText("Cost per lead in rupees (optional)"), { target: { value: "12.50" } });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Check the list" })));
    expect(a.preview).toHaveBeenCalledWith(expect.objectContaining({ consent_confirmed: true, source: "pasted_list" }));
    expect(screen.getByText("412 ready · 23 duplicates merged · 9 invalid · 31 on the Do-Not-Disturb list (WhatsApp only)")).toBeInTheDocument();
    expect(screen.getByText(/About 240 minutes of calls, 96 messages, ₹12/)).toBeInTheDocument();
    expect(screen.getByText(/Not a valid phone number/)).toBeInTheDocument();
    expect(screen.getAllByText(/test people only|only made-up test people/i).length).toBeGreaterThan(1);
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Add these leads" })));
    expect(a.import).toHaveBeenCalledWith(expect.objectContaining({ import_id: "77777777-7777-4777-8777-777777777777", cost_per_lead_paise: 1250, consent: { confirmed: true, list_name: "Open day", purpose: "The new flats", basis: "legitimate_use", how_collected: "Form at the stall" } }));
    expect(screen.getByRole("link", { name: "Start a campaign" })).toHaveAttribute("href", "/app/tenants/T/outreach/new?source=pasted_list&use=earlier"); // just imported: straight to the plan, never asked to upload again (re-check of #1720)
    expect(screen.getByRole("link", { name: "Tell your assistant what to do" })).toHaveAttribute("href", "/app/tenants/T/tasks?new=1");
  });

  it("a retry of the same import keeps the same id; other content gets a new one", async () => {
    let n = 0;
    vi.stubGlobal("crypto", { randomUUID: () => `77777777-7777-4777-8777-77777777777${n++}` });
    const a = actions({ import: vi.fn().mockResolvedValueOnce({ ok: false, error: "down" }).mockResolvedValue({ ok: true, data: RESULT }) });
    draw(a);
    await paste();
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Check the list" })));
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Add these leads" })));
    expect(screen.getByRole("alert")).toHaveTextContent("That did not work. Nothing was changed. Try again.");
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Add these leads" })));
    const ids = (a.import as unknown as { mock: { calls: [{ import_id: string }][] } }).mock.calls.map((c) => c[0].import_id);
    expect(ids[0]).toBe(ids[1]);
  });

  it("without the confirmation, the preview is asked without it and says nothing is sent", async () => {
    const a = actions({ preview: vi.fn(async () => ({ ok: true as const, data: { ...PREVIEW, counts: { ...COUNTS, no_consent: 412 }, estimate: { messages: 0, call_minutes: 0, cost_paise: 0, basis: "estimate" as const } } })) });
    draw(a);
    await paste();
    expect(screen.getByText("Without this record the leads are saved, but nothing is sent to them.")).toBeInTheDocument();
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Check the list" })));
    expect(a.preview).toHaveBeenCalledWith(expect.objectContaining({ consent_confirmed: false }));
    expect(screen.getByText(/412 saved, nothing is sent to them \(no record\)/)).toBeInTheDocument();
    expect(screen.queryByText(/About .* minutes of calls/)).toBeNull();
  });

  it("a Sales member sees why nothing is sent, has no consent box and cannot keep a sheet in sync", async () => {
    const a = actions();
    draw(a, "sales");
    await paste();
    expect(screen.getByText(/Only the Owner or an Admin can record this/)).toBeInTheDocument();
    expect(screen.queryByLabelText("These people wrote to me (their enquiry is in writing), or their consent is recorded.")).toBeNull();
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Check the list" })));
    expect(a.preview).toHaveBeenCalledWith(expect.objectContaining({ consent_confirmed: false }));
    cleanup();
    draw(actions(), "sales");
    fireEvent.click(screen.getByRole("radio", { name: "Google Sheet" }));
    expect(screen.getByText("Keeping a sheet in sync is for the Owner and Admin.")).toBeInTheDocument();
  });

  it("columns: each shows its header, three sample values and a select; a phone or an e-mail must be matched before going on", async () => {
    const a = actions({ read: vi.fn(async () => ({ ok: true as const, data: READ_FILE })) });
    draw(a);
    fireEvent.click(screen.getByRole("radio", { name: "Paste a list" }));
    fireEvent.click(screen.getByRole("radio", { name: "Excel or CSV file" }));
    const input = document.querySelector("#li-file") as HTMLInputElement;
    await act(async () => fireEvent.change(input, { target: { files: [new File(["Name,Mob. No.\nRavi,9000000001"], "leads.csv", { type: "text/csv" })] } }));
    await waitFor(() => expect(screen.getByText("File: leads.csv")).toBeInTheDocument());
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ ok: true, data: READ_FILE }))));
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Read the list" })));
    // a file goes through the route, not the server action
    expect(a.read).not.toHaveBeenCalled();
    expect(fetch).toHaveBeenCalledWith("/app/tenants/T/import/send/read", expect.objectContaining({ method: "POST" }));
    expect(screen.getByText("Ravi · Anitha · Kiran")).toBeInTheDocument();
    expect(screen.getByText("Very long cells were cut short.")).toBeInTheDocument();
    expect(screen.getByText("Match one column to Phone or to E-mail to go on.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Check the list" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("This column is: Mob. No."), { target: { value: "phone" } });
    expect(screen.queryByText("Match one column to Phone or to E-mail to go on.")).toBeNull();
    expect(screen.getByRole("button", { name: "Check the list" })).toBeEnabled();
    // a field belongs to one column only
    fireEvent.change(screen.getByLabelText("This column is: Name"), { target: { value: "phone" } });
    expect((screen.getByLabelText("This column is: Mob. No.") as HTMLSelectElement).value).toBe("");
    vi.unstubAllGlobals();
  });

  it("Add a lead: a phone number (a name and a note if wanted) goes as a file of one line through the same read, the same consent and the same preview and import", async () => {
    const READ_ONE: ReadResult = { kind: "file", rows: 1, fields: [], mapping: { name: 0, phone: 1, message: 2 }, mapped_by: "rules", needs_confirmation: false, warnings: [], columns: [{ index: 0, header: "name", samples: ["Ravi"], field: "name", confidence: "exact" }, { index: 1, header: "phone", samples: ["9000000001"], field: "phone", confidence: "exact" }, { index: 2, header: "message", samples: ["asked, about \"silk\""], field: "message", confidence: "exact" }] };
    const a = actions();
    render(<ImportScreen one words={words} base="/app/tenants/T" role="owner" test={false} fileEndpoint="/app/tenants/T/import/send" actions={a as unknown as ImportActions} sheets={null} />);
    // no list to choose, no columns table: three fields, only the phone is needed
    expect(screen.queryByRole("radio", { name: "Paste a list" })).toBeNull();
    const check = screen.getByRole("button", { name: "Check this lead" });
    expect(check).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Phone number"), { target: { value: "90000 00001" } });
    fireEvent.change(screen.getByLabelText("Name (optional)"), { target: { value: "Ravi" } });
    fireEvent.change(screen.getByLabelText("A short note (optional)"), { target: { value: 'asked, about "silk"' } });
    expect(check).toBeEnabled();
    // a file goes through the route at every step (read, preview, import)
    const fetched = vi.fn(async (url: string) => new Response(JSON.stringify({ ok: true, data: url.endsWith("/read") ? READ_ONE : url.endsWith("/preview") ? PREVIEW : RESULT })));
    vi.stubGlobal("fetch", fetched);
    await act(async () => fireEvent.click(check));
    const sent = JSON.parse((fetched.mock.calls[0] as unknown as [string, { body: string }])[1].body) as { kind: string; filename: string; content_base64: string; use_ai: boolean };
    expect(fetched).toHaveBeenCalledWith("/app/tenants/T/import/send/read", expect.objectContaining({ method: "POST" }));
    expect(sent).toMatchObject({ kind: "file", filename: "one-lead.csv", use_ai: false });
    expect(new TextDecoder().decode(Uint8Array.from(atob(sent.content_base64), (c) => c.charCodeAt(0)))).toBe('name,phone,message\n"Ravi","90000 00001","asked, about ""silk"""\n');
    expect(screen.queryByText("Which column is what?")).toBeNull();
    // the same consent confirmation as Add leads
    expect(screen.getByLabelText("This person wrote to me (their enquiry is in writing), or their consent is recorded.")).toBeInTheDocument();
    expect(screen.getAllByText("May you contact this person?").length).toBeGreaterThan(0); // (the heading for a screen reader and the box's own legend)
    expect(screen.queryByText(/these people/)).toBeNull();
    expect(screen.getByText("Without this record the lead is saved, but nothing is sent to this person.")).toBeInTheDocument();
    expect(screen.queryByLabelText("Cost per lead in rupees (optional)")).toBeNull();
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "See what will happen" })));
    const body = (n: number) => JSON.parse((fetched.mock.calls[n] as unknown as [string, { body: string }])[1].body) as Record<string, unknown>;
    expect(fetched.mock.calls[1][0]).toBe("/app/tenants/T/import/send/preview");
    expect(body(1)).toMatchObject({ kind: "file", source: "pasted_list", mapping: { name: 0, phone: 1, message: 2 }, consent_confirmed: false });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Add this lead" })));
    expect(fetched.mock.calls[2][0]).toBe("/app/tenants/T/import/send/import");
    expect(body(2)).toMatchObject({ kind: "file", source: "pasted_list", import_id: "77777777-7777-4777-8777-777777777777" });
    expect(screen.getByRole("button", { name: "Add another lead" })).toBeInTheDocument();
    // a Sales member: the same words about one person, and no box to tick
    cleanup();
    render(<ImportScreen one words={words} base="/app/tenants/T" role="sales" test={false} fileEndpoint="/app/tenants/T/import/send" actions={a as unknown as ImportActions} sheets={null} />);
    fireEvent.change(screen.getByLabelText("Phone number"), { target: { value: "90000 00002" } });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Check this lead" })));
    expect(screen.getByText(/You can add the lead, but nothing is sent to this person until the Owner or an Admin records it\./)).toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("a file over 3 MB is refused in the browser before anything is read", async () => {
    draw(actions());
    const big = new File(["x"], "big.csv");
    Object.defineProperty(big, "size", { value: 3_000_001 });
    await act(async () => fireEvent.change(document.querySelector("#li-file") as HTMLInputElement, { target: { files: [big] } }));
    expect(screen.getByRole("alert")).toHaveTextContent("That file is over 3 MB.");
    expect(screen.getByRole("button", { name: "Read the list" })).toBeDisabled();
  });

  it("says in words why a file was refused, and that test mode reads CSV only", async () => {
    const a = actions({ read: vi.fn(async () => ({ ok: false as const, error: "sheet_refused" as const, reason: "too_many_rows" as const })) });
    draw(a);
    await paste();
    expect(screen.getByRole("alert")).toHaveTextContent("That file could not be used. The file has more than 5,000 rows.");
    cleanup();
    draw(actions({ read: vi.fn(async () => ({ ok: false as const, error: "csv_only" as const })) }));
    await paste();
    expect(screen.getByRole("alert")).toHaveTextContent("Test mode reads CSV files and pasted lists only.");
  });

  it("kept sheets: set up once the columns are confirmed, then sync now, pause and resume", async () => {
    const READ_SHEET: ReadResult = { ...READ_FILE, kind: "sheet" };
    const a = actions({ read: vi.fn(async () => ({ ok: true as const, data: READ_SHEET })) });
    const access = { modes: [{ mode: "anyone_with_link", available: true, service_account_email: null }, { mode: "published_csv", available: true, service_account_email: null }, { mode: "service_account", available: false, service_account_email: null }] };
    draw(a, "owner", { access: access as never, links: [LINK] });
    expect(screen.getByText("Sheets kept in sync")).toBeInTheDocument();
    expect(screen.getByText("Active")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: "Google Sheet" }));
    expect(screen.getByText("Sharing it with our own address: ask our team to turn it on.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Link to your Google Sheet"), { target: { value: "https://docs.google.com/spreadsheets/d/abc/edit" } });
    fireEvent.click(screen.getByLabelText("Keep syncing: new rows are added every few minutes"));
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Read the list" })));
    fireEvent.change(screen.getByLabelText("This column is: Mob. No."), { target: { value: "phone" } });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Check the list" })));
    expect(a.preview).toHaveBeenCalledWith(expect.objectContaining({ source: "google_sheet" }));
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Keep this sheet in sync" })));
    expect(a.createLink).toHaveBeenCalledWith(expect.objectContaining({ sheet_url: "https://docs.google.com/spreadsheets/d/abc/edit", mapping: { name: 0, phone: 1 }, link_id: "77777777-7777-4777-8777-777777777777" }));
    expect(screen.getByText("The sheet is now kept in sync. New rows are added every few minutes.")).toBeInTheDocument();
    await act(async () => fireEvent.click(screen.getAllByRole("button", { name: "Sync now" })[0]));
    expect(a.linkAct).toHaveBeenCalledWith(LINK.id, "sync");
    expect(screen.getByText("Queued. It is pulled within a minute.")).toBeInTheDocument();
    await act(async () => fireEvent.click(screen.getAllByRole("button", { name: "Pause" })[0]));
    expect(a.linkAct).toHaveBeenCalledWith(LINK.id, "pause");
    expect(screen.getAllByRole("button", { name: "Resume" })).toHaveLength(1);
  });

  it("test mode says nothing is sent", () => {
    render(<ImportScreen words={words} base="/app/tenants/T" role="owner" test fileEndpoint="/x" actions={actions() as unknown as ImportActions} sheets={null} />);
    expect(screen.getByRole("note")).toHaveTextContent("Test mode: your leads stay in this browser and nothing is sent to anyone.");
  });
});

describe("the page opens on the Google Sheet source when the Sheet card sends the person (?source=sheet)", () => {
  it("start=\"sheet\": the Google Sheet source is the chosen one and its link box is there at once", () => {
    render(<ImportScreen words={words} base="/app/tenants/T" role="owner" test={false} fileEndpoint="/app/tenants/T/import/send" actions={actions() as unknown as ImportActions} sheets={null} start="sheet" />);
    expect(screen.getByRole("radio", { name: "Google Sheet" })).toBeChecked();
    expect(screen.getByLabelText("Link to your Google Sheet")).toBeInTheDocument();
  });
  it("without it the file is the first source, as before", () => {
    render(<ImportScreen words={words} base="/app/tenants/T" role="owner" test={false} fileEndpoint="/app/tenants/T/import/send" actions={actions() as unknown as ImportActions} sheets={null} />);
    expect(screen.getByRole("radio", { name: "Excel or CSV file" })).toBeChecked();
    expect(screen.queryByLabelText("Link to your Google Sheet")).toBeNull();
  });
});

describe("a save the server did not confirm (owner's Google Sheet test, 2 Dec 2026: the link WAS created but the page said Nothing was changed)", () => {
  const READ_SHEET: ReadResult = { ...READ_FILE, kind: "sheet" };
  const keepSheet = async (a: ReturnType<typeof actions>) => {
    draw(a, "owner", { access: { modes: [{ mode: "anyone_with_link", available: true, service_account_email: null }] } as never, links: [] });
    fireEvent.click(screen.getByRole("radio", { name: "Google Sheet" }));
    fireEvent.change(screen.getByLabelText("Link to your Google Sheet"), { target: { value: "https://docs.google.com/spreadsheets/d/abc/edit" } });
    fireEvent.click(screen.getByLabelText("Keep syncing: new rows are added every few minutes"));
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Read the list" })));
    fireEvent.change(screen.getByLabelText("This column is: Mob. No."), { target: { value: "phone" } });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Check the list" })));
  };
  const UNCONFIRMED = "We could not confirm it. It may have been saved: reload the page to check before you try again.";
  it("a failed or lost create of a linked sheet says it could not be confirmed (it may be saved), offers Reload, and never says Nothing was changed", async () => {
    const a = actions({ read: vi.fn(async () => ({ ok: true as const, data: READ_SHEET })), createLink: vi.fn(async () => ({ ok: false as const, error: "unconfirmed" as const })) });
    await keepSheet(a);
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Keep this sheet in sync" })));
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(UNCONFIRMED);
    expect(alert).not.toHaveTextContent("Nothing was changed");
    expect(within(alert).getByRole("button", { name: "Reload the page" })).toBeInTheDocument();
  });
  it("a thrown error (the connection dropped) reads the same way", async () => {
    const a = actions({ read: vi.fn(async () => ({ ok: true as const, data: READ_SHEET })), createLink: vi.fn(async () => { throw new Error("network"); }) });
    await keepSheet(a);
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Keep this sheet in sync" })));
    expect(screen.getByRole("alert")).toHaveTextContent(UNCONFIRMED);
  });
  it("the retry sends the SAME link id, so a retry cannot make a second link", async () => {
    const createLink = vi.fn(async () => ({ ok: false as const, error: "unconfirmed" as const }));
    const a = actions({ read: vi.fn(async () => ({ ok: true as const, data: READ_SHEET })), createLink });
    await keepSheet(a);
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Keep this sheet in sync" })));
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Keep this sheet in sync" })));
    expect(createLink).toHaveBeenCalledTimes(2);
    const ids = createLink.mock.calls.map((c) => (c as unknown as [{ link_id: string }])[0].link_id);
    expect(ids[0]).toBe(ids[1]);
  });
  it("a refusal that really changed nothing keeps its own plain sentence and no Reload button", async () => {
    const a = actions({ read: vi.fn(async () => ({ ok: true as const, data: READ_SHEET })), createLink: vi.fn(async () => ({ ok: false as const, error: "sheet_not_public" as const })) });
    await keepSheet(a);
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Keep this sheet in sync" })));
    expect(screen.getByRole("alert")).toHaveTextContent("The sheet is private.");
    expect(screen.queryByRole("button", { name: "Reload the page" })).toBeNull();
  });
  it("a failed IMPORT (a write) says the same; a failed READ or CHECK (nothing is written) keeps 'Nothing was changed'", async () => {
    const a = actions({ import: vi.fn(async () => ({ ok: false as const, error: "unconfirmed" as const })) });
    draw(a);
    await paste();
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Check the list" })));
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Add these leads" })));
    expect(screen.getByRole("alert")).toHaveTextContent(UNCONFIRMED);
    cleanup();
    const b = actions({ read: vi.fn(async () => ({ ok: false as const, error: "down" as const })) });
    draw(b);
    fireEvent.click(screen.getByRole("radio", { name: "Paste a list" }));
    fireEvent.change(screen.getByLabelText("Your list, one lead per line"), { target: { value: "Ravi, 9000000001" } });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Read the list" })));
    expect(screen.getByRole("alert")).toHaveTextContent("That did not work. Nothing was changed. Try again.");
    expect(screen.queryByRole("button", { name: "Reload the page" })).toBeNull();
  });
  it("the Reload button reloads the page", async () => {
    const reload = vi.fn();
    vi.stubGlobal("location", { ...window.location, reload });
    const a = actions({ import: vi.fn(async () => ({ ok: false as const, error: "unconfirmed" as const })) });
    draw(a);
    await paste();
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Check the list" })));
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Add these leads" })));
    fireEvent.click(screen.getByRole("button", { name: "Reload the page" }));
    expect(reload).toHaveBeenCalledTimes(1);
  });
});

describe("a list where every row is one we already have (owner's test, 2 Dec 2026: '0 ready · 5 duplicates merged' then 'every row has a problem')", () => {
  const dups = { ...COUNTS, ready: 0, duplicates_merged: 5, duplicates_in_file: 0, already_imported: 0, invalid: 0, dnd: 0, no_consent: 0, blocked: 0 };
  const draws = async (counts: typeof COUNTS) => {
    const a = actions({ preview: vi.fn(async () => ({ ok: true as const, data: { ...PREVIEW, problems: [], counts } })) });
    draw(a);
    await paste();
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Check the list" })));
    return a;
  };
  it("says 'All 5 are already in your leads (nothing new to add).', no red box, and the Add button stays off", async () => {
    await draws(dups);
    expect(screen.getByText("All 5 are already in your leads (nothing new to add).")).toBeInTheDocument();
    expect(screen.queryByText("Nothing can be added: every row has a problem.")).toBeNull();
    expect(screen.getByRole("button", { name: "Add these leads" })).toBeDisabled();
  });
  it("counts every kind of duplicate (merged, imported before, repeated in the list)", async () => {
    await draws({ ...dups, duplicates_merged: 2, already_imported: 1, duplicates_in_file: 2 });
    expect(screen.getByText("All 5 are already in your leads (nothing new to add).")).toBeInTheDocument();
  });
  it("rows that are really invalid, do-not-call or blocked keep the red 'every row has a problem' and no 'already in your leads'", async () => {
    for (const bad of [{ invalid: 3 }, { dnd: 2 }, { blocked: 1 }]) {
      cleanup();
      await draws({ ...dups, ...bad });
      expect(screen.getByText("Nothing can be added: every row has a problem.")).toBeInTheDocument();
      expect(screen.queryByText(/already in your leads/)).toBeNull();
      expect(screen.getByRole("button", { name: "Add these leads" })).toBeDisabled();
    }
  });
  it("when some rows can be added, neither message shows", async () => {
    await draws({ ...dups, ready: 3 });
    expect(screen.queryByText(/already in your leads/)).toBeNull();
    expect(screen.queryByText("Nothing can be added: every row has a problem.")).toBeNull();
  });
});


describe("the other sources can be the first one too (?source=paste / vcf)", () => {
  it("start=paste opens the pasted list box; start=vcard opens the contacts file", () => {
    render(<ImportScreen words={words} base="/app/tenants/T" role="owner" test={false} fileEndpoint="/x" actions={actions() as unknown as ImportActions} sheets={null} start="paste" />);
    expect(screen.getByRole("radio", { name: "Paste a list" })).toBeChecked();
    expect(screen.getByLabelText("Your list, one lead per line")).toBeInTheDocument();
    cleanup();
    render(<ImportScreen words={words} base="/app/tenants/T" role="owner" test={false} fileEndpoint="/x" actions={actions() as unknown as ImportActions} sheets={null} start="vcard" />);
    expect(screen.getAllByRole("radio").filter((r) => r.getAttribute("aria-checked") === "true" || (r as HTMLInputElement).checked)).toHaveLength(1);
  });
});
