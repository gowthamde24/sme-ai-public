import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { Sections, Tool } from "@/lib/connectors/unified";

import { ConnectList } from "./ConnectList";
import type { StartTool } from "./OauthButton";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), replace: vi.fn(), push: vi.fn() }) }));
const fakeTab = () => {
  const tab = { closed: false, opener: {} as unknown, document: { title: "", body: { textContent: "" } }, location: { href: "" }, close: vi.fn(() => void (tab.closed = true)) };
  return tab;
};
afterEach(cleanup);
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => /^(cx|crm\.fail|crm\.oauth|crm\.setup|lsrc\.cop|gcal\.err)\./.test(k)));
const tool = (over: Partial<Tool>): Tool => ({ id: "sheet", group: "in", mark: "sheets", nameKey: "sheet", label: null, state: "not_connected", received7d: null, lastAt: null, reason: null, problemText: null, factKey: "sheet.none", steps: true, action: "setup", href: "/lead-sources/sheet", oauth: null, variants: [], more: false, technical: false, ...over });
const NOW = Date.parse("2026-12-04T12:00:00Z");
const base = "/app/tenants/t1";
const view = (sections: Sections, failed: ("in" | "out" | "cal")[] = [], start?: StartTool, startCalendar?: () => ReturnType<StartTool>) => render(<ConnectList words={words} lang="en" base={base} sections={sections} failed={failed} now={NOW} start={start} startCalendar={startCalendar} />);
const row = (id: string) => document.querySelector(`[data-tool="${id}"]`) as HTMLElement;

describe("ConnectList: one row for each tool, its own mark, its state in one phrase, ONE button", () => {
  it("draws ONE list grouped by what each tool is, each row with a mark named after the tool, a chip for each job (with its state) and ONE action", () => {
    view([
      { group: "in", tools: [tool({ state: "connected", received7d: 14, lastAt: "2026-12-04T10:00:00Z", action: "change", kind: "sheets" }), tool({ id: "form", mark: "website", nameKey: "form", factKey: "form.none", href: "/lead-sources/form", kind: "website" })] },
      { group: "out", tools: [tool({ id: "out-hubspot", group: "out", mark: "hubspot", nameKey: null, label: "HubSpot", factKey: "out.none", steps: false, href: "/lead-sources?tool=hubspot", type: "hubspot" })] },
      { group: "cal", tools: [tool({ id: "google_calendar", group: "cal", mark: "google_calendar", nameKey: "google_calendar", factKey: "google_calendar.none", steps: false, action: "change", state: "connected" })] },
    ]);
    for (const h of ["CRMs and apps", "Lead sources", "Calendar"]) expect(screen.getByRole("heading", { name: h })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Get leads from" })).toBeNull(); // the two columns are gone
    expect(screen.queryByRole("heading", { name: "Send results to" })).toBeNull();
    const sheet = row("google_sheets");
    expect(within(sheet).getByRole("img", { name: "Google Sheet" })).toHaveAttribute("data-mark", "own"); // Google asks for permission first (docs/connectors-marks.md): a spreadsheet picture we drew, not a letter box
    expect(within(sheet).getByText("Connected · Last lead 2 hours ago · 14 this week")).toBeInTheDocument();
    expect(sheet.textContent).toContain("Customers come in:");
    expect(within(sheet).getByRole("link", { name: "Change: Google Sheet" })).toHaveAttribute("href", `${base}/lead-sources?tool=google_sheets`); // opens in the panel on this page
    expect(within(sheet).getAllByRole("link")).toHaveLength(1);
    expect(row("website").textContent).toContain("Customers come in: Not connected");
    expect(row("website").textContent).toContain("People who fill the form on your website.");
    expect(within(row("website")).getByRole("link", { name: "Connect: Your website form" })).toHaveAttribute("href", `${base}/lead-sources?tool=website`);
    expect(row("hubspot").textContent).toContain("Calls and leads go out: Not connected");
    expect(within(row("hubspot")).getByRole("img", { name: "HubSpot" })).toHaveAttribute("data-mark", "image"); // the vendor's own public app icon (docs/connectors-marks.md)
    expect(within(row("google_calendar")).getByRole("img", { name: "Google Calendar" })).toBeInTheDocument();
    expect(within(row("google_calendar")).getByRole("link", { name: /Change: Google Calendar/ })).toHaveAttribute("href", `${base}/lead-sources?tool=google_calendar`); // its settings are in the panel too
  });
  it("a tool that works both ways is ONE row, with both chips (Customers come in first): Google Sheets, and a CRM that can also bring leads in", () => {
    view([
      { group: "in", tools: [tool({ job: "sheet.in", kind: "sheets" }), tool({ id: "in-zoho_crm", mark: "zoho_crm", nameKey: null, label: "Zoho CRM", factKey: "pull.none", steps: false, state: "connected", pull: { on: true, lastAt: "2026-12-04T11:05:00Z" }, type: "zoho_crm" })] },
      { group: "out", tools: [tool({ id: "out-google_sheets", group: "out", mark: "google_sheets", nameKey: "sheet", factKey: "sheet.out", job: "sheet.out", type: "google_sheets", href: "/lead-sources?tool=google_sheets" }), tool({ id: "out-zoho_crm", group: "out", mark: "zoho_crm", nameKey: null, label: "Zoho CRM", factKey: "out.none", steps: false, state: "connected", action: "change", type: "zoho_crm", href: "/lead-sources?tool=zoho_crm" })] },
    ]);
    expect(document.querySelectorAll('[data-tool="google_sheets"]')).toHaveLength(1); // once
    expect(document.querySelectorAll('[data-tool="zoho_crm"]')).toHaveLength(1);
    expect(screen.getAllByText("Google Sheet")).toHaveLength(1);
    expect(screen.getAllByText("Zoho CRM")).toHaveLength(1);
    const sheet = row("google_sheets");
    expect(within(sheet).getByText(/Customers come in:/)).toBeInTheDocument();
    expect(within(sheet).getByText(/Calls and leads go out:/)).toBeInTheDocument();
    expect(sheet.textContent!.indexOf("Customers come in:")).toBeLessThan(sheet.textContent!.indexOf("Calls and leads go out:"));
    expect(within(sheet).getAllByRole("link")).toHaveLength(1); // ONE button for the tool
    const zoho = row("zoho_crm");
    expect(zoho.textContent).toContain("Customers come in: On · Last read");
    expect(zoho.textContent).toContain("Calls and leads go out: Connected");
    expect(within(zoho).getByRole("link", { name: "Change: Zoho CRM" })).toHaveAttribute("href", `${base}/lead-sources?tool=zoho_crm`);
  });
  it("a tool the set has no mark for gets a picture we drew, named after it (no letter box)", () => {
    view([{ group: "out", tools: [tool({ id: "out-zoho_crm", group: "out", mark: "zoho_crm", nameKey: null, label: "Zoho CRM", factKey: "out.none", steps: false })] }]);
    const tile = within(row("zoho_crm")).getByRole("img", { name: "Zoho CRM" });
    expect(tile).toHaveAttribute("data-mark", "own");
    expect(tile.querySelector("svg")).not.toBeNull();
  });
  it("a tool that needs a look says so in the owner's phrase, with the API's own sentence or the reason in plain words, and ONE solid Fix it button", () => {
    view([{ group: "in", tools: [tool({ id: "facebook", mark: "meta", nameKey: "facebook", state: "needs_attention", reason: "signin_again", problemText: "Facebook asked you to sign in again.", action: "reconnect", href: "/lead-sources/facebook" })] }]);
    expect(row("meta").textContent).toContain("Needs a look · Facebook asked you to sign in again.");
    expect(within(row("meta")).getByRole("link", { name: "Fix it: Facebook lead ads" }).className).toMatch(/bg-brand|btn|primary/);
    cleanup();
    view([{ group: "in", tools: [tool({ state: "needs_attention", reason: "key_rejected", action: "reconnect" })] }]);
    expect(screen.getByText(/That key was not accepted\. Paste it again\./)).toBeInTheDocument();
    cleanup();
    view([{ group: "out", tools: [tool({ id: "out-hubspot", group: "out", mark: "hubspot", nameKey: null, label: "HubSpot", state: "needs_attention", reason: "slow", action: "reconnect" })] }]);
    expect(screen.getByText(/They are slow right now\. We will try again\./)).toBeInTheDocument();
  });
  it("the tools most shops start with are shown; every other tool is under More tools in the same box, closed unless one needs a look", () => {
    view([
      { group: "out", tools: [tool({ id: "out-hubspot", group: "out", mark: "hubspot", nameKey: null, label: "HubSpot", steps: false }), tool({ id: "out-pipedrive", group: "out", mark: "pipedrive", nameKey: null, label: "Pipedrive", steps: false, more: true }), tool({ id: "out-airtable", group: "out", mark: "airtable", nameKey: null, label: "Airtable", steps: false, more: true })] },
    ]);
    const fold = document.querySelector('[data-part="more-tools"]') as HTMLDetailsElement;
    expect(fold).not.toBeNull();
    expect(fold.open).toBe(false);
    expect(within(fold).getByText("More tools")).toBeInTheDocument();
    expect(within(fold).getByRole("img", { name: "Pipedrive" })).toHaveAttribute("data-mark", "image"); // its own public app icon (docs/connectors-marks.md)
    expect(within(fold).getByRole("img", { name: "Airtable" })).toHaveAttribute("data-mark", "path");
    expect(fold.contains(row("hubspot"))).toBe(false);
    cleanup();
    view([{ group: "out", tools: [tool({ id: "out-pipedrive", group: "out", mark: "pipedrive", nameKey: null, label: "Pipedrive", steps: false, more: true, state: "needs_attention", reason: "key_rejected" })] }]);
    expect((document.querySelector('[data-part="more-tools"]') as HTMLDetailsElement).open).toBe(true);
  });
  it("a list with no More tools has no fold", () => {
    view([{ group: "in", tools: [tool({})] }]);
    expect(document.querySelector('[data-part="more-tools"]')).toBeNull();
  });
});

describe("ConnectList: a tool you sign in to has ONE Connect button that starts the sign-in", () => {
  const assign = vi.fn();
  let tab = fakeTab();
  beforeEach(() => {
    assign.mockReset();
    tab = fakeTab();
    vi.spyOn(window, "open").mockImplementation((() => tab) as never); // the sign-in opens in a NEW tab, opened inside the click
    vi.stubGlobal("location", { ...window.location, assign });
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });
  const zoho = tool({ id: "out-zoho_crm", group: "out", mark: "zoho_crm", nameKey: null, label: "Zoho CRM", factKey: "out.none", steps: false, action: "connect", oauth: "zoho_crm" });
  it("is a button, not a link; pressing it asks for the sign-in address and sends the browser there", async () => {
    const start = vi.fn(async () => ({ ok: true as const, url: "https://accounts.zoho.com/oauth/v2/auth?x=1" }));
    view([{ group: "out", tools: [zoho] }], [], start);
    const r = row("zoho_crm");
    expect(within(r).queryByRole("link")).toBeNull();
    fireEvent.click(within(r).getByRole("button", { name: "Connect: Zoho CRM" }));
    await waitFor(() => expect(tab.location.href).toBe("https://accounts.zoho.com/oauth/v2/auth?x=1"));
    expect(await within(r).findByText("Waiting for you to finish in the other tab.")).toBeInTheDocument();
    expect(assign).not.toHaveBeenCalled();
    expect(start).toHaveBeenCalledWith("zoho_crm", undefined);
  });
  it("a tool whose sign-in has a choice (Salesforce: a test account; HubSpot: a European HubSpot) has ONE small tick that sends it; a tool without one has none", async () => {
    const start = vi.fn(async () => ({ ok: true as const, url: "https://test.salesforce.com/services/oauth2/authorize?x=1" }));
    view([{ group: "out", tools: [zoho, tool({ ...zoho, id: "out-salesforce", mark: "salesforce", label: "Salesforce", oauth: "salesforce", variants: ["sandbox"], more: true }), tool({ ...zoho, id: "out-hubspot", mark: "hubspot", label: "HubSpot", oauth: "hubspot", variants: ["eu"] })] }], [], start);
    expect(within(row("zoho_crm")).queryByRole("checkbox")).toBeNull();
    fireEvent.click(within(row("salesforce")).getByLabelText("This is a test account"));
    fireEvent.click(within(row("salesforce")).getByRole("button", { name: "Connect: Salesforce" }));
    await waitFor(() => expect(start).toHaveBeenCalledWith("salesforce", "sandbox"));
    fireEvent.click(within(row("hubspot")).getByRole("button", { name: "Connect: HubSpot" }));
    await waitFor(() => expect(start).toHaveBeenLastCalledWith("hubspot", undefined)); // not ticked: the ordinary sign-in
    cleanup(); // (after a start the button stays busy while the browser leaves the page: draw the list again for the ticked case)
    view([{ group: "out", tools: [tool({ ...zoho, id: "out-hubspot", mark: "hubspot", label: "HubSpot", oauth: "hubspot", variants: ["eu"] })] }], [], start);
    expect(within(row("hubspot")).queryByLabelText("My HubSpot is in Europe")).toBeNull(); // not offered any more (owner, 9 Dec 2026)
    fireEvent.click(within(row("hubspot")).getByRole("button", { name: "Connect: HubSpot" }));
    await waitFor(() => expect(start).toHaveBeenLastCalledWith("hubspot", undefined));
  });
  it("a refusal is said in one plain sentence under the button: the second step for a CRM, Google's own words for the calendar; the browser stays", async () => {
    const start = vi.fn(async () => ({ ok: false as const, error: "crm:mfa" }));
    const startCalendar = vi.fn(async () => ({ ok: false as const, error: "gcal:needs_reconnect" }));
    view([{ group: "out", tools: [zoho] }, { group: "cal", tools: [tool({ id: "google_calendar", group: "cal", mark: "google_calendar", nameKey: "google_calendar", factKey: "google_calendar.none", steps: false, action: "connect", oauth: "google_calendar" })] }], [], start, startCalendar);
    fireEvent.click(within(row("zoho_crm")).getByRole("button"));
    expect(await within(row("zoho_crm")).findByRole("alert")).toHaveTextContent("Confirm your sign-in code first, then try again.");
    fireEvent.click(within(row("google_calendar")).getByRole("button"));
    expect(await within(row("google_calendar")).findByRole("alert")).toHaveTextContent("Google no longer accepts the permission. Press Connect again.");
    expect(startCalendar).toHaveBeenCalledTimes(1);
    expect(start).not.toHaveBeenCalledWith("google_calendar", expect.anything()); // the calendar has its own action: the CRM one is never asked about it
    expect(assign).not.toHaveBeenCalled();
    expect(tab.close).toHaveBeenCalled(); // the blank tab opened for the sign-in is closed when the start is refused
  });
  it("a connected sign-in tool is a plain Change link, and without the sign-in action the row falls back to its link", () => {
    view([{ group: "out", tools: [tool({ ...zoho, state: "connected", action: "change", oauth: null, href: "/connectors?classic=1&open=zoho_crm" })] }]);
    expect(within(row("zoho_crm")).getByRole("link", { name: "Change: Zoho CRM" })).toHaveAttribute("href", `${base}/connectors?classic=1&open=zoho_crm`);
    cleanup();
    view([{ group: "out", tools: [zoho] }]);
    expect(within(row("zoho_crm")).getByRole("link", { name: "Connect: Zoho CRM" })).toBeInTheDocument();
  });
});

describe("ConnectList: the rest", () => {
  it("says so once for a part that could not be read", () => {
    view([{ group: "in", tools: [tool({})] }], ["out"]);
    expect(screen.getByRole("status")).toHaveTextContent("Could not read this part right now");
  });
  it("an empty list says nothing is switched on", () => {
    view([]);
    expect(screen.getByText(/Nothing to connect is switched on/)).toBeInTheDocument();
  });
  it("uses no technical word on the page", () => {
    view([{ group: "in", tools: [tool({ state: "needs_attention", reason: "signin_again", action: "reconnect" })] }, { group: "out", tools: [tool({ id: "out-zoho_crm", group: "out", mark: "zoho_crm", nameKey: null, label: "Zoho CRM", steps: false, action: "connect", oauth: "zoho_crm" })] }], [], vi.fn());
    expect(document.body.textContent).not.toMatch(/OAuth|token|webhook|service account|scope|API/i);
  });
});

describe("ConnectList: the technical fold and the sheet panel", () => {
  const web = (over: Partial<Tool> = {}) => tool({ id: "out-web_address", group: "out", mark: "web_address", nameKey: "web_address", factKey: "web_address.none", steps: false, href: "/developers?tab=hooks", technical: true, ...over });
  const mail = () => tool({ id: "email_forward", mark: "email_forward", nameKey: "email_forward", factKey: "email_forward.none", technical: true, more: false });
  it("a collapsed 'More options (for technical users)' fold holds the web-address tool and the address-based lead cards, each with Have us set it up; nothing else is in it", () => {
    view([{ group: "in", tools: [tool({}), mail()] }, { group: "out", tools: [web()] }]);
    const fold = document.querySelector('[data-part="technical"]') as HTMLDetailsElement;
    expect(fold).not.toBeNull();
    expect(fold.open).toBe(false);
    expect(within(fold).getByText("More options (for technical users)")).toBeInTheDocument();
    expect(within(fold).getByText("Send results to a web address")).toBeInTheDocument();
    expect(within(fold).getAllByText(/Have us set it up/).length).toBe(2);
    expect(document.querySelector('[data-tool="google_sheets"]')!.closest('[data-part="technical"]')).toBeNull();
    expect(within(fold).getByRole("link", { name: /Send results to a web address/ })).toHaveAttribute("href", "/app/tenants/t1/developers?tab=hooks");
  });
  it("there is no fold when there is nothing technical (and it opens by itself when something in it needs a look)", () => {
    view([{ group: "in", tools: [tool({})] }]);
    expect(document.querySelector('[data-part="technical"]')).toBeNull();
    cleanup();
    view([{ group: "out", tools: [web({ state: "needs_attention" })] }]);
    expect((document.querySelector('[data-part="technical"]') as HTMLDetailsElement).open).toBe(true);
  });
  it("a sheet that needs a look has ONE button 'Check again' that reads it now, with the address to share and the two choices when the sheet is not shared", async () => {
    const resume = vi.fn(async () => ({ ok: true as const }));
    const sheetFix = { linkId: "l1", lastError: "sheet_not_public" as const, address: "stack19-sheets@p.iam.gserviceaccount.com", resume };
    render(<ConnectList words={words} lang="en" base={base} sections={[{ group: "in", tools: [tool({ state: "needs_attention", action: "reconnect" })] }]} failed={[]} now={NOW} sheetFix={sheetFix} />);
    const panel = document.querySelector('[data-part="sheet-needs-look"]') as HTMLElement;
    expect(within(panel).getByText("We can't open your sheet. Share it with this address again:")).toBeInTheDocument();
    expect(within(panel).getByText("stack19-sheets@p.iam.gserviceaccount.com")).toBeInTheDocument();
    expect(within(panel).getByText("Choose Viewer, and untick Notify people.")).toBeInTheDocument();
    expect(within(document.querySelector('[data-tool="google_sheets"]') as HTMLElement).getAllByRole("button", { name: "Check again" })).toHaveLength(1);
    fireEvent.click(within(panel).getByRole("button", { name: "Check again" }));
    expect(resume).toHaveBeenCalledWith("l1");
    expect(await within(panel).findByRole("status")).toHaveTextContent("Checked.");
  });
  it("a sheet whose columns changed says so in one sentence; a refused check says it did not work", async () => {
    const resume = vi.fn(async () => ({ ok: false as const, error: "down" }));
    render(<ConnectList words={words} lang="en" base={base} sections={[{ group: "in", tools: [tool({ state: "needs_attention", action: "reconnect" })] }]} failed={[]} now={NOW} sheetFix={{ linkId: "l1", lastError: "columns_changed", address: null, resume }} />);
    const panel = document.querySelector('[data-part="sheet-needs-look"]') as HTMLElement;
    expect(within(panel).getByText(/The columns of your sheet changed/)).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("button", { name: "Check again" }));
    expect(await within(panel).findByRole("status")).toHaveTextContent("That did not work.");
  });
});

describe("ConnectList: one tool in both columns", () => {
  const pullRow = (over: Partial<Tool> = {}) => tool({ id: "in-zoho_crm", mark: "zoho_crm", nameKey: null, label: "Zoho CRM", factKey: "pull.none", steps: false, state: "connected", action: "change", href: "/connectors?classic=1&open=zoho_crm", pull: { on: true, lastAt: "2026-12-04T11:05:00Z" }, ...over });
  it("a CRM that can bring leads in: its pull chip says On with the last read, Off, or Not read yet; not connected it is the same single Connect as the results", () => {
    const pull = (over: Partial<Tool> = {}) => tool({ id: "in-zoho_crm", mark: "zoho_crm", nameKey: null, label: "Zoho CRM", factKey: "pull.none", steps: false, state: "connected", action: "change", pull: { on: true, lastAt: "2026-12-04T11:05:00Z" }, type: "zoho_crm", ...over });
    view([{ group: "in", tools: [pull()] }]);
    expect(row("zoho_crm")).toHaveTextContent("Customers come in: On · Last read");
    cleanup();
    view([{ group: "in", tools: [pull({ pull: { on: false, lastAt: null } })] }]);
    expect(row("zoho_crm")).toHaveTextContent("Customers come in: Off");
    cleanup();
    view([{ group: "in", tools: [pull({ pull: { on: true, lastAt: null } })] }]);
    expect(row("zoho_crm")).toHaveTextContent("Customers come in: On · Not read yet");
    cleanup();
    view([{ group: "in", tools: [pull({ state: "not_connected", pull: null, action: "connect", oauth: "zoho_crm" })] }], [], vi.fn(async () => ({ ok: false as const, error: "crm:mfa" })));
    expect(within(row("zoho_crm")).getByRole("button", { name: "Connect: Zoho CRM" })).toBeInTheDocument();
  });
  it("not connected: the same Connect button as the results row, and the plain 'new leads can come in from here too'", () => {
    view([{ group: "in", tools: [pullRow({ state: "not_connected", pull: null, action: "connect", oauth: "zoho_crm" })] }], [], vi.fn(async () => ({ ok: false as const, error: "crm:mfa" })));
    expect(within(row("zoho_crm")).getByRole("button", { name: "Connect: Zoho CRM" })).toBeInTheDocument();
    expect(row("zoho_crm")).toHaveTextContent("New leads can come in from here too.");
  });
});
