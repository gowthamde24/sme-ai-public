import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Card } from "@/lib/sources/types";

import type { CardsBody, CardsPost } from "./cards-post";
import { SourceCards } from "./SourceCards";

const base = { detail: null, received7d: 0, receivedTotal: 0, lastReceivedAt: null, problem: null, available: true, state: "off" as const, canTest: false, canDisconnect: false, testLabel: null, costPerLeadPaise: null, costSource: null };
const CARDS: Card[] = [
  { ...base, kind: "meta", status: "not_connected", headline: "Not connected", action: "oauth" },
  { ...base, state: "needs_attention", kind: "indiamart", status: "needs_attention", headline: "Needs attention", action: "paste_key", problem: { message: "IndiaMART key stopped working: paste a new one", fix: "paste_key" } },
  { ...base, kind: "email_forward", status: "not_connected", headline: "Not connected", action: "copy_address" },
  { ...base, state: "connected", kind: "website", status: "connected", headline: "Connected", detail: "12 leads this week", action: "copy_snippet", received7d: 12, receivedTotal: 40, lastReceivedAt: new Date(Date.now() - 3 * 3600_000).toISOString(), canTest: true, canDisconnect: true, testLabel: "Send a test lead to your Leads", costSource: "website_form", costPerLeadPaise: 6000 },
  { ...base, state: "connected", kind: "files", status: "connected", headline: "Ready", action: "upload" },
  { ...base, state: "connected", kind: "whatsapp", status: "connected", headline: "Connected", action: "none" },
  { ...base, kind: "missed_calls", status: "coming_soon", headline: "Coming soon", action: "none", available: false },
];
let calls: CardsBody[];
let reply: (b: CardsBody) => unknown;
const post = (async (b: CardsBody) => {
  calls.push(b);
  return reply(b);
}) as unknown as CardsPost;
const show = (over: Partial<Parameters<typeof SourceCards>[0]> = {}) => render(<SourceCards initial={CARDS} endpoint="/e" base="/app/tenants/T" metaReturn={false} post={post} {...over} />);
const card = (kind: string) => document.querySelector(`[data-card="${kind}"]`) as HTMLElement;

beforeEach(() => {
  calls = [];
  reply = (b) => (b.op === "cards" ? { ok: true, data: CARDS } : { ok: true, data: null });
});
afterEach(cleanup);

describe("the cards in the Connectors side panel (owner, 10 Dec 2026: the IndiaMART card was squeezed to a third of the panel)", () => {
  it("in the panel the grid is one column at every screen width (the 2- and 3-column breakpoints read the screen, not the 560px panel)", () => {
    show({ initial: [CARDS[1]], inPanel: true });
    const grid = document.querySelector('[data-part="source-grid"]') as HTMLElement;
    expect(grid.className).toContain("grid-cols-1");
    expect(grid.className).not.toMatch(/md:grid-cols|xl:grid-cols/);
  });
  it("on the page itself the grid keeps its 2 and 3 columns", () => {
    show();
    expect((document.querySelector('[data-part="source-grid"]') as HTMLElement).className).toMatch(/md:grid-cols-2.*xl:grid-cols-3/);
  });
  it.each([1, 2, 3, 5])("every lead-source card that opens in the panel (IndiaMART, the portals' e-mail address, the website form, Google Ads...) shares that one-column grid: card %i", (i) => {
    show({ initial: [CARDS[i]], inPanel: true });
    const grid = document.querySelector('[data-part="source-grid"]') as HTMLElement;
    expect(grid.querySelectorAll("[data-card]")).toHaveLength(1);
    expect(grid.className).not.toMatch(/md:grid-cols|xl:grid-cols/);
  });
  it("the Save key button fills the card", () => {
    show({ initial: [CARDS[1]], inPanel: true, openCard: "indiamart" });
    expect(screen.getByRole("button", { name: /save key/i }).className).toContain("w-full");
  });
});

describe("the Facebook card behind META_CONNECT_SCREENS (C1's meta-lead-ads contract)", () => {
  const only = (over: Partial<Card>) => [{ ...base, kind: "meta", status: "not_connected", headline: "Not connected", action: "oauth", ...over }] as Card[];
  it("off: it says it is not switched on and has NO button (nothing is behind Facebook's button yet), whatever the API answers", () => {
    show({ initial: only({}), metaConnect: "off", metaResult: "denied" });
    expect(card("meta")).toHaveTextContent("Not switched on yet.");
    expect(within(card("meta")).queryByRole("button")).toBeNull();
    expect(card("meta").querySelector('[data-part="meta-return"]')).toBeNull();
    expect(calls).toHaveLength(0);
  });
  it("off, but already connected: the state stays, with no Connect, page list or disconnect", () => {
    show({ initial: only({ status: "connected", state: "connected", action: "open" }), metaConnect: "off" });
    expect(within(card("meta")).queryByRole("button")).toBeNull();
    expect(calls).toHaveLength(0);
  });
  it("on: each way back from Facebook that did not connect is said in plain words on the card", () => {
    for (const [result, words] of [["denied", "access was not allowed"], ["missing_permission", "nothing was kept"], ["expired", "took too long"], ["error", "could not be connected"]] as const) {
      show({ initial: only({}), metaConnect: "on", metaResult: result });
      expect(card("meta").querySelector('[data-part="meta-return"]')).toHaveTextContent(words);
      cleanup();
    }
  });
  it("on and connected with no Page: says so; Disconnect asks first, saying that received leads stay", async () => {
    reply = (b) => (b.op === "meta_pages" ? { ok: true, data: [] } : b.op === "cards" ? { ok: true, data: only({}) } : { ok: true, data: null });
    show({ initial: only({ status: "connected", state: "connected" }), metaConnect: "on", metaReturn: true });
    await waitFor(() => expect(card("meta").querySelector('[data-part="meta-nopage"]')).toHaveTextContent("No Facebook Page was found"));
    fireEvent.click(within(card("meta")).getByRole("button", { name: "Disconnect" }));
    expect(card("meta")).toHaveTextContent("Leads already received stay.");
    expect(calls.some((c) => c.op === "meta_disconnect")).toBe(false);
    fireEvent.click(within(card("meta")).getByRole("button", { name: "Disconnect" }));
    await waitFor(() => expect(calls.some((c) => c.op === "meta_disconnect")).toBe(true));
  });
});

describe("a Facebook card that must sign in again offers the way there itself (owner's test, 1 Dec 2026)", () => {
  const waiting = [{ ...base, kind: "meta", status: "connected", state: "needs_attention", headline: "Choose your Page", action: "oauth", canDisconnect: true }] as Card[];
  const open = (pages: unknown) => {
    reply = (b) => (b.op === "meta_pages" ? pages : b.op === "meta_connect" ? { ok: true, data: "https://www.facebook.com/dialog/oauth?again=1" } : { ok: true, data: waiting });
    show({ initial: waiting, metaConnect: "on" });
    fireEvent.click(within(card("meta")).getByRole("button", { name: "Change" }));
  };

  it("the sign-in has expired: it says so with 'Continue with Facebook' under it; no disconnect is needed first", async () => {
    const go = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign: go });
    open({ ok: false, error: "meta_signin" });
    expect(await within(card("meta")).findByRole("alert")).toHaveTextContent("The Facebook sign-in has expired. Connect again.");
    expect(card("meta")).not.toHaveTextContent("Choose the Facebook Page");
    fireEvent.click(within(card("meta")).getByRole("button", { name: "Continue with Facebook" }));
    await waitFor(() => expect(go).toHaveBeenCalledWith("https://www.facebook.com/dialog/oauth?again=1"));
    expect(calls.some((c) => c.op === "meta_disconnect")).toBe(false);
    vi.unstubAllGlobals();
  });
  it.each([
    ["the Page list is empty", { ok: true, data: [] }],
    ["the Page list cannot be read", { ok: false, error: "down" }],
  ])("%s: the same button", async (_n, pages) => {
    open(pages);
    expect(await within(card("meta")).findByRole("button", { name: "Continue with Facebook" })).toBeEnabled();
  });
  it.each(["forbidden", "notavailable", "slow"])("not offered where it would be refused again (%s)", async (error) => {
    open({ ok: false, error });
    await within(card("meta")).findByRole("alert");
    expect(within(card("meta")).queryByRole("button", { name: "Continue with Facebook" })).toBeNull();
  });
  it("a card with its Page listed offers no new sign-in, until choosing one says the sign-in ran out", async () => {
    reply = (b) => (b.op === "meta_pages" ? { ok: true, data: [{ id: "p1", name: "Sample Page", selected: false }] } : b.op === "meta_select" ? { ok: false, error: "meta_signin" } : { ok: true, data: waiting });
    show({ initial: waiting, metaConnect: "on" });
    fireEvent.click(within(card("meta")).getByRole("button", { name: "Change" }));
    await within(card("meta")).findByText(/Sample Page/);
    expect(within(card("meta")).queryByRole("button", { name: "Continue with Facebook" })).toBeNull();
    fireEvent.click(within(card("meta")).getByRole("button", { name: /Use this Page|Choose/ }));
    expect(await within(card("meta")).findByRole("button", { name: "Continue with Facebook" })).toBeEnabled();
  });
});

describe("a workspace off the Meta list can give up what it holds (review A2, 1 Dec 2026)", () => {
  const held = (over: Partial<Card>) => [{ ...base, kind: "meta", status: "coming_soon", headline: "Coming soon", action: "none", available: false, canDisconnect: true, ...over }] as Card[];
  it.each([
    ["the card the API sends as unavailable", {}],
    ["a connected card while this workspace has no Facebook screens", { status: "connected" as const, state: "connected" as const, available: true, action: "open" as const }],
  ])("%s: only Disconnect, asked once, and it is sent", async (_n, over) => {
    reply = (b) => (b.op === "cards" ? { ok: true, data: held({ canDisconnect: false }) } : { ok: true, data: null });
    show({ initial: held(over), metaConnect: "off" });
    expect(within(card("meta")).queryByRole("button", { name: /Continue with Facebook|Connect|Change/ })).toBeNull();
    fireEvent.click(within(card("meta")).getByRole("button", { name: "Disconnect" }));
    expect(card("meta")).toHaveTextContent("Leads already received stay.");
    expect(calls.some((c) => c.op === "meta_disconnect")).toBe(false);
    fireEvent.click(within(card("meta")).getByRole("button", { name: "Disconnect" }));
    await waitFor(() => expect(calls.some((c) => c.op === "meta_disconnect")).toBe(true));
  });
  it("nothing held (the API does not say it can be given up): no button at all", () => {
    show({ initial: held({ canDisconnect: false }), metaConnect: "off" });
    expect(within(card("meta")).queryByRole("button")).toBeNull();
  });
});

describe("\"Fetch recent leads\" on the connected Facebook card (meta-lead-ads.md, 1 Dec night)", () => {
  const meta = (over: Partial<Card> = {}) => [{ ...base, kind: "meta", status: "connected", state: "connected", headline: "Connected", action: "open", canDisconnect: true, ...over }] as Card[];
  const press = () => fireEvent.click(within(card("meta")).getByRole("button", { name: "Check for new leads now" }));
  const fetched = () => calls.filter((c) => c.op === "meta_fetch");
  it("is there only on a connected card with the Connect screens on, and asks nothing until pressed", () => {
    for (const over of [{ status: "not_connected", state: "off", action: "oauth" }, { status: "needs_attention", state: "needs_attention" }, { available: false }] as Partial<Card>[]) {
      show({ initial: meta(over), metaConnect: "on" });
      expect(within(card("meta")).queryByRole("button", { name: "Check for new leads now" }), JSON.stringify(over)).toBeNull();
      cleanup();
    }
    show({ initial: meta(), metaConnect: "off" });
    expect(within(card("meta")).queryByRole("button", { name: "Check for new leads now" })).toBeNull();
    cleanup();
    show({ initial: CARDS.filter((c) => c.kind !== "meta"), metaConnect: "on" });
    expect(screen.queryByRole("button", { name: "Check for new leads now" })).toBeNull();
    cleanup();
    show({ initial: meta(), metaConnect: "on" });
    expect(within(card("meta")).getByRole("button", { name: "Check for new leads now" })).toBeTruthy();
    expect(fetched()).toHaveLength(0);
  });
  const OUT = (over: Record<string, unknown> = {}) => ({ queued: 1, pending: 0, stored: 1, skipped: { no_contact: 0, invalid: 0, other: 0 }, summary: "all_stored", reason: null, ...over });
  const answer = (outcome: unknown, extra: Record<string, unknown> = {}) => (reply = (b) => (b.op === "meta_fetch" ? { ok: true, data: { forms: 2, found: 7, added: 3, already: 4, outcome, ...extra } } : b.op === "meta_outcome" ? { ok: true, data: outcome } : { ok: true, data: meta() }));
  const line = () => within(card("meta")).getByRole("status");
  it("ONE status line: 'Added 3 leads.' with a way to see them, never 'N found, M new', and the cards are read again", async () => {
    answer(OUT({ queued: 3, stored: 3 }));
    show({ initial: meta(), metaConnect: "on" });
    press();
    await waitFor(() => expect(line()).toHaveTextContent("Added 3 leads."));
    expect(within(line()).getByRole("link", { name: "See it" })).toHaveAttribute("href", "/app/tenants/T/instant-leads?source=meta_ads");
    expect(within(card("meta")).queryByText(/found, .* new/)).toBeNull();
    expect(within(card("meta")).getAllByRole("status")).toHaveLength(1);
    await waitFor(() => expect(calls.some((c) => c.op === "cards")).toBe(true));
    expect(fetched()).toHaveLength(1);
  });
  it("while the leads are being read it says so, asks again every 2 seconds, and ends on 'Added'", async () => {
    answer(OUT({ queued: 2, pending: 2, stored: 0, summary: "waiting" }));
    show({ initial: meta(), metaConnect: "on" });
    press();
    await waitFor(() => expect(line()).toHaveTextContent("Found 2 new leads. Getting their details…"));
    reply = (b) => (b.op === "meta_outcome" ? { ok: true, data: OUT({ queued: 2, stored: 2 }) } : { ok: true, data: meta() });
    await waitFor(() => expect(line()).toHaveTextContent("Added 2 leads."));
    expect(calls.filter((c) => c.op === "meta_outcome").length).toBeGreaterThanOrEqual(1);
  });
  it("a lead dropped for no phone or e-mail is 'Could not add', with the reason and what to fix; a part-stored press says both", async () => {
    answer(OUT({ queued: 1, stored: 0, skipped: { no_contact: 1, invalid: 0, other: 0 }, summary: "none_stored", reason: "no_contact" }));
    show({ initial: meta(), metaConnect: "on" });
    press();
    await waitFor(() => expect(line()).toHaveTextContent("Could not add 1 lead: the form had no phone number or e-mail."));
    expect(card("meta")).toHaveTextContent("Fix: add a phone number question to your Facebook form.");
    expect(within(card("meta")).queryByRole("link", { name: "See it" })).toBeNull();
    cleanup();
    answer(OUT({ queued: 3, stored: 1, skipped: { no_contact: 0, invalid: 2, other: 0 }, summary: "some_stored", reason: "invalid" }));
    show({ initial: meta(), metaConnect: "on" });
    press();
    await waitFor(() => expect(line()).toHaveTextContent("Added 1. Could not add 2: the phone number or e-mail could not be read."));
    cleanup();
    answer(OUT({ queued: 1, stored: 0, skipped: { no_contact: 0, invalid: 0, other: 1 }, summary: "none_stored", reason: "other" }));
    show({ initial: meta(), metaConnect: "on" });
    press();
    await waitFor(() => expect(line()).toHaveTextContent("Facebook did not give the lead, try again"));
  });
  it("nothing found, and an older API with no outcome, each say only what is known", async () => {
    answer(OUT({ queued: 0, stored: 0, summary: "nothing" }), { already: 4 });
    show({ initial: meta(), metaConnect: "on" });
    press();
    await waitFor(() => expect(line()).toHaveTextContent("No new leads. We already had 4."));
    cleanup();
    answer(null);
    show({ initial: meta(), metaConnect: "on" });
    press();
    await waitFor(() => expect(line()).toHaveTextContent("Asked Facebook for recent leads."));
    expect(card("meta").textContent).not.toMatch(/found, \d+ new|Added/);
  });
  it("leads on their way (the card's pending count) never sit under 'No leads yet'", () => {
    show({ initial: meta({ pendingCount: 2, lastReceivedAt: null }), metaConnect: "on" });
    expect(line()).toHaveTextContent("2 leads on the way.");
    expect(card("meta").textContent).not.toMatch(/No leads yet|No lead yet/);
    cleanup();
    show({ initial: meta({ pendingCount: 1 }), metaConnect: "on" });
    expect(line()).toHaveTextContent("1 lead on the way.");
    cleanup();
    show({ initial: meta({ pendingCount: 0, lastReceivedAt: null }), metaConnect: "on" });
    expect(line()).toHaveTextContent("Connected. No leads yet.");
  });
  it("says each refusal in words that are true here, and claims nothing was found", async () => {
    for (const [error, words] of [
      ["slow", "three times in ten minutes"], ["notconnected", "Facebook is not connected here"], ["meta_permission", "did not give every permission"],
      ["notavailable", "not switched on yet"], ["mfa", "authenticator code"], ["down", "did not work just now"], ["forbidden", "Only the Owner and Admins"],
    ] as const) {
      reply = () => ({ ok: false, error });
      show({ initial: meta(), metaConnect: "on" });
      press();
      expect(await within(card("meta")).findByRole("alert"), error).toHaveTextContent(words);
      expect(card("meta").textContent, error).not.toMatch(/Added|Found \d|found, /); // a refusal claims nothing was found
      expect(card("meta").textContent, error).not.toMatch(/sc\.[a-z]+\./);
      cleanup();
    }
  });
});

describe("Lead source cards: two groups, one status line, the consent rule short (owner-approved picture, 3 Dec)", () => {
  it("connected cards come first under 'Bringing leads in now', the rest under 'Add another place'; each card is built once", () => {
    show();
    const heads = [...document.querySelectorAll("[data-group]")].map((h) => h.textContent);
    expect(heads).toEqual(["Bringing leads in now", "Add another place"]);
    const order = [...document.querySelectorAll("[data-group], [data-card]")].map((n) => (n.getAttribute("data-group") ? `#${n.getAttribute("data-group")}` : n.getAttribute("data-cstate")));
    expect(order.indexOf("#add")).toBeGreaterThan(order.lastIndexOf("connected"));
    expect(document.querySelectorAll('[data-card="website"]')).toHaveLength(1);
  });
  it("every connected card has exactly ONE status line, and the old 'Manage' / 'Test and settings' / 'Fetch recent leads' words are gone", () => {
    show();
    for (const card of document.querySelectorAll('[data-cstate="connected"]')) expect(card.querySelectorAll('[data-part="card-state"]').length, card.getAttribute("data-card") ?? "").toBeLessThanOrEqual(1);
    expect(document.body.textContent).not.toMatch(/Manage|Test and settings|Fetch recent leads|Pull now/);
  });
  it("the consent rule is ONE sentence on a connected card, with 'How to set up the form' for the long explanation; a card not connected shows only the fold", () => {
    show();
    const site = card("website");
    expect(within(site).getByText(/Your form needs a box, never ticked for them/)).toBeTruthy();
    expect(site.querySelector('[data-part="card-howto"] summary')?.textContent).toBe("How to set up the form");
    const meta = card("meta"); // not connected in the sample set
    expect(within(meta).queryByText(/Your ad form needs a tick box that is not ticked/, { selector: "p.m-0" })).toBeNull();
    expect(meta.querySelector('[data-part="card-howto"] summary')?.textContent).toBe("How to set up the form");
  });
});

describe("Lead source cards: one heading, two clearly different Meta cards (owner, 17 Nov)", () => {
  it("keeps the section's own heading for screen readers only: the page's title and sub line are the visible ones", () => {
    show();
    const h = document.querySelector("#cards-h") as HTMLElement;
    expect(h.className).toContain("sr-only");
    expect(screen.queryByText(/One tap or two on each card/)).toBeNull();
  });
  it("tells an owner who pasted the old snippet that it still works and how to get the optional box, only on a website card that is on", () => {
    show();
    expect(within(card("website")).getByText(/It still works\. Paste it again so the box is optional/)).toBeTruthy();
    expect(within(card("meta")).queryByText(/Paste it again/)).toBeNull();
  });
  it("says an ad form must ask for the agreement itself: on the Meta card with the words to use, never on the click-to-WhatsApp card", () => {
    show({ initial: [{ ...base, kind: "meta", status: "not_connected", headline: "Not connected", action: "oauth" }, { ...base, kind: "click_to_whatsapp", status: "not_connected", headline: "Not connected", action: "none" }] as Card[] });
    expect(card("meta").querySelector('[data-part="ad-consent"]')?.textContent).toMatch(/not pre-ticked: “Yes, call me about my enquiry”\. A lead without the tick is shown, not called automatically\. The ticked words must mention calling, for example “may call or WhatsApp me”\./);
    expect(card("click_to_whatsapp").querySelector('[data-part="ad-consent"]')).toBeNull();
  });
  it("names the lead form card and the click-to-WhatsApp card so they cannot be mistaken for each other", () => {
    show({ initial: [{ ...base, kind: "meta", status: "not_connected", headline: "Not connected", action: "oauth" }, { ...base, kind: "click_to_whatsapp", status: "not_connected", headline: "Not connected", action: "none" }] as Card[] });
    expect(within(card("meta")).getByRole("heading", { name: "Facebook and Instagram lead forms" })).toBeTruthy();
    expect(within(card("click_to_whatsapp")).getByRole("heading", { name: "Ads that open WhatsApp (Facebook and Instagram)" })).toBeTruthy();
  });
});

describe("Lead source cards", () => {
  it("shows one card per source with its status, what it does, and the API's own plain sentences", () => {
    show();
    expect(document.querySelectorAll("[data-card]")).toHaveLength(7);
    expect(within(card("website")).queryByText("12 leads this week")).toBeNull(); // said once, in the last-lead line
    expect(within(card("website")).getByText(/12 this week/)).toBeTruthy();
    expect(within(card("indiamart")).getByRole("alert").textContent).toBe("IndiaMART key stopped working: paste a new one");
    expect(within(card("indiamart")).getByRole("button", { name: "Fix it" })).toBeTruthy();
    expect(within(card("missed_calls")).getByText("Not switched on yet. Ask us to switch this on.")).toBeTruthy();
    expect(within(card("files")).getByRole("link", { name: "Add a file or list" }).getAttribute("href")).toBe("/app/tenants/T/import?source=file");
    expect(within(card("whatsapp")).queryByRole("button")).toBeNull();
  });
  it("the Google Sheet card has ONE link 'Link a sheet' to the import page opened on the Google Sheet source; no 'Add a file or list' button, no empty grey panel (owner's test, 2 Dec 2026)", () => {
    const sheets: Card = { ...base, kind: "sheets", status: "not_connected", headline: "Not connected", detail: "Paste the link of a Google Sheet: every new row becomes a lead", action: "upload" };
    show({ initial: [...CARDS, sheets] });
    const c = card("sheets");
    const link = within(c).getByRole("link", { name: "Link a sheet" });
    expect(link.getAttribute("href")).toBe("/app/tenants/T/import?source=sheet");
    expect(within(c).queryByRole("button", { name: "Add a file or list" })).toBeNull();
    expect(within(c).queryByRole("button", { expanded: false })).toBeNull(); // nothing to open: no empty panel
    expect(c.querySelector("[data-panel]")).toBeNull();
  });
  it("a Sheet card with a sheet linked has a prominent 'Sync now' next to 'Manage' when the person may sync; it says it started, waits 30 s, and links to the report", async () => {
    vi.useFakeTimers();
    const sync = vi.fn(async () => ({ ok: true as const, data: { synced: 1 } }));
    const sheets: Card = { ...base, kind: "sheets", state: "connected", status: "connected", headline: "1 sheet linked", action: "upload" };
    show({ initial: [...CARDS, sheets], syncSheets: sync });
    const c = card("sheets");
    expect(within(c).getByRole("link", { name: "Your lists" })).toBeTruthy();
    await act(async () => void fireEvent.click(within(c).getByRole("button", { name: "Check for new leads now" })));
    expect(sync).toHaveBeenCalledTimes(1);
    expect(within(c).getByRole("status")).toHaveTextContent("Sync started. It takes about a minute.");
    expect(within(c).getByRole("link", { name: "See the result" }).getAttribute("href")).toBe("/app/tenants/T/import?source=sheet");
    expect(within(c).getByRole("button", { name: "Check for new leads now" })).toBeDisabled();
    await act(async () => void vi.advanceTimersByTime(30_000));
    expect(within(c).getByRole("button", { name: "Check for new leads now" })).not.toBeDisabled();
    vi.useRealTimers();
  });
  it("Sync now on the card: too soon and failures each say so; no Sync now before a sheet is linked or without the right to sync", async () => {
    const sheetsOff: Card = { ...base, kind: "sheets", status: "not_connected", headline: "Not connected", action: "upload" };
    const sync = vi.fn(async () => ({ ok: false as const, error: "sync_too_soon" }));
    show({ initial: [...CARDS, sheetsOff], syncSheets: sync });
    expect(within(card("sheets")).queryByRole("button", { name: "Check for new leads now" })).toBeNull(); // nothing linked yet
    cleanup();
    const sheets: Card = { ...base, kind: "sheets", state: "connected", status: "connected", headline: "1 sheet linked", action: "upload" };
    show({ initial: [...CARDS, sheets], syncSheets: sync });
    await act(async () => void fireEvent.click(within(card("sheets")).getByRole("button", { name: "Check for new leads now" })));
    expect(within(card("sheets")).getByRole("status")).toHaveTextContent("It was just checked.");
    cleanup();
    show({ initial: [...CARDS, sheets], syncSheets: vi.fn(async () => ({ ok: false as const, error: "down" })) });
    await act(async () => void fireEvent.click(within(card("sheets")).getByRole("button", { name: "Check for new leads now" })));
    expect(within(card("sheets")).getByRole("alert")).toHaveTextContent("We could not start the sync.");
    cleanup();
    show({ initial: [...CARDS, sheets] });
    expect(within(card("sheets")).queryByRole("button", { name: "Check for new leads now" })).toBeNull();
  });
  it("a Sheet card that already has a sheet linked says 'Manage' and goes to the same page", () => {
    const sheets: Card = { ...base, kind: "sheets", state: "connected", status: "connected", headline: "1 sheet linked", action: "upload" };
    show({ initial: [...CARDS, sheets] });
    expect(within(card("sheets")).getByRole("link", { name: "Your lists" }).getAttribute("href")).toBe("/app/tenants/T/import?source=sheet");
  });
  it("every connected card says when its last lead came, and a card with none says so", () => {
    show();
    expect(within(card("website")).getByText("Working · Last lead 3 h ago · 12 this week")).toBeTruthy();
    expect(within(card("whatsapp")).getByText("Connected. No leads yet.")).toBeTruthy();
    expect(within(card("meta")).queryByText(/Last lead/)).toBeNull();
  });
  it("Test: asks the card's own test, shows the API's sentence, reads the cards again; a refusal is in plain words", async () => {
    reply = (b) => (b.op === "test" ? { ok: true, data: { result: "lead_created", message: "A test lead arrived in your Leads.", leadId: null, portal: null } } : { ok: true, data: CARDS });
    show();
    fireEvent.click(within(card("website")).getByRole("button", { name: "Send a test lead to your Leads" }));
    expect(await within(card("website")).findByText("A test lead arrived in your Leads.")).toBeTruthy();
    expect(calls.map((c) => c.op)).toContain("cards");
    reply = (b) => (b.op === "test" ? { ok: false, error: "paused" } : { ok: true, data: CARDS });
    fireEvent.click(within(card("website")).getByRole("button", { name: "Send a test lead to your Leads" }));
    expect(await within(card("website")).findByText("This is paused. Turn it back on, then test.")).toBeTruthy();
  });
  it("What a lead costs: shown in rupees from the paise, saved as paise for the lead tag, and nothing is sent when it is empty or unchanged", async () => {
    show();
    const box = within(card("website")).getByLabelText("What one lead from here costs you (₹)") as HTMLInputElement;
    expect(box.value).toBe("60");
    const save = within(card("website")).getByRole("button", { name: "Save cost" });
    expect(save).toBeDisabled(); // unchanged
    fireEvent.change(box, { target: { value: "72.5" } });
    fireEvent.click(save);
    await waitFor(() => expect(calls).toContainEqual({ op: "cost", source: "website_form", paise: 7250 }));
    expect(await within(card("website")).findByText("Saved.")).toBeTruthy();
    fireEvent.change(box, { target: { value: "" } });
    expect(save).toBeDisabled();
    expect(within(card("meta")).queryByLabelText("What one lead from here costs you (₹)")).toBeNull(); // not connected, no tag
  });
  it("Disconnect asks once, says the leads stay, and only then disconnects", async () => {
    show();
    fireEvent.click(within(card("website")).getByRole("button", { name: "Disconnect" }));
    expect(within(card("website")).getByText(/Leads you already have stay/)).toBeTruthy();
    expect(calls.some((c) => c.op === "disconnect")).toBe(false);
    fireEvent.click(within(card("website")).getByRole("button", { name: "Yes, disconnect" }));
    await waitFor(() => expect(calls).toContainEqual({ op: "disconnect", card: "website" }));
  });
  it("Facebook: one button asks for the secure address and goes there", async () => {
    const go = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign: go });
    reply = (b) => (b.op === "meta_connect" ? { ok: true, data: "https://www.facebook.com/dialog/oauth?x=1" } : { ok: true, data: CARDS });
    show();
    fireEvent.click(within(card("meta")).getByRole("button", { name: "Connect" }));
    fireEvent.click(await screen.findByRole("button", { name: "Continue with Facebook" }));
    await waitFor(() => expect(go).toHaveBeenCalledWith("https://www.facebook.com/dialog/oauth?x=1"));
    vi.unstubAllGlobals();
  });
  it("IndiaMART: the key is a password box, is sent once, the box empties, and only the hint is shown; a refusal is in plain words", async () => {
    reply = (b) => (b.op === "indiamart_key" ? (b.key === "bad-key-1" ? { ok: false, error: "badkey" } : { ok: true, data: { status: "connected", hint: "...a1b2" } }) : { ok: true, data: CARDS });
    show();
    fireEvent.click(within(card("indiamart")).getByRole("button", { name: "Fix it" }));
    const box = screen.getByLabelText("Your IndiaMART CRM key") as HTMLInputElement;
    expect(box.type).toBe("password");
    fireEvent.change(box, { target: { value: "bad-key-1" } });
    fireEvent.click(screen.getByRole("button", { name: "Save key" }));
    await waitFor(() => expect(screen.getByText("That key did not work. Check it and paste it again.")).toBeTruthy());
    fireEvent.change(box, { target: { value: "good-key-123" } });
    fireEvent.click(screen.getByRole("button", { name: "Save key" }));
    expect(await screen.findByText("Connected. Key saved (...a1b2).")).toBeTruthy();
    expect(box.value).toBe("");
    expect(calls.filter((c) => c.op === "cards").length).toBeGreaterThan(0); // the card is read again
  });
  it("forwarded mails: the address and the Gmail steps appear when the card opens, and a new address can be made", async () => {
    reply = (b) => (b.op === "email" ? { ok: true, data: { address: b.rotate ? "new@leads.test" : "old@leads.test", guide: [{ step: 1, text: "Open Gmail" }], portals: [] } } : { ok: true, data: CARDS });
    show();
    fireEvent.click(within(card("email_forward")).getByRole("button", { name: "Get your address" }));
    expect(((await screen.findByLabelText("Your lead e-mail address")) as HTMLInputElement).value).toBe("old@leads.test");
    expect(screen.getByText("Open Gmail")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Make a new address/ }));
    await waitFor(() => expect((screen.getByLabelText("Your lead e-mail address") as HTMLInputElement).value).toBe("new@leads.test"));
  });
  it("website: the snippet and the ready form link", async () => {
    reply = (b) => (b.op === "website" ? { ok: true, data: { snippet: "<script src=x></script>", formLink: "https://f.test/1" } } : { ok: true, data: CARDS });
    show();
    fireEvent.click(within(card("website")).getByRole("button", { name: "Change" }));
    expect(((await screen.findByLabelText("Website snippet")) as HTMLTextAreaElement).value).toBe("<script src=x></script>");
    expect((screen.getByLabelText("Ready form link") as HTMLInputElement).value).toBe("https://f.test/1");
  });
  it("coming back from Facebook opens its card, lists the Pages and chooses one", async () => {
    const connected = CARDS.map((c) => (c.kind === "meta" ? { ...c, status: "connected" as const } : c));
    reply = (b) => (b.op === "meta_pages" ? { ok: true, data: [{ id: "p1", name: "Sri Traders", selected: false }, { id: "p2", name: "Offers", selected: false }] } : { ok: true, data: connected });
    show({ initial: connected, metaReturn: true });
    expect(await screen.findByText("Sri Traders")).toBeTruthy();
    fireEvent.click(screen.getAllByRole("button", { name: "Use this Page" })[0]);
    await waitFor(() => expect(calls).toContainEqual({ op: "meta_select", pageId: "p1" }));
    expect(await screen.findByText(/Sri Traders · in use/)).toBeTruthy();
  });
  it("a paused card has one button that turns it back on, then the cards are read again", async () => {
    const paused = CARDS.map((c) => (c.kind === "website" ? { ...c, status: "needs_attention" as const, problem: { message: "This is paused, so no new leads come in.", fix: "resume" as const } } : c));
    reply = (b) => (b.op === "cards" ? { ok: true, data: CARDS } : { ok: true, data: null });
    show({ initial: paused });
    expect(within(card("website")).getByText("This is paused, so no new leads come in.")).toBeTruthy();
    fireEvent.click(within(card("website")).getByRole("button", { name: "Turn back on" }));
    await waitFor(() => expect(calls).toEqual([{ op: "resume", card: "website" }, { op: "cards" }]));
  });
  it("forwarded mails: the code Gmail sends to confirm forwarding is shown to copy", async () => {
    reply = (b) => (b.op === "email" ? { ok: true, data: { address: "a@leads.test", guide: [], portals: [], confirmation: { code: "987654321", receivedAt: null } } } : { ok: true, data: CARDS });
    show();
    fireEvent.click(within(card("email_forward")).getByRole("button", { name: "Get your address" }));
    expect(((await screen.findByLabelText("Gmail asks for this code to confirm the rule")) as HTMLInputElement).value).toBe("987654321");
  });
  it("WhatsApp not connected: Connect WhatsApp opens the WhatsApp setup (was Open Integrations, walkthrough 16 Dec 2026)", () => {
    show({ initial: CARDS.map((c) => (c.kind === "whatsapp" ? { ...c, status: "not_connected" as const } : c)) });
    expect((within(card("whatsapp")).getByRole("link", { name: "Connect WhatsApp" }) as HTMLAnchorElement).getAttribute("href")).toBe("/app/tenants/T/integrations/whatsapp");
    expect(within(card("meta")).queryByRole("link")).toBeNull();
  });
  it("a card named in the address opens at once (the assistant's Connect my IndiaMART)", () => {
    show({ openCard: "indiamart" });
    expect(document.querySelector('[data-panel="indiamart"]')).not.toBeNull();
    expect(document.querySelector('[data-panel="email_forward"]')).toBeNull();
  });
  it("website off: one button turns it on; on: the snippet, the form link and the address for other tools; a new address asks once", async () => {
    const off = CARDS.map((c) => (c.kind === "website" ? { ...c, state: "off" as const, status: "not_connected" as const, canTest: false, canDisconnect: false } : c));
    reply = (b) => (b.op === "website" ? { ok: true, data: { snippet: "<form></form>", formLink: "https://x/f", webhookUrl: "https://x/hook" } } : { ok: true, data: off });
    const { unmount } = show({ initial: off });
    fireEvent.click(within(card("website")).getByRole("button", { name: "Get the snippet" }));
    fireEvent.click(await screen.findByRole("button", { name: "Turn on the website form" }));
    await waitFor(() => expect(calls).toContainEqual({ op: "connect", card: "website" }));
    expect(calls.some((c) => c.op === "website")).toBe(false); // nothing to read before it is on
    unmount();
    show();
    fireEvent.click(within(card("website")).getByRole("button", { name: "Change" }));
    expect(await screen.findByLabelText("Address for other tools (Zapier, Make, a form builder)")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Make a new address" }));
    expect(screen.getByText(/The old address stops working at once/)).toBeTruthy();
    expect(calls.some((c) => c.op === "rotate")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Yes, make a new one" }));
    await waitFor(() => expect(calls).toContainEqual({ op: "rotate", card: "website" }));
    expect(await screen.findByText("New address made. Copy it again.")).toBeTruthy();
  });
  it("missed calls: off -> one button makes the address, shown ONCE with Copy and the steps; the address is gone once dismissed; a new one asks first", async () => {
    const mc = (state: "off" | "connected") => CARDS.map((c) => (c.kind === "missed_calls" ? { ...c, available: true, state, status: state === "off" ? ("not_connected" as const) : ("connected" as const), canTest: state === "connected", canDisconnect: state === "connected", costSource: "missed_calls" } : c));
    const info = { fields: [{ label: "Address for Missed calls", value: "https://api.example/v1/lead-intake/SECRET" }], steps: ["Open your phone company's settings.", "Paste this address there."] };
    reply = (b) => (b.op === "connect" || b.op === "rotate" ? { ok: true, data: info } : { ok: true, data: mc("connected") });
    const { unmount } = show({ initial: mc("off") });
    fireEvent.click(within(card("missed_calls")).getByRole("button", { name: "Turn on" }));
    expect(await screen.findByLabelText("Address for Missed calls")).toHaveValue("https://api.example/v1/lead-intake/SECRET");
    expect(screen.getByText("Paste this address there.")).toBeTruthy();
    expect(screen.getByText(/shown only now/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "I have copied it" }));
    expect(screen.queryByLabelText("Address for Missed calls")).toBeNull(); // not kept anywhere
    unmount();
    show({ initial: mc("connected") });
    fireEvent.click(within(card("missed_calls")).getByRole("button", { name: "Make a new address" }));
    expect(calls.some((c) => c.op === "rotate")).toBe(false); // asks first
    fireEvent.click(screen.getByRole("button", { name: "Yes, make a new one" }));
    expect(await screen.findByLabelText("Address for Missed calls")).toBeTruthy();
    expect(calls).toContainEqual({ op: "rotate", card: "missed_calls" });
  });
  it("IndiaMART check: says in this app's words that the key is accepted, is rate limited, or was refused", async () => {
    const im = CARDS.map((c) => (c.kind === "indiamart" ? { ...c, state: "connected" as const, status: "connected" as const, problem: null, canTest: true, canDisconnect: true, testLabel: "Check my IndiaMART key" } : c));
    const answer = (result: string) => (reply = (b) => (b.op === "test" ? { ok: true, data: { result, message: "", leadId: null, portal: null } } : { ok: true, data: im }));
    show({ initial: im });
    const go = () => fireEvent.click(within(card("indiamart")).getByRole("button", { name: "Check my IndiaMART key" }));
    answer("key_valid");
    go();
    expect(await within(card("indiamart")).findByText("IndiaMART accepted your key. Nothing was added to your Leads.")).toBeTruthy();
    answer("rate_limited");
    go();
    expect(await within(card("indiamart")).findByText(/only once in a few minutes/)).toBeTruthy();
    answer("key_rejected");
    go();
    expect(await within(card("indiamart")).findByText("That key did not work. Check it and paste it again.")).toBeTruthy();
  });
  it("e-mail parser: the address is shown ONCE; the test says which portal the parser read", async () => {
    const mail = (state: "off" | "connected") => CARDS.map((c) => (c.kind === "email_forward" ? { ...c, state, status: state === "off" ? ("not_connected" as const) : ("connected" as const), canTest: state === "connected", canDisconnect: state === "connected", testLabel: "Send a test e-mail lead", costSource: "email_forward" } : c));
    const info = { fields: [{ label: "Forward portal e-mails to", value: "leads+SECRET@in.example" }], steps: ["Open the portal's e-mail settings.", "Forward lead e-mails here."] };
    reply = (b) => (b.op === "connect" ? { ok: true, data: info } : { ok: true, data: mail("connected") });
    const { unmount } = show({ initial: mail("off") });
    fireEvent.click(within(card("email_forward")).getByRole("button", { name: "Turn on" }));
    expect(await screen.findByLabelText("Forward portal e-mails to")).toHaveValue("leads+SECRET@in.example");
    expect(screen.getByText(/shown only now/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "I have copied it" }));
    expect(screen.queryByLabelText("Forward portal e-mails to")).toBeNull();
    expect(calls.some((c) => c.op === "email")).toBe(false); // the address is not read back any time
    unmount();
    reply = (b) => (b.op === "test" ? { ok: true, data: { result: "lead_created", message: "", leadId: "L1", portal: "JustDial" } } : { ok: true, data: mail("connected") });
    show({ initial: mail("connected") });
    fireEvent.click(within(card("email_forward")).getByRole("button", { name: "Send a test e-mail lead" }));
    expect(await within(card("email_forward")).findByText("The test e-mail was read as a JustDial lead. A test lead is in your Leads.")).toBeTruthy();
  });
  it("IndiaMART Pull now: only when connected; says what came; a slow down is in plain words", async () => {
    const im = CARDS.map((c) => (c.kind === "indiamart" ? { ...c, state: "connected" as const, status: "connected" as const, problem: null, canTest: true, canDisconnect: true, testLabel: "Check my IndiaMART key" } : c));
    show();
    expect(within(card("indiamart")).queryByRole("button", { name: "Check for new leads now" })).toBeNull(); // needs attention: no pull
    cleanup();
    reply = (b) => (b.op === "pull" ? { ok: true, data: { fetched: 5, created: 3, merged: 1, invalid: 0, existing: 1, window_start: "a", window_end: "b" } } : { ok: true, data: im });
    show({ initial: im });
    fireEvent.click(within(card("indiamart")).getByRole("button", { name: "Check for new leads now" }));
    expect(await within(card("indiamart")).findByText("Fetched 5: 3 new, 1 merged, 0 invalid, 1 already had.")).toBeTruthy();
    expect(calls.map((c) => c.op)).toContain("pull");
    reply = (b) => (b.op === "pull" ? { ok: false, error: "slow" } : { ok: true, data: im });
    fireEvent.click(within(card("indiamart")).getByRole("button", { name: "Check for new leads now" }));
    expect(await within(card("indiamart")).findByText("IndiaMART lets you pull only once in a few minutes. Try again soon.")).toBeTruthy();
  });
  it("ads that open WhatsApp: off points to the WhatsApp setup (nothing to test or disconnect); on shows the count and the cost box only", () => {
    const ad = (state: "off" | "connected") => CARDS.map((c) => (c.kind === "whatsapp" ? { ...c, kind: "click_to_whatsapp" as const, state, status: state === "off" ? ("not_connected" as const) : ("connected" as const), detail: state === "off" ? "Connect WhatsApp first: ads can only open a chat there." : null, received7d: 4, lastReceivedAt: new Date(Date.now() - 3600_000).toISOString(), costSource: "click_to_whatsapp" } : c));
    const { unmount } = show({ initial: ad("off") });
    expect(within(card("click_to_whatsapp")).getByText(/Connect WhatsApp first/)).toBeTruthy();
    expect(within(card("click_to_whatsapp")).getByRole("link", { name: "Connect WhatsApp" })).toHaveAttribute("href", "/app/tenants/T/integrations/whatsapp");
    unmount();
    show({ initial: ad("connected") });
    expect(within(card("click_to_whatsapp")).getByText(/Last lead 1 h ago · 4 this week/)).toBeTruthy();
    expect(within(card("click_to_whatsapp")).queryByRole("button", { name: /Disconnect|test/i })).toBeNull();
    expect(within(card("click_to_whatsapp")).getByLabelText("What one lead from here costs you (₹)")).toBeTruthy();
  });
});

describe("the card words as codes (C1 #832)", () => {
  it("shows its own words for a code it knows, with the number, and the English for one it does not", async () => {
    const { refText, readCodes } = await import("@/lib/sources/codes");
    const words = { "scc.test.website": "మీ Leads కి test లీడ్ పంపండి", "scc.detail.leads_this_week": "ఈ వారం {n} లీడ్స్" };
    const codes = readCodes({ test_label: { code: "test.website", params: {} }, detail: { code: "detail.leads_this_week", params: { n: 3 } }, problem_message: { code: "problem.brand_new", params: {} } });
    expect(refText(words, codes.testLabel, "Send a test lead to your Leads")).toBe("మీ Leads కి test లీడ్ పంపండి");
    expect(refText(words, codes.detail, "3 leads this week")).toBe("ఈ వారం 3 లీడ్స్");
    expect(refText(words, codes.problemMessage, "Some new sentence")).toBe("Some new sentence"); // an unknown code: the API's English
    expect(refText(words, null, "No code")).toBe("No code");
    expect(readCodes(undefined)).toEqual({ detail: null, problemMessage: null, testLabel: null });
    expect(readCodes({ detail: { code: "Bad Code!", params: {} } }).detail).toBeNull();
  });
});

describe("portals without a connector (the e-mail card)", () => {
  const PORTALS = [
    { id: "justdial", name: "JustDial", askText: "Please switch on lead delivery to (your lead e-mail address from the Lead sources page). Thank you." },
    { id: "sulekha", name: "Sulekha", askText: "Sulekha team: send my leads to (your lead e-mail address from the Lead sources page)." },
  ];
  const connected = CARDS.map((c) => (c.kind === "email_forward" ? { ...c, state: "connected" as const, status: "connected" as const, canTest: true, canDisconnect: true, testLabel: "Send a test e-mail lead", costSource: "email_forward" } : c));
  it("each portal says it is set up by its account manager and has a Copy message button; the shop's own address is written in only while this page holds it", async () => {
    const copied: string[] = [];
    Object.defineProperty(navigator, "clipboard", { value: { writeText: async (x: string) => void copied.push(x) }, configurable: true });
    const info = { fields: [{ label: "Forward portal e-mails to", value: "leads+SECRET@in.example" }], steps: ["Open the portal's e-mail settings."] };
    reply = (b) => (b.op === "portals" ? { ok: true, data: PORTALS } : b.op === "rotate" ? { ok: true, data: info } : { ok: true, data: connected });
    show({ initial: connected });
    const row = await screen.findByText("JustDial");
    expect(row).toBeTruthy();
    expect(screen.getAllByText("Available through your portal account manager")).toHaveLength(2);
    expect(screen.getByText(/shown once|not on screen now/i)).toBeTruthy(); // no address is held yet: the API's pointer stays in the message
    fireEvent.click(screen.getByRole("button", { name: "Copy message: JustDial" }));
    await waitFor(() => expect(copied[0]).toContain("(your lead e-mail address from the Lead sources page)"));
    fireEvent.click(within(card("email_forward")).getByRole("button", { name: "Make a new address" }));
    fireEvent.click(await screen.findByRole("button", { name: "Yes, make a new one" }));
    await screen.findByLabelText("Forward portal e-mails to");
    fireEvent.click(screen.getByRole("button", { name: "Copy message: Sulekha" }));
    await waitFor(() => expect(copied[1]).toBe("Sulekha team: send my leads to leads+SECRET@in.example."));
  });
  it("draws nothing when the list cannot be read, and not for a card that is not the e-mail card", async () => {
    reply = (b) => (b.op === "portals" ? { ok: false, error: "down" } : { ok: true, data: connected });
    show({ initial: connected });
    await waitFor(() => expect(calls.some((c) => c.op === "portals")).toBe(true));
    expect(screen.queryByText("Available through your portal account manager")).toBeNull();
  });
});
