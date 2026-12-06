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
  it("draws three boxed lists by what the shop wants, each row with a mark named after the tool, a state phrase and one action", () => {
    view([
      { group: "in", tools: [tool({ state: "connected", received7d: 14, lastAt: "2026-12-04T10:00:00Z", action: "change" }), tool({ id: "form", mark: "website", nameKey: "form", factKey: "form.none", href: "/lead-sources/form" })] },
      { group: "out", tools: [tool({ id: "out-hubspot", group: "out", mark: "hubspot", nameKey: null, label: "HubSpot", factKey: "out.none", steps: false, href: "/connectors?classic=1&open=hubspot" })] },
      { group: "cal", tools: [tool({ id: "google_calendar", group: "cal", mark: "google_calendar", nameKey: "google_calendar", factKey: "google_calendar.none", steps: false, action: "change", state: "connected" })] },
    ]);
    expect(screen.getByRole("heading", { name: "Get leads from" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Send results to" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Calendar" })).toBeInTheDocument();
    const sheet = row("sheet");
    expect(within(sheet).getByRole("img", { name: "Google Sheet" })).toHaveAttribute("data-mark", "letter"); // Google asks for permission first (docs/connectors-marks.md)
    expect(within(sheet).getByText("Connected")).toBeInTheDocument();
    expect(sheet.textContent).toContain("Last lead 2 hours ago · 14 this week");
    expect(within(sheet).getByRole("link", { name: "Change: Google Sheet" })).toHaveAttribute("href", `${base}/lead-sources/sheet`);
    expect(within(sheet).getAllByRole("link")).toHaveLength(1);
    expect(row("form").textContent).toContain("Not connected · People who fill the form on your website.");
    expect(within(row("form")).getByRole("link", { name: "Connect: Your website form" })).toHaveAttribute("href", `${base}/lead-sources/form`);
    expect(within(row("out-hubspot")).getByRole("img", { name: "HubSpot" })).toHaveAttribute("data-mark", "image"); // the vendor's own public app icon (docs/connectors-marks.md)
    expect(within(row("google_calendar")).getByRole("img", { name: "Google Calendar" })).toBeInTheDocument();
  });
  it("a tool the set has no mark for gets a lettered tile named after it", () => {
    view([{ group: "out", tools: [tool({ id: "out-salesforce", group: "out", mark: "zoho_crm", nameKey: null, label: "Salesforce", factKey: "out.none", steps: false })] }]);
    const tile = within(row("out-salesforce")).getByRole("img", { name: "Salesforce" });
    expect(tile).toHaveAttribute("data-mark", "letter");
    expect(tile).toHaveTextContent("S");
  });
  it("a tool that needs a look says so in the owner's phrase, with the API's own sentence or the reason in plain words, and ONE solid Fix it button", () => {
    view([{ group: "in", tools: [tool({ id: "facebook", mark: "meta", nameKey: "facebook", state: "needs_attention", reason: "signin_again", problemText: "Facebook asked you to sign in again.", action: "reconnect", href: "/lead-sources/facebook" })] }]);
    expect(row("facebook").textContent).toContain("Needs a look · Facebook asked you to sign in again.");
    expect(within(row("facebook")).getByRole("link", { name: "Fix it: Facebook lead ads" }).className).toMatch(/bg-brand|btn|primary/);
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
    expect(fold.contains(row("out-hubspot"))).toBe(false);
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
    const r = row("out-zoho_crm");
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
    expect(within(row("out-zoho_crm")).queryByRole("checkbox")).toBeNull();
    fireEvent.click(within(row("out-salesforce")).getByLabelText("This is a test account"));
    fireEvent.click(within(row("out-salesforce")).getByRole("button", { name: "Connect: Salesforce" }));
    await waitFor(() => expect(start).toHaveBeenCalledWith("salesforce", "sandbox"));
    fireEvent.click(within(row("out-hubspot")).getByRole("button", { name: "Connect: HubSpot" }));
    await waitFor(() => expect(start).toHaveBeenLastCalledWith("hubspot", undefined)); // not ticked: the ordinary sign-in
    cleanup(); // (after a start the button stays busy while the browser leaves the page: draw the list again for the ticked case)
    view([{ group: "out", tools: [tool({ ...zoho, id: "out-hubspot", mark: "hubspot", label: "HubSpot", oauth: "hubspot", variants: ["eu"] })] }], [], start);
    fireEvent.click(within(row("out-hubspot")).getByLabelText("My HubSpot is in Europe"));
    fireEvent.click(within(row("out-hubspot")).getByRole("button", { name: "Connect: HubSpot" }));
    await waitFor(() => expect(start).toHaveBeenLastCalledWith("hubspot", "eu"));
  });
  it("a refusal is said in one plain sentence under the button: the second step for a CRM, Google's own words for the calendar; the browser stays", async () => {
    const start = vi.fn(async () => ({ ok: false as const, error: "crm:mfa" }));
    const startCalendar = vi.fn(async () => ({ ok: false as const, error: "gcal:needs_reconnect" }));
    view([{ group: "out", tools: [zoho] }, { group: "cal", tools: [tool({ id: "google_calendar", group: "cal", mark: "google_calendar", nameKey: "google_calendar", factKey: "google_calendar.none", steps: false, action: "connect", oauth: "google_calendar" })] }], [], start, startCalendar);
    fireEvent.click(within(row("out-zoho_crm")).getByRole("button"));
    expect(await within(row("out-zoho_crm")).findByRole("alert")).toHaveTextContent("Confirm your sign-in code first, then try again.");
    fireEvent.click(within(row("google_calendar")).getByRole("button"));
    expect(await within(row("google_calendar")).findByRole("alert")).toHaveTextContent("Google no longer accepts the permission. Press Connect again.");
    expect(startCalendar).toHaveBeenCalledTimes(1);
    expect(start).not.toHaveBeenCalledWith("google_calendar", expect.anything()); // the calendar has its own action: the CRM one is never asked about it
    expect(assign).not.toHaveBeenCalled();
    expect(tab.close).toHaveBeenCalled(); // the blank tab opened for the sign-in is closed when the start is refused
  });
  it("a connected sign-in tool is a plain Change link, and without the sign-in action the row falls back to its link", () => {
    view([{ group: "out", tools: [tool({ ...zoho, state: "connected", action: "change", oauth: null, href: "/connectors?classic=1&open=zoho_crm" })] }]);
    expect(within(row("out-zoho_crm")).getByRole("link", { name: "Change: Zoho CRM" })).toHaveAttribute("href", `${base}/connectors?classic=1&open=zoho_crm`);
    cleanup();
    view([{ group: "out", tools: [zoho] }]);
    expect(within(row("out-zoho_crm")).getByRole("link", { name: "Connect: Zoho CRM" })).toBeInTheDocument();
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
    expect(document.querySelector('[data-tool="sheet"]')!.closest('[data-part="technical"]')).toBeNull();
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
    expect(within(document.querySelector('[data-tool="sheet"]') as HTMLElement).getAllByRole("button", { name: "Check again" })).toHaveLength(1);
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
  it("a connected CRM that brings leads in says so under 'Get leads from' (On with the last read, or Off), and its button opens the same card", () => {
    view([{ group: "in", tools: [pullRow()] }]);
    expect(row("in-zoho_crm")).toHaveTextContent(/Zoho CRM/);
    expect(row("in-zoho_crm")).toHaveTextContent(/Bringing new leads: On · Last read/);
    expect(within(row("in-zoho_crm")).getByRole("link", { name: "Change: Zoho CRM" })).toHaveAttribute("href", `${base}/connectors?classic=1&open=zoho_crm`);
    cleanup();
    view([{ group: "in", tools: [pullRow({ pull: { on: false, lastAt: null } })] }]);
    expect(row("in-zoho_crm")).toHaveTextContent("Bringing new leads: Off");
    cleanup();
    view([{ group: "in", tools: [pullRow({ pull: { on: true, lastAt: null } })] }]);
    expect(row("in-zoho_crm")).toHaveTextContent("Bringing new leads: On · Not read yet");
  });
  it("not connected: the same Connect button as the results row, and the plain 'new leads can come in from here too'", () => {
    view([{ group: "in", tools: [pullRow({ state: "not_connected", pull: null, action: "connect", oauth: "zoho_crm" })] }], [], vi.fn(async () => ({ ok: false as const, error: "crm:mfa" })));
    expect(within(row("in-zoho_crm")).getByRole("button", { name: "Connect: Zoho CRM" })).toBeInTheDocument();
    expect(row("in-zoho_crm")).toHaveTextContent("New leads can come in from here too.");
  });
  it("the sheet leads come in from and the sheet results go into read as ONE tool with two jobs: the same name, a phrase for each, and the sentence 'Save results into a sheet of yours.'", () => {
    view([
      { group: "in", tools: [tool({ job: "sheet.in" })] },
      { group: "out", tools: [tool({ id: "out-google_sheets", group: "out", mark: "google_sheets", nameKey: "sheet", factKey: "sheet.out", job: "sheet.out", href: "/connectors?classic=1&open=google_sheets" })] },
    ]);
    expect(row("sheet")).toHaveTextContent("Google Sheet · bring leads in from a sheet");
    expect(row("out-google_sheets")).toHaveTextContent("Google Sheet · save calls and leads into a sheet");
    expect(row("out-google_sheets")).toHaveTextContent("Save results into a sheet of yours.");
  });
});
