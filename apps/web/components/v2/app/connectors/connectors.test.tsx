import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { parseCard, parseConnection, parseDeliveries, parsePage, failOf } from "@/lib/api/crm-push";
import { ApiRequestError } from "@/lib/api/client";
import { SAMPLE_PAGE } from "@/lib/crm-push/sample";
import type { Card } from "@/lib/api/crm-push";

import type { ConnectorActions } from "./actions";
import { ConnectorsView, CHIPS } from "./ConnectorsView";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), replace: vi.fn(), push: vi.fn() }) }));
const fakeTab = () => {
  const tab = { closed: false, opener: {} as unknown, document: { title: "", body: { textContent: "" } }, location: { href: "" }, close: vi.fn(() => void (tab.closed = true)) };
  return tab;
};
afterEach(cleanup);
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("crm.")));
const KEY = "sekret-key-0123456789";
const actions = (over: Partial<ConnectorActions> = {}): ConnectorActions => ({ connect: vi.fn(), change: vi.fn(), disconnect: vi.fn(), test: vi.fn(), log: vi.fn(), retry: vi.fn(), pull: vi.fn(), readNow: vi.fn(), send: vi.fn(), start: vi.fn(), finish: vi.fn(), ...over });
const view = (a: ConnectorActions, page = SAMPLE_PAGE, extra: Partial<{ readOnly: boolean; webhooks: { count: number } | null }> = {}) =>
  render(<ConnectorsView words={words} ui="en" page={page} actions={a} readOnly={extra.readOnly ?? false} webhooks={extra.webhooks === undefined ? { count: 2 } : extra.webhooks} developersHref="/app/tenants/T/developers" />);
const card = (type: string) => document.querySelector(`[data-part="connector"][data-type="${type}"]`) as HTMLElement;
const connected = parseConnection({ id: "00000000-0000-4000-8000-0000000000a1", config: {}, mapping: { name: "firstname" }, events: ["call.completed"], active: true, health: { status: "ok" }, last_test: null });

describe("Connectors page", () => {
  it("shows a card for each tool with Connected, Not connected or Needs setup by us, the chips and the rules line", () => {
    view(actions());
    expect(within(card("hubspot")).getByText("Connected")).toBeInTheDocument();
    expect(within(card("leadsquared")).getByText("Not connected")).toBeInTheDocument();
    expect(within(card("zoho_crm")).getByText("Needs setup by us")).toBeInTheDocument();
    expect(screen.getByText("Works with anything that can send a web request")).toBeInTheDocument();
    const chips = document.querySelector('[data-part="connector-chips"]') as HTMLElement;
    for (const c of CHIPS) expect(within(chips).getByText(c)).toBeInTheDocument();
    expect(screen.getByText(/Calling hours, consent and do-not-call stay as they are/)).toBeInTheDocument();
    expect(within(card("web_address")).getByRole("link", { name: "Open webhooks" })).toHaveAttribute("href", "/app/tenants/T/developers?tab=hooks");
  });
  it("a tool that needs setup by us says so and has no connect form", () => {
    view(actions());
    fireEvent.click(within(card("zoho_crm")).getByRole("button", { name: "Open" }));
    expect(within(card("zoho_crm")).getByText(/Zoho is not switched on yet\. We set it up together with you/)).toBeInTheDocument();
    expect(within(card("zoho_crm")).getByText("Have us set it up")).toBeInTheDocument();
    expect(within(card("zoho_crm")).queryByRole("button", { name: /Connect with/ })).toBeNull();
    expect(within(card("zoho_crm")).queryByRole("button", { name: "Save and connect" })).toBeNull();
  });
  it("the connect form has a labelled field for each key and setting, hides the key, sends it once and clears it", async () => {
    const connect = vi.fn(async () => ({ ok: true as const, connection: connected }));
    view(actions({ connect }));
    fireEvent.click(within(card("leadsquared")).getByRole("button", { name: "Open" }));
    const panel = card("leadsquared");
    expect(within(panel).getByText("Before you connect")).toBeInTheDocument();
    const save = within(panel).getByRole("button", { name: "Save and connect" });
    expect(save).toBeDisabled();
    const access = within(panel).getByLabelText("Access key") as HTMLInputElement;
    expect(access.type).toBe("password");
    fireEvent.change(access, { target: { value: KEY } });
    fireEvent.change(within(panel).getByLabelText("Second key"), { target: { value: "other-secret-0123456789" } });
    fireEvent.change(within(panel).getByLabelText("API host"), { target: { value: "api-in21.leadsquared.com" } });
    fireEvent.click(save);
    await waitFor(() => expect(connect).toHaveBeenCalledWith("leadsquared", { credentials: { access_key: KEY, second_key: "other-secret-0123456789" }, settings: { host: "api-in21.leadsquared.com" } }));
    await waitFor(() => expect(within(panel).getByText("Connected")).toBeInTheDocument());
    expect(document.body.textContent).not.toContain(KEY);
    expect(document.body.innerHTML).not.toContain(KEY);
  });
  it("a refused form says why in one plain sentence", async () => {
    const connect = vi.fn(async () => ({ ok: false as const, error: "settings" as const }));
    view(actions({ connect }));
    fireEvent.click(within(card("leadsquared")).getByRole("button", { name: "Open" }));
    const panel = card("leadsquared");
    for (const [label, value] of [["Access key", "a1234567"], ["Second key", "b1234567"], ["API host", "nope.example.com"]]) fireEvent.change(within(panel).getByLabelText(label), { target: { value } });
    fireEvent.click(within(panel).getByRole("button", { name: "Save and connect" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Check the details you typed");
  });
  it("a connected card shows when to send, the field table, Test connection with a plain result, Pause and the log", async () => {
    const test = vi.fn(async () => ({ ok: true as const, result: { ok: false, reason: "auth" as const } }));
    const log = vi.fn(async () => ({ ok: true as const, log: parseDeliveries({ items: [{ id: "11111111-1111-4111-8111-111111111111", event: "call.completed", status: "delivered", attempts: 1, result: "noted", last_status_code: 201, last_error: null, created_at: "2026-11-25T10:00:00Z" }], next_before: null }) }));
    const change = vi.fn(async () => ({ ok: true as const, connection: { ...parseConnection({ id: "00000000-0000-4000-8000-0000000000a1", config: {}, mapping: {}, events: ["call.completed", "lead.created"], active: false, health: { status: "ok" } }) } }));
    view(actions({ test, log, change }));
    fireEvent.click(within(card("hubspot")).getByRole("button", { name: "Open" }));
    const panel = card("hubspot");
    expect(await within(panel).findByText("When to send")).toBeInTheDocument(); // (the Advanced body is its own chunk: it arrives a moment after the card)
    expect(within(panel).getByText("Which field goes where")).toBeInTheDocument();
    expect(within(panel).getByLabelText("Phone number")).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("button", { name: "Test connection" }));
    expect(await within(panel).findByText(/Not working yet\. The other tool did not accept the key/)).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("button", { name: "Delivery log" }));
    expect(await within(panel).findByText(/Sent · Note added · 1 tries · 201/)).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("button", { name: "Pause" }));
    await waitFor(() => expect(change).toHaveBeenCalledWith("hubspot", { active: false }));
    expect(await within(panel).findByText("Paused. Nothing is sent until you resume.")).toBeInTheDocument();
  });
  it("saves the field table with the field the person picked, and a typed-in field name", async () => {
    const change = vi.fn(async () => ({ ok: true as const, connection: connected }));
    view(actions({ change }));
    fireEvent.click(within(card("hubspot")).getByRole("button", { name: "Open" }));
    const panel = card("hubspot");
    fireEvent.change(await within(panel).findByLabelText("Where the lead came from"), { target: { value: "__other" } });
    fireEvent.change(within(panel).getByLabelText("Field name in the other tool"), { target: { value: "lead_source_custom" } });
    fireEvent.click(within(panel).getByRole("button", { name: "Save fields" }));
    await waitFor(() => expect(change).toHaveBeenCalled());
    const sent = (change.mock.calls[0] as unknown[])[1] as { mapping: Record<string, string> };
    expect(sent.mapping.source).toBe("lead_source_custom");
    expect(sent.mapping.name).toBe("firstname");
  });
  it("a failing connection is the neutral notice with a way to try again, and disconnecting asks first", async () => {
    const failing = { ...SAMPLE_PAGE, items: SAMPLE_PAGE.items.map((c) => (c.type === "hubspot" && c.connection ? { ...c, connection: { ...c.connection, failing: true } } : c)) };
    const retry = vi.fn(async () => ({ ok: true as const, requeued: 3 }));
    const disconnect = vi.fn(async () => ({ ok: true as const }));
    view(actions({ retry, disconnect }), failing);
    expect(within(card("hubspot")).getByText("Connected, some results could not be sent")).toBeInTheDocument();
    fireEvent.click(within(card("hubspot")).getByRole("button", { name: "Open" }));
    const panel = card("hubspot");
    expect(within(panel).getAllByRole("status")[0]).toHaveTextContent("Some results could not be sent to HubSpot");
    fireEvent.click(within(panel).getByRole("button", { name: "Try the failed ones again" }));
    expect(await within(panel).findByText("Queued again: 3.")).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("button", { name: "Disconnect" }));
    expect(within(panel).getByText(/removes the connection, its log and the saved key/)).toBeInTheDocument();
    expect(disconnect).not.toHaveBeenCalled();
    fireEvent.click(within(panel).getByRole("button", { name: "Yes, disconnect" }));
    await waitFor(() => expect(disconnect).toHaveBeenCalledWith("hubspot"));
    await waitFor(() => expect(within(card("hubspot")).getByText("Not connected")).toBeInTheDocument());
  });
  it("the review sample says nothing is sent and switches every button off", () => {
    view(actions(), SAMPLE_PAGE, { readOnly: true });
    expect(screen.getByText(/sample cards for review/)).toBeInTheDocument();
    fireEvent.click(within(card("leadsquared")).getByRole("button", { name: "Open" }));
    expect(within(card("leadsquared")).getByRole("button", { name: "Save and connect" })).toBeDisabled();
  });
  it("the web address card says so when webhooks are not open", () => {
    view(actions(), SAMPLE_PAGE, { webhooks: null });
    expect(within(card("web_address")).getByText("Web addresses are not open for your workspace yet.")).toBeInTheDocument();
    expect(within(card("web_address")).queryByRole("link")).toBeNull();
  });
});

describe("Connectors API shapes", () => {
  it("parses a page and never reads a key from it", () => {
    const page = parsePage({ items: [{ type: "hubspot", label: "HubSpot", state: "connected", needs_setup: null, credentials: [{ key: "token", label: "Token", help: "", example: "" }], settings: [], targets: [], our_fields: [{ key: "name", label: "Name" }], default_mapping: { name: "firstname" }, uses_notes: true, note_value: "@note", setup_steps: [], connection: { id: "00000000-0000-4000-8000-0000000000a1", type: "hubspot", config: {}, mapping: {}, events: ["lead.created"], active: true, secret_version: 1, health: { status: "failing", dead_letters_7d: 2, last_delivered_at: null }, last_test: { at: "2026-11-25T10:00:00Z", ok: false, reason: "tls" } } }], events: [{ event: "lead.created", description: "x" }], available: true });
    expect(page.items[0].connection).toMatchObject({ failing: true, deadLetters7d: 2, lastTest: { ok: false, reason: "tls" } });
    expect(JSON.stringify(page)).not.toMatch(/secret_version|token":"/);
  });
  it("rejects a card with an unknown state and a delivery with an unknown status", () => {
    expect(() => parseCard({ type: "x", label: "X", state: "weird" })).toThrow();
    const spy = vi.spyOn(console, "error").mockImplementation(() => undefined);
    expect(parseDeliveries({ items: [{ id: "11111111-1111-4111-8111-111111111111", event: "e", status: "weird", attempts: 0, created_at: "2026-11-25T10:00:00Z" }], next_before: null }).items).toEqual([]); // a row that is not the contract's shape is left out, never shown
    spy.mockRestore();
  });
  it("maps the API's refusals to closed kinds", () => {
    expect(failOf(new ApiRequestError(409, "needs_setup_by_us", "x")).error).toBe("needs_setup");
    expect(failOf(new ApiRequestError(422, "settings_invalid", "x", "config"))).toEqual({ ok: false, error: "settings", reason: "config" });
    expect(failOf(new ApiRequestError(403, "mfa_required", "x")).error).toBe("mfa");
    expect(failOf(new ApiRequestError(503, "crm_push_unavailable", "x")).error).toBe("unavailable");
    expect(failOf(new ApiRequestError(500, "boom", "x")).error).toBe("other");
  });
});

describe("Connect with Zoho / Salesforce: a card connected by signing in has ONE button and no key form", () => {
  const ls = SAMPLE_PAGE.items.find((c) => c.type === "leadsquared") as Card;
  const oauth = (type: string, label: string, over: Partial<Card> = {}): Card => ({ ...ls, type, label, state: "not_connected", credentials: [], settings: [], setupSteps: [], needsSetup: null, oauthStart: true, oauthVariants: [], connection: null, ...over });
  const page = (...items: Card[]) => ({ ...SAMPLE_PAGE, items });
  const assign = vi.fn();
  let tab = fakeTab();
  const open = (type: string) => fireEvent.click(within(card(type)).getByRole("button", { name: "Open" }));
  const SIGN_IN = "https://accounts.zoho.com/oauth/v2/auth?x=1";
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

  it("reads the API's oauth.start flag", () => {
    const raw = { ...SAMPLE_PAGE.items[2], type: "zoho_crm", label: "Zoho CRM", state: "not_connected", our_fields: [], default_mapping: {}, uses_notes: true, note_value: "@note", setup_steps: [], targets: [], credentials: [], settings: [], script: null, connection: null };
    expect(parseCard({ ...raw, oauth: { start: true } }).oauthStart).toBe(true);
    expect(parseCard({ ...raw, oauth: { start: false } }).oauthStart).toBe(false);
    expect(parseCard(raw).oauthStart).toBe(false);
    expect(parseCard({ ...raw, oauth: "yes" }).oauthStart).toBe(false);
  });
  it("Zoho: one button 'Connect with Zoho' and a plain hint; no key boxes, no 'Save and connect'", () => {
    view(actions(), page(oauth("zoho_crm", "Zoho CRM")));
    open("zoho_crm");
    const panel = card("zoho_crm");
    expect(within(panel).getByRole("button", { name: "Connect with Zoho" })).toBeEnabled();
    expect(within(panel).getByText(/sign in to Zoho and say yes/)).toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: "Save and connect" })).toBeNull();
    expect(panel.querySelector("input")).toBeNull();
    expect(within(panel).getAllByRole("button").map((b) => b.textContent)).toEqual(["Close", "Connect with Zoho"]);
  });
  it("pressing it asks for the sign-in address and sends the browser there", async () => {
    const start = vi.fn(async () => ({ ok: true as const, url: SIGN_IN }));
    view(actions({ start }), page(oauth("zoho_crm", "Zoho CRM")));
    open("zoho_crm");
    fireEvent.click(within(card("zoho_crm")).getByRole("button", { name: "Connect with Zoho" }));
    await waitFor(() => expect(tab.location.href).toBe(SIGN_IN));
    expect(assign).not.toHaveBeenCalled(); // this page stays; it waits for the other tab
    expect(start).toHaveBeenCalledWith("zoho_crm", undefined);
  });
  it("Salesforce has one small tick for a test account, and only where the API names that choice; ticked, the test login is asked for", async () => {
    const start = vi.fn(async () => ({ ok: true as const, url: "https://test.salesforce.com/services/oauth2/authorize?x=1" }));
    view(actions({ start }), page(oauth("zoho_crm", "Zoho CRM"), oauth("salesforce", "Salesforce", { oauthVariants: ["sandbox"] })));
    open("zoho_crm");
    expect(within(card("zoho_crm")).queryByLabelText("This is a test account")).toBeNull();
    open("salesforce");
    fireEvent.click(within(card("salesforce")).getByLabelText("This is a test account"));
    fireEvent.click(within(card("salesforce")).getByRole("button", { name: "Connect with Salesforce" }));
    await waitFor(() => expect(start).toHaveBeenCalledWith("salesforce", "sandbox"));
    await waitFor(() => expect(tab.location.href).not.toBe(""));
  });
  it("without the tick Salesforce asks for the real login", async () => {
    const start = vi.fn(async () => ({ ok: true as const, url: "https://login.salesforce.com/services/oauth2/authorize?x=1" }));
    view(actions({ start }), page(oauth("salesforce", "Salesforce", { oauthVariants: ["sandbox"] })));
    open("salesforce");
    fireEvent.click(within(card("salesforce")).getByRole("button", { name: "Connect with Salesforce" }));
    await waitFor(() => expect(start).toHaveBeenCalledWith("salesforce", undefined));
  });
  it("a refusal says why in one plain sentence and the browser stays here", async () => {
    const start = vi.fn(async () => ({ ok: false as const, error: "mfa" as const }));
    view(actions({ start }), page(oauth("zoho_crm", "Zoho CRM")));
    open("zoho_crm");
    fireEvent.click(within(card("zoho_crm")).getByRole("button", { name: "Connect with Zoho" }));
    expect(await within(card("zoho_crm")).findByRole("alert")).toHaveTextContent("Confirm your sign-in code first, then try again.");
    expect(assign).not.toHaveBeenCalled();
    expect(tab.close).toHaveBeenCalled(); // the blank tab that was opened for the sign-in is closed again
    expect(within(card("zoho_crm")).getByRole("button", { name: "Connect with Zoho" })).toBeEnabled(); // the person may try again
  });
  it("a failure names the step in small print, so a screenshot tells the cause, and writes it to the console (no address)", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    const start = vi.fn(async () => ({ ok: false as const, error: "other" as const, step: "answer_authorize_url_missing" }));
    view(actions({ start }), page(oauth("zoho_crm", "Zoho CRM")));
    open("zoho_crm");
    fireEvent.click(within(card("zoho_crm")).getByRole("button", { name: "Connect with Zoho" }));
    expect(await within(card("zoho_crm")).findByRole("alert")).toHaveTextContent("That did not work. Try again in a minute. (answer_authorize_url_missing)");
    expect(warn).toHaveBeenCalledWith("connect failed at", "answer_authorize_url_missing");
    warn.mockRestore();
  });
  it("a connection that needs a fresh sign-in has the same button, worded again, and still no key form", () => {
    view(actions(), page(oauth("zoho_crm", "Zoho CRM", { connection: { ...(connected as object), failing: true } as never })));
    open("zoho_crm");
    const panel = card("zoho_crm");
    expect(within(panel).getByRole("button", { name: "Connect with Zoho again" })).toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: /Save key|Save and connect/ })).toBeNull();
  });
  it("a card connected by a key keeps its key form (nothing changes for HubSpot)", () => {
    view(actions());
    open("leadsquared");
    expect(within(card("leadsquared")).getByRole("button", { name: "Save and connect" })).toBeInTheDocument();
    expect(within(card("leadsquared")).queryByRole("button", { name: /^Connect with/ })).toBeNull();
  });

  it("HubSpot: ONE button 'Connect with HubSpot' and NO 'My HubSpot is in Europe' tick (owner, 9 Dec 2026: the product is for India; the API still names the choice, so only the control is gone); the key way is kept under 'Use a key instead'", async () => {
    const start = vi.fn(async () => ({ ok: true as const, url: "https://app.hubspot.com/oauth/authorize?x=1" }));
    const hubspot = oauth("hubspot", "HubSpot", { oauthVariants: ["eu"], credentials: [{ key: "token", label: "Private app access token", help: "", example: "" }], setupSteps: ["In HubSpot open Settings."] });
    view(actions({ start }), page(hubspot));
    open("hubspot");
    const panel = card("hubspot");
    const fold = panel.querySelector('[data-part="connector-key-way"]') as HTMLDetailsElement;
    expect(fold).not.toBeNull();
    expect(fold.open).toBe(false);
    expect(within(fold).getByText("Use a key instead")).toBeInTheDocument();
    expect(within(fold).getByLabelText("Private app access token")).toBeInTheDocument(); // the key form is kept exactly as it was
    expect(panel.querySelectorAll('[data-part="connector-oauth"] button')).toHaveLength(1);
    expect(within(panel).queryByLabelText("My HubSpot is in Europe")).toBeNull();
    expect(panel.querySelector('[data-part="connector-oauth"] input[type="checkbox"]')).toBeNull();
    fireEvent.click(within(panel).getByRole("button", { name: "Connect with HubSpot" }));
    await waitFor(() => expect(start).toHaveBeenCalledWith("hubspot", undefined));
    await waitFor(() => expect(tab.location.href).toBe("https://app.hubspot.com/oauth/authorize?x=1"));
  });
  it("HubSpot without the tick asks for the ordinary sign-in; Pipedrive has no tick and no body", async () => {
    const start = vi.fn(async () => ({ ok: true as const, url: "https://oauth.pipedrive.com/oauth/authorize?x=1" }));
    view(actions({ start }), page(oauth("hubspot", "HubSpot", { oauthVariants: ["eu"] }), oauth("pipedrive", "Pipedrive")));
    open("hubspot");
    fireEvent.click(within(card("hubspot")).getByRole("button", { name: "Connect with HubSpot" }));
    await waitFor(() => expect(start).toHaveBeenLastCalledWith("hubspot", undefined));
    open("pipedrive");
    expect(within(card("pipedrive")).queryByRole("checkbox")).toBeNull();
    fireEvent.click(within(card("pipedrive")).getByRole("button", { name: "Connect with Pipedrive" }));
    await waitFor(() => expect(start).toHaveBeenLastCalledWith("pipedrive", undefined));
  });
  it("a card with no oauth key (our app is not registered yet) shows just the key form, as before", () => {
    view(actions());
    open("hubspot");
    const panel = card("hubspot");
    expect(within(panel).queryByRole("button", { name: /^Connect with/ })).toBeNull();
    expect(panel.querySelector('[data-part="connector-key-way"]')).toBeNull();
  });
  it("a connection that has died says 'Needs a look: connect HubSpot again' with the Connect button", () => {
    const failing = { ...(connected as object), failing: true } as never;
    view(actions(), page(oauth("hubspot", "HubSpot", { oauthVariants: ["eu"], state: "connected", connection: failing })));
    open("hubspot");
    const panel = card("hubspot");
    expect(within(panel).getByText("Needs a look: connect HubSpot again.")).toBeInTheDocument();
    expect(within(panel).getByRole("button", { name: "Connect with HubSpot again" })).toBeInTheDocument();
  });

  it("while the sign-in is open in the other tab this page says so calmly, offers Cancel, and keeps the button off", async () => {
    const start = vi.fn(async () => ({ ok: true as const, url: SIGN_IN }));
    view(actions({ start }), page(oauth("zoho_crm", "Zoho CRM")));
    open("zoho_crm");
    const panel = card("zoho_crm");
    fireEvent.click(within(panel).getByRole("button", { name: "Connect with Zoho" }));
    expect(await within(panel).findByText("Waiting for you to finish in the other tab.")).toBeInTheDocument();
    expect(within(panel).getByRole("button", { name: "Connect with Zoho" })).toBeDisabled();
    fireEvent.click(within(panel).getByRole("button", { name: "Cancel" }));
    expect(tab.close).toHaveBeenCalled();
    expect(within(panel).queryByText("Waiting for you to finish in the other tab.")).toBeNull();
    expect(within(panel).getByRole("button", { name: "Connect with Zoho" })).toBeEnabled();
  });
  it("a browser that refuses the new tab gets the old way: this page goes to the provider", async () => {
    vi.spyOn(window, "open").mockImplementation((() => null) as never);
    const start = vi.fn(async () => ({ ok: true as const, url: SIGN_IN }));
    view(actions({ start }), page(oauth("zoho_crm", "Zoho CRM")));
    open("zoho_crm");
    fireEvent.click(within(card("zoho_crm")).getByRole("button", { name: "Connect with Zoho" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith(SIGN_IN));
  });

  it("Salesforce 'My Salesforce address is different' is ONE small Advanced line: the normal sign-in stays the main button; the address goes with the choice my_domain", async () => {
    const start = vi.fn(async () => ({ ok: true as const, url: "https://acme.my.salesforce.com/services/oauth2/authorize?x=1" }));
    view(actions({ start }), page(oauth("salesforce", "Salesforce", { oauthVariants: ["sandbox", "my_domain"] })));
    open("salesforce");
    const panel = card("salesforce");
    const fold = panel.querySelector('[data-part="connector-oauth-advanced"]') as HTMLDetailsElement;
    expect(fold).not.toBeNull();
    expect(fold.open).toBe(false);
    expect(within(fold).getByText("Advanced")).toBeInTheDocument();
    expect(within(panel).getAllByLabelText(/test account/)).toHaveLength(1); // the tick is the test account, never the address choice
    const input = within(fold).getByLabelText("My Salesforce address is different") as HTMLInputElement;
    const go = within(fold).getByRole("button", { name: "Connect with this address" });
    expect(go).toBeDisabled(); // nothing typed
    fireEvent.change(input, { target: { value: "https://acme.my.salesforce.com/lightning/page/home" } });
    fireEvent.click(go);
    await waitFor(() => expect(start).toHaveBeenCalledWith("salesforce", "my_domain", "https://acme.my.salesforce.com/lightning/page/home"));
    await waitFor(() => expect(tab.location.href).toContain("acme.my.salesforce.com"));
  });
  it("the main Salesforce button still asks for the ordinary sign-in (no address), and a card without the choice has no Advanced line", async () => {
    const start = vi.fn(async () => ({ ok: true as const, url: "https://login.salesforce.com/services/oauth2/authorize?x=1" }));
    view(actions({ start }), page(oauth("salesforce", "Salesforce", { oauthVariants: ["sandbox", "my_domain"] }), oauth("hubspot", "HubSpot", { oauthVariants: ["eu"] })));
    open("salesforce");
    fireEvent.click(within(card("salesforce")).getByRole("button", { name: "Connect with Salesforce" }));
    await waitFor(() => expect(start).toHaveBeenCalledWith("salesforce", undefined));
    open("hubspot");
    expect(card("hubspot").querySelector('[data-part="connector-oauth-advanced"]')).toBeNull();
  });
  it("an address Salesforce does not know is said in one plain sentence", async () => {
    const start = vi.fn(async () => ({ ok: false as const, error: "host" as const }));
    view(actions({ start }), page(oauth("salesforce", "Salesforce", { oauthVariants: ["my_domain"] })));
    open("salesforce");
    const fold = card("salesforce").querySelector('[data-part="connector-oauth-advanced"]') as HTMLElement;
    fireEvent.change(within(fold).getByLabelText("My Salesforce address is different"), { target: { value: "example.com" } });
    fireEvent.click(within(fold).getByRole("button", { name: "Connect with this address" }));
    expect(await within(card("salesforce")).findByRole("alert")).toHaveTextContent("Paste the address of your Salesforce, the one that ends in .my.salesforce.com");
  });

});

describe("Also bring new leads from Zoho (the lead pull): collapsed, one switch, always the permission sentence", () => {
  const ls = SAMPLE_PAGE.items.find((c) => c.type === "leadsquared") as Card;
  const zoho = (over: Partial<Card> = {}, pull: unknown = null): Card => ({ ...ls, type: "zoho_crm", label: "Zoho CRM", state: "connected", credentials: [], settings: [], setupSteps: [], needsSetup: null, oauthStart: true, oauthVariants: [], canPull: true, connection: { ...(connected as object), pull } as never, ...over });
  const pageOf = (...items: Card[]) => ({ ...SAMPLE_PAGE, items });
  const openCard = (type: string) => fireEvent.click(within(card(type)).getByRole("button", { name: "Open" }));
  const pullOf = (over: Record<string, unknown> = {}) => ({ on: true, since: "2026-12-05T10:00:00Z", lastAt: "2026-12-05T11:05:00Z", lastError: null, received: 3, lastReceivedAt: "2026-12-05T11:05:00Z", everyMin: 5, fastAllowed: false, readNowAt: null, ...over });
  const pullReady = () => waitFor(() => expect(document.querySelector('[data-part="connector-pull"]')).not.toBeNull());
  const section = () => card("zoho_crm").querySelector('[data-part="connector-pull"]') as HTMLDetailsElement;

  it("reads the pull object of a connection and the can_pull flag of a card", () => {
    const raw = { id: "00000000-0000-4000-8000-0000000000a1", config: {}, mapping: {}, events: ["call.completed"], active: true, health: { status: "ok" }, last_test: null };
    expect(parseConnection(raw).pull).toBeNull();
    expect(parseConnection({ ...raw, pull: { on: true, since: "2026-12-05T10:00:00Z", last_at: "2026-12-05T11:05:00Z", last_error: "auth", received: 4, last_received_at: null } }).pull).toEqual({ on: true, since: "2026-12-05T10:00:00Z", lastAt: "2026-12-05T11:05:00Z", lastError: "auth", received: 4, lastReceivedAt: null, everyMin: 5, fastAllowed: false, readNowAt: null }); // (no interval said = every 5 minutes)
    expect(parseConnection({ ...raw, pull: { on: true, every_min: 15, fast_allowed: true, read_now_at: "2026-12-05T11:06:00Z" } }).pull).toMatchObject({ everyMin: 15, fastAllowed: true, readNowAt: "2026-12-05T11:06:00Z" });
    expect(parseConnection({ ...raw, pull: { on: true, every_min: 7 } }).pull).toMatchObject({ everyMin: 5 }); // only the API's closed values pass
    expect(parseConnection({ ...raw, pull: { on: "yes", last_error: "<b>x</b>" } }).pull).toMatchObject({ on: false, lastError: null });
    const cardRaw = { ...SAMPLE_PAGE.items[2], type: "zoho_crm", label: "Zoho CRM", state: "connected", our_fields: [], default_mapping: {}, uses_notes: true, note_value: "@note", setup_steps: [], targets: [], credentials: [], settings: [], script: null, connection: null };
    expect(parseCard({ ...cardRaw, can_pull: true }).canPull).toBe(true);
    expect(parseCard(cardRaw).canPull).toBe(false);
  });
  it("the switch is ON THE LINE of 'Also bring new leads from Zoho' (no triangle to open first), Off by default, with the permission sentence always there", async () => {
    view(actions(), pageOf(zoho()));
    openCard("zoho_crm");
    await pullReady();
    expect(section().tagName).not.toBe("DETAILS"); // nothing collapsed: the main action is visible
    expect(within(section()).getByText("Also bring new leads from Zoho")).toBeInTheDocument();
    expect(within(section()).getByRole("switch", { name: "Also bring new leads from Zoho" })).toHaveAttribute("aria-checked", "false");
    expect(within(section()).getByText("They arrive without permission to contact. You decide in Leads.")).toBeInTheDocument();
  });
  it("the on/off is the app's own switch (not a tick box), and the 30-day choice is a round tick box that is EMPTY by default and shown only while the switch is off", async () => {
    view(actions(), pageOf(zoho()));
    openCard("zoho_crm");
    await pullReady();
    const sw = within(section()).getByRole("switch", { name: "Also bring new leads from Zoho" });
    expect(sw.tagName).toBe("BUTTON");
    expect(sw).toHaveAttribute("data-part", "status-switch");
    expect(sw).toHaveAttribute("aria-checked", "false");
    const back = within(section()).getByLabelText("Also the last 30 days") as HTMLInputElement;
    expect(back.type).toBe("checkbox");
    expect(back.checked).toBe(false); // never ticked unless the shop ticks it
    expect(within(section()).getAllByRole("checkbox")).toHaveLength(1); // the switch is not a second tick box
    cleanup();
    view(actions(), pageOf(zoho({}, pullOf())));
    openCard("zoho_crm");
    await pullReady();
    expect(within(section()).getByRole("switch")).toHaveAttribute("aria-checked", "true");
    expect(within(section()).queryByLabelText("Also the last 30 days")).toBeNull(); // once it is on there is nothing to tick
  });
  it("a connected card shows its state, the pull switch and the buttons first: 'when to send' and 'which field goes where' are folded (closed) under Advanced, and each mapping row stacks on a phone", async () => {
    view(actions(), pageOf(zoho({}, pullOf())));
    openCard("zoho_crm");
    await pullReady();
    const adv = within(card("zoho_crm")).getByText("Advanced: when to send and which field goes where").closest("details") as HTMLDetailsElement;
    expect(adv.open).toBe(false);
    await waitFor(() => expect(adv.querySelector('[data-part="connector-mapping"]')).not.toBeNull()); // (its own chunk: it arrives a moment after the card)
    expect(section().compareDocumentPosition(adv) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy(); // the switch comes before the fold
    const row = adv.querySelector("tbody tr") as HTMLElement;
    expect(row.className).toContain("block"); // a block (stacked) row below the sm breakpoint
    expect((row.querySelector("select") as HTMLSelectElement).className).toContain("w-full");
  });
  it("how often: a select only while the pull is on, preselected from the API, 5 / 15 / 60 minutes (and 'Every minute' only where it is allowed); changing it sends the interval and NO back-days", async () => {
    const pull = vi.fn(async () => ({ ok: true as const, connection: { ...(zoho({}, pullOf({ everyMin: 15 })).connection as object) } as never }));
    view(actions({ pull }), pageOf(zoho({}, pullOf({ everyMin: 15 }))));
    openCard("zoho_crm");
    await pullReady();
    const select = within(section()).getByLabelText("How often") as HTMLSelectElement;
    expect(select.value).toBe("15");
    expect([...select.options].map((o) => o.textContent)).toEqual(["Every 5 minutes", "Every 15 minutes", "Every hour"]);
    fireEvent.change(select, { target: { value: "60" } });
    await waitFor(() => expect(pull).toHaveBeenCalledWith("zoho_crm", true, undefined, 60));
    cleanup();
    view(actions(), pageOf(zoho({}, pullOf({ fastAllowed: true }))));
    openCard("zoho_crm");
    await pullReady();
    expect([...(within(section()).getByLabelText("How often") as HTMLSelectElement).options].map((o) => o.textContent)).toEqual(["Every minute", "Every 5 minutes", "Every 15 minutes", "Every hour"]);
    cleanup();
    view(actions(), pageOf(zoho({}, pullOf({ on: false }))));
    openCard("zoho_crm");
    await pullReady();
    expect(within(section()).queryByLabelText("How often")).toBeNull(); // nothing to choose while it is off
  });
  it("Read now sits next to the last read: it says 'within a minute'; 'switch it on first' and 'just asked' are plain sentences; a 404 from the API draws nothing", async () => {
    const ok = vi.fn(async () => ({ ok: true as const, connection: { ...(zoho({}, pullOf()).connection as object) } as never }));
    view(actions({ readNow: ok }), pageOf(zoho({}, pullOf())));
    openCard("zoho_crm");
    await pullReady();
    fireEvent.click(within(section()).getByRole("button", { name: "Read now" }));
    expect(await within(section()).findByText("We will read it within a minute.")).toBeInTheDocument();
    expect(ok).toHaveBeenCalledWith("zoho_crm");
    for (const [error, sentence] of [["pull_off", "Switch it on first."], ["read_wait", "Just asked. Try again in a minute."]] as const) {
      cleanup();
      const no = vi.fn(async () => ({ ok: false as const, error }));
      view(actions({ readNow: no as never }), pageOf(zoho({}, pullOf())));
      openCard("zoho_crm");
      await pullReady();
      fireEvent.click(within(section()).getByRole("button", { name: "Read now" }));
      expect(await screen.findByText(sentence)).toBeInTheDocument();
    }
    cleanup();
    const gone = vi.fn(async () => ({ ok: false as const, error: "unavailable" as const }));
    view(actions({ readNow: gone as never }), pageOf(zoho({}, pullOf())));
    openCard("zoho_crm");
    await pullReady();
    fireEvent.click(within(section()).getByRole("button", { name: "Read now" }));
    await waitFor(() => expect(gone).toHaveBeenCalled());
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByText("We will read it within a minute.")).toBeNull();
  });
  it("HubSpot brings in contacts and Pipedrive people, in their own words, with the plain note that only those created after the switch come in", async () => {
    view(actions(), pageOf(zoho({ type: "hubspot", label: "HubSpot" }, pullOf({ on: false }))));
    openCard("hubspot");
    await waitFor(() => expect(card("hubspot").querySelector('[data-part="connector-pull"]')).not.toBeNull());
    const block = card("hubspot").querySelector('[data-part="connector-pull"]') as HTMLElement;
    expect(within(block).getAllByText(/Also bring new contacts from HubSpot/).length).toBeGreaterThan(0);
    expect(within(block).getByText("Only contacts created after you switch it on come in.")).toBeInTheDocument();
    cleanup();
    view(actions(), pageOf(zoho({ type: "pipedrive", label: "Pipedrive" }, pullOf({ on: false }))));
    openCard("pipedrive");
    await waitFor(() => expect(card("pipedrive").querySelector('[data-part="connector-pull"]')).not.toBeNull());
    expect(within(card("pipedrive")).getByText("Only people created after you switch it on come in.")).toBeInTheDocument();
  });
  it("a card that cannot pull, or one that is not connected, has no switch", () => {
    view(actions(), pageOf(zoho({ canPull: false })));
    openCard("zoho_crm");
    expect(section()).toBeNull();
    cleanup();
    view(actions(), pageOf(zoho({ connection: null, state: "not_connected" })));
    openCard("zoho_crm");
    expect(section()).toBeNull();
  });
  it("switching on asks the API (only leads from now on), and the answer's pull object is shown: not read yet, then the last read", async () => {
    const connection = { ...(connected as object), pull: pullOf({ lastAt: null, received: 0, lastReceivedAt: null }) } as never;
    const pull = vi.fn(async () => ({ ok: true as const, connection }));
    view(actions({ pull }), pageOf(zoho()));
    openCard("zoho_crm");
    await pullReady();
    fireEvent.click(within(section()).getByRole("switch"));
    await waitFor(() => expect(pull).toHaveBeenCalledWith("zoho_crm", true, undefined));
    expect(await within(section()).findByText("Not read yet.")).toBeInTheDocument();
    expect(within(section()).getByRole("switch")).toBeChecked();
    expect(within(section()).queryByLabelText("Also the last 30 days")).toBeNull(); // the tick is for switching ON
  });
  it("the small tick 'Also the last 30 days' asks for 30 days back, and only when switching on", async () => {
    const pull = vi.fn(async () => ({ ok: true as const, connection: { ...(connected as object), pull: pullOf() } as never }));
    view(actions({ pull }), pageOf(zoho()));
    openCard("zoho_crm");
    await pullReady();
    fireEvent.click(within(section()).getByLabelText("Also the last 30 days"));
    fireEvent.click(within(section()).getByRole("switch"));
    await waitFor(() => expect(pull).toHaveBeenCalledWith("zoho_crm", true, 30));
    fireEvent.click(await within(section()).findByRole("switch")); // now on: switching off sends no days
    await waitFor(() => expect(pull).toHaveBeenLastCalledWith("zoho_crm", false, undefined));
  });
  it("an 'on' switch says the last read and how many came, or the plain sentence for what went wrong", async () => {
    view(actions(), pageOf(zoho({}, pullOf())));
    openCard("zoho_crm");
    await pullReady();
    expect(within(section()).getByText(/Last read .* · 3 new so far/)).toBeInTheDocument();
    cleanup();
    for (const [word, sentence] of [["auth", "Needs a look: connect Zoho again."], ["rate_limited", "Zoho asked us to wait; we try again soon."], ["server", "Could not read Zoho just now."]] as const) {
      view(actions(), pageOf(zoho({}, pullOf({ lastError: word }))));
      openCard("zoho_crm");
    await pullReady();
      expect(within(section()).getByText(sentence), word).toBeInTheDocument();
      cleanup();
    }
  });
  it("the second step missing is said in plain words and the switch stays as it was", async () => {
    const pull = vi.fn(async () => ({ ok: false as const, error: "mfa" as const }));
    view(actions({ pull }), pageOf(zoho()));
    openCard("zoho_crm");
    await pullReady();
    fireEvent.click(within(section()).getByRole("switch"));
    expect(await within(card("zoho_crm")).findByRole("alert")).toHaveTextContent("Confirm your sign-in code first, then try again.");
    expect(within(section()).getByRole("switch")).not.toBeChecked();
  });
});

describe("Google Sheets, the no-script way (only where the API offers it)", () => {
  const ls = SAMPLE_PAGE.items.find((c) => c.type === "leadsquared") as Card;
  const pageOf = (...items: Card[]) => ({ ...SAMPLE_PAGE, items });
  const openCard = (type: string) => fireEvent.click(within(card(type)).getByRole("button", { name: "Open" }));
  const sheets = (shared: Card["shared"]): Card => ({ ...ls, type: "google_sheets", label: "Google Sheets", state: "not_connected", connection: null, oauthStart: false, canPull: false, script: "// the script", setupSteps: ["Open your Google Sheet, then Extensions, Apps Script."], credentials: [{ key: "script_url", label: "Web app address", help: "", example: "https://script.google.com/macros/s/.../exec" }, { key: "word", label: "Shared word", help: "", example: "" }], settings: [], shared });
  const SHARED = { address: "stack19-sheets@p.iam.gserviceaccount.com", credentials: [{ key: "sheet_link", label: "Your sheet's address", help: "The address in your browser while the sheet is open.", example: "https://docs.google.com/spreadsheets/d/..." }], setupSteps: [] };
  it("with the API's shared way: our address with Copy, one field for the sheet's address, and the script way folded underneath", () => {
    view(actions(), pageOf(sheets(SHARED)));
    openCard("google_sheets");
    return waitFor(() => {
      const box = card("google_sheets").querySelector('[data-part="connector-shared"]') as HTMLElement; // (its own chunk: it arrives a moment after the card)
      expect(box).not.toBeNull();
      expect(within(box).getByText("stack19-sheets@p.iam.gserviceaccount.com")).toBeInTheDocument();
      expect(within(box).getByRole("button", { name: "Copy" })).toBeInTheDocument();
      expect(within(box).getByLabelText("Your sheet's address")).toBeInTheDocument();
      const way = card("google_sheets").querySelector('[data-part="connector-script-way"]') as HTMLDetailsElement;
      expect(way.open).toBe(false);
      expect(within(way).getByText("For a sheet that cannot be shared")).toBeInTheDocument();
    });
  });
  it("saving sends ONLY the sheet's address (no script, no word)", async () => {
    const connect = vi.fn(async () => ({ ok: false as const, error: "other" as const }));
    view(actions({ connect }), pageOf(sheets(SHARED)));
    openCard("google_sheets");
    const input = await screen.findByLabelText("Your sheet's address");
    fireEvent.change(input, { target: { value: "https://docs.google.com/spreadsheets/d/abc123/edit#gid=0" } });
    fireEvent.click(within(card("google_sheets").querySelector('[data-part="connector-shared"]') as HTMLElement).getByRole("button", { name: "Save and connect" }));
    await waitFor(() => expect(connect).toHaveBeenCalledWith("google_sheets", { credentials: { sheet_link: "https://docs.google.com/spreadsheets/d/abc123/edit#gid=0" }, settings: {} }));
  });
  it("without the shared way (our key does not exist yet) nothing of it is drawn: the script way as before", () => {
    view(actions(), pageOf(sheets(null)));
    openCard("google_sheets");
    expect(card("google_sheets").querySelector('[data-part="connector-shared"]')).toBeNull();
    expect(card("google_sheets").querySelector('[data-part="connector-script-way"]')).toBeNull();
    expect(within(card("google_sheets")).getByText("Web app address")).toBeInTheDocument();
  });
  const conn = (config: Record<string, string> = {}) => parseConnection({ id: "00000000-0000-4000-8000-0000000000a1", config, mapping: { name: "Name" }, events: ["lead.created"], active: true, health: { status: "ok" }, last_test: null });
  const connected = (way?: "shared" | "script"): Card => ({ ...sheets(SHARED), state: "connected", connection: conn(way ? { way } : {}) });
  /** what is on show: everything outside a CLOSED fold */
  const onShow = (el: HTMLElement) => {
    const copy = el.cloneNode(true) as HTMLElement;
    for (const d of [...copy.querySelectorAll("details:not([open])")]) for (const child of [...d.children]) if (child.tagName !== "SUMMARY") child.remove();
    return copy.textContent ?? "";
  };
  const noScriptBoxes = (el: HTMLElement) => {
    for (const word of ["Script to paste in your sheet", "Web app address", "Shared word", "A key is saved"]) expect(onShow(el), word).not.toContain(word);
  };
  it("the owner's case (7 Dec): saved by sharing, the connected card shows NO script, web app address or word, and says the sheet is the shared one", async () => {
    const connect = vi.fn(async () => ({ ok: true as const, connection: conn() }));
    view(actions({ connect }), pageOf(sheets(SHARED)));
    openCard("google_sheets");
    fireEvent.change(await screen.findByLabelText("Your sheet's address"), { target: { value: "https://docs.google.com/spreadsheets/d/abc123/edit" } });
    fireEvent.click(within(card("google_sheets").querySelector('[data-part="connector-shared"]') as HTMLElement).getByRole("button", { name: "Save and connect" }));
    expect(await screen.findByText("Results are written into the sheet you shared with us.")).toBeInTheDocument();
    noScriptBoxes(card("google_sheets"));
    expect(card("google_sheets").querySelector('[data-part="connector-script-way"]')).toBeNull();
    expect(card("google_sheets").querySelector('[data-part="connector-change-sheet"]')).not.toBeNull();
    expect(within(card("google_sheets")).getByRole("button", { name: "Test connection" })).toBeInTheDocument();
    expect(card("google_sheets").querySelector('[data-part="connector-advanced"]')).not.toBeNull();
  });
  it("opened again later, while the API does not say which way: still no script boxes on show; the script way and 'Use a different sheet' are closed folds", async () => {
    view(actions(), pageOf(connected()));
    openCard("google_sheets");
    const change = await waitFor(() => {
      const d = card("google_sheets").querySelector('[data-part="connector-change-sheet"]') as HTMLDetailsElement;
      expect(d).not.toBeNull();
      return d;
    });
    expect(change.open).toBe(false);
    expect((card("google_sheets").querySelector('[data-part="connector-script-way"]') as HTMLDetailsElement).open).toBe(false);
    noScriptBoxes(card("google_sheets"));
    expect(screen.queryByText("Results are written into the sheet you shared with us.")).toBeNull(); // not claimed when not known
  });
  it("with the API's config.way: 'shared' says so and has no script fold at all; 'script' keeps the fold", async () => {
    view(actions(), pageOf(connected("shared")));
    openCard("google_sheets");
    expect(await screen.findByText("Results are written into the sheet you shared with us.")).toBeInTheDocument();
    expect(card("google_sheets").querySelector('[data-part="connector-script-way"]')).toBeNull();
    cleanup();
    view(actions(), pageOf(connected("script")));
    openCard("google_sheets");
    await waitFor(() => expect(card("google_sheets").querySelector('[data-part="connector-script-way"]')).not.toBeNull());
    expect(screen.queryByText("Results are written into the sheet you shared with us.")).toBeNull();
  });
  it("a different sheet keeps the fields and 'when to send' the shop had chosen", async () => {
    const connect = vi.fn(async () => ({ ok: true as const, connection: conn() }));
    view(actions({ connect }), pageOf(connected("shared")));
    openCard("google_sheets");
    fireEvent.change(await screen.findByLabelText("Your sheet's address"), { target: { value: "https://docs.google.com/spreadsheets/d/other/edit" } });
    fireEvent.click(screen.getByRole("button", { name: "Save and connect" }));
    await waitFor(() => expect(connect).toHaveBeenCalledWith("google_sheets", { credentials: { sheet_link: "https://docs.google.com/spreadsheets/d/other/edit" }, settings: {}, mapping: { name: "Name" }, events: ["lead.created"] }));
  });
  it("reads the shared block strictly: a real address and a field, or nothing", () => {
    const raw = { ...SAMPLE_PAGE.items[2], type: "google_sheets", label: "Google Sheets", state: "not_connected", our_fields: [], default_mapping: {}, uses_notes: true, note_value: "@note", setup_steps: [], targets: [], credentials: [], settings: [], script: null, connection: null };
    const fields = [{ key: "sheet_link", label: "Your sheet's address" }];
    expect(parseCard({ ...raw, shared: { address: "a@b.iam.gserviceaccount.com", credentials: fields, setup_steps: ["x"] } }).shared).toMatchObject({ address: "a@b.iam.gserviceaccount.com", setupSteps: ["x"] });
    for (const bad of [{ address: "<script>", credentials: fields }, { address: "a@b.com", credentials: [] }, { credentials: fields }, "yes", null]) expect(parseCard({ ...raw, shared: bad }).shared, JSON.stringify(bad)).toBeNull();
    expect(parseCard(raw).shared).toBeNull();
  });
});

describe("Which leads to send (C1's PATCH .../send, 7 Dec 2026)", () => {
  const ls = SAMPLE_PAGE.items.find((c) => c.type === "leadsquared") as Card;
  const withSend = (send: unknown): Card => ({ ...ls, type: "zoho_crm", label: "Zoho CRM", state: "connected", credentials: [], settings: [], setupSteps: [], needsSetup: null, oauthStart: true, oauthVariants: [], canPull: true, connection: { ...(connected as object), pull: null, send } as never });
  const open = (c: Card, a: ConnectorActions) => {
    view(a, { ...SAMPLE_PAGE, items: [c] });
    fireEvent.click(within(card("zoho_crm")).getByRole("button", { name: "Open" }));
    return waitFor(() => expect(document.querySelector('[data-part="connector-send"]')).not.toBeNull()).then(() => document.querySelector('[data-part="connector-send"]') as HTMLElement);
  };
  it("parses the API's answer: a closed word for which, only known source words, and no `send` at all (an older API) means the choice is not drawn", () => {
    const raw = { id: "00000000-0000-4000-8000-0000000000a1", config: {}, mapping: {}, events: ["call.completed"], active: true, health: { status: "ok" }, last_test: null };
    expect(parseConnection({ ...raw, send: { which: "sources", sources: ["website_form", "made_up", "crm_import"] } }).send).toEqual({ which: "sources", sources: ["website_form", "crm_import"] });
    expect(parseConnection({ ...raw, send: { which: "all", sources: [] } }).send).toEqual({ which: "all", sources: [] });
    expect(parseConnection({ ...raw, send: { which: "everything" } }).send).toBeNull();
    expect(parseConnection(raw).send).toBeNull();
  });
  it("is the default 'Send every new lead', with the sources hidden until 'Only leads from these places' is picked; the note says left-out leads show as Skipped", async () => {
    const box = await open(withSend({ which: "all", sources: [] }), actions());
    expect(within(box).getByRole("radio", { name: /Send every new lead/ })).toBeChecked();
    expect(within(box).queryByRole("checkbox")).toBeNull();
    expect(within(box).getByText("Leads that are left out show as “Left out on purpose” in the delivery log.")).toBeInTheDocument();
    expect(within(box).getByRole("button", { name: "Save this choice" })).toBeDisabled(); // nothing changed
    fireEvent.click(within(box).getByRole("radio", { name: /Only leads from these places/ }));
    expect(within(box).getAllByRole("checkbox").length).toBe(15);
    expect(within(box).getByRole("checkbox", { name: "Leads brought in from other tools" })).toBeInTheDocument();
    expect(within(box).getByRole("button", { name: "Save this choice" })).toBeDisabled(); // none picked yet: 1 to 8 are needed
    expect(within(box).getByText("Choose between 1 and 8 places.")).toBeInTheDocument();
  });
  it("saves the picked places with the second factor the action asks for; the saved choice comes back from the API's answer", async () => {
    const send = vi.fn(async () => ({ ok: true as const, connection: { ...(connected as object), pull: null, send: { which: "sources", sources: ["website_form", "walk_in"] } } as never }));
    const box = await open(withSend({ which: "all", sources: [] }), actions({ send }));
    fireEvent.click(within(box).getByRole("radio", { name: /Only leads from these places/ }));
    fireEvent.click(within(box).getByRole("checkbox", { name: "Your website form" }));
    fireEvent.click(within(box).getByRole("checkbox", { name: "Walk-ins" }));
    fireEvent.click(within(box).getByRole("button", { name: "Save this choice" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("zoho_crm", "sources", ["website_form", "walk_in"]));
  });
  it("'only people who had already agreed' sends no places, and explains that a later agreement does not change it; more than 8 places cannot be saved", async () => {
    const send = vi.fn(async () => ({ ok: true as const, connection: { ...(connected as object), pull: null, send: { which: "consented", sources: [] } } as never }));
    const box = await open(withSend({ which: "all", sources: [] }), actions({ send }));
    fireEvent.click(within(box).getByRole("radio", { name: /Only people who had already agreed/ }));
    expect(within(box).getByText(/a later agreement does not change it/)).toBeInTheDocument();
    fireEvent.click(within(box).getByRole("button", { name: "Save this choice" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("zoho_crm", "consented", []));
    cleanup();
    const box2 = await open(withSend({ which: "all", sources: [] }), actions());
    fireEvent.click(within(box2).getByRole("radio", { name: /Only leads from these places/ }));
    for (const c of within(box2).getAllByRole("checkbox").slice(0, 9)) fireEvent.click(c);
    expect(within(box2).getByRole("button", { name: "Save this choice" })).toBeDisabled();
  });
  it("says the saved rule in one line (so it is there after a reload), and 'Saved.' beside the button once the answer is back", async () => {
    const reload = await open(withSend({ which: "sources", sources: ["website_form", "walk_in"] }), actions());
    expect(within(reload).getByText("Now: sending only leads from Your website form, Walk-ins.")).toBeInTheDocument();
    expect(within(reload).queryByText("Saved.")).toBeNull();
    cleanup();
    const send = vi.fn(async () => ({ ok: true as const, connection: { ...(connected as object), pull: null, send: { which: "consented", sources: [] } } as never }));
    const box = await open(withSend({ which: "all", sources: [] }), actions({ send }));
    expect(within(box).getByText("Now: every new lead is sent.")).toBeInTheDocument();
    fireEvent.click(within(box).getByRole("radio", { name: /Only people who had already agreed/ }));
    fireEvent.click(within(box).getByRole("button", { name: "Save this choice" }));
    expect(await within(box).findByText("Saved.")).toBeInTheDocument();
    expect(within(box).getByText("Now: only people who had already agreed are sent.")).toBeInTheDocument();
    fireEvent.click(within(box).getByRole("radio", { name: /Send every new lead/ }));
    expect(within(box).queryByText("Saved.")).toBeNull(); // a new choice is not saved yet
  });
  it("a save that fails says nothing beside the button and leaves it live", async () => {
    const send = vi.fn(async () => ({ ok: false as const, error: "other" as const }));
    const box = await open(withSend({ which: "all", sources: [] }), actions({ send }));
    fireEvent.click(within(box).getByRole("radio", { name: /Only people who had already agreed/ }));
    fireEvent.click(within(box).getByRole("button", { name: "Save this choice" }));
    await waitFor(() => expect(within(box).getByRole("button", { name: "Save this choice" })).toBeEnabled());
    expect(within(box).queryByText("Saved.")).toBeNull();
  });
  it("a card whose answer has no `send` (an older API) draws no such choice", async () => {
    view(actions(), { ...SAMPLE_PAGE, items: [withSend(null)] });
    fireEvent.click(within(card("zoho_crm")).getByRole("button", { name: "Open" }));
    await waitFor(() => expect(document.querySelector('[data-part="connector-mapping"]')).not.toBeNull());
    expect(document.querySelector('[data-part="connector-send"]')).toBeNull();
  });
});
