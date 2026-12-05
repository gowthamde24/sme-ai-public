import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: vi.fn() }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));

import type { CalReply } from "@/app/app/tenants/[tenantId]/integrations/google-calendar/actions";
import { appDict } from "@/i18n/app";
import { googleUrl, parseCalendarStatus } from "@/lib/api/google-calendar";
import { SAMPLE_CALENDAR } from "@/lib/google-calendar-sample";

import { GoogleCalendar, type CalendarActions } from "./GoogleCalendar";

const W = appDict("en") as Record<string, string>;
afterEach(() => {
  cleanup();
  refresh.mockReset();
  vi.unstubAllGlobals();
});
const ok = (over: Partial<typeof SAMPLE_CALENDAR> = {}): CalReply => ({ ok: true, status: { ...SAMPLE_CALENDAR, ...over } });
const actions = (over: Partial<CalendarActions> = {}): CalendarActions => ({ connect: vi.fn(async () => ({ ok: true, status: null, url: "https://accounts.google.com/o/oauth2/v2/auth?client_id=x" }) as CalReply), save: vi.fn(async () => ok()), sync: vi.fn(async () => ok()), disconnect: vi.fn(async () => ok({ connected: false, status: "not_connected" })), ...over });
const view = (o: { status?: typeof SAMPLE_CALENDAR; result?: Parameters<typeof GoogleCalendar>[0]["result"]; owner?: boolean; a?: CalendarActions | undefined } = {}) =>
  render(<GoogleCalendar words={W} status={o.status ?? SAMPLE_CALENDAR} result={o.result ?? null} isOwner={o.owner ?? true} actions={"a" in o ? o.a : actions()} lang="en" />);

describe("the calendar's answer (C1's google-calendar.md)", () => {
  const raw = { configured: true, connected: true, status: "connected", google_email: "o@example.com", calendar_id: "primary", write_events: true, block_busy: false, last_synced_at: "2026-12-01T10:00:00+00:00", last_error_code: "unavailable" };
  it("reads the status field by field; an unknown error word is left out; an address that is not one is dropped", () => {
    expect(parseCalendarStatus(raw)).toMatchObject({ configured: true, status: "connected", googleEmail: "o@example.com", writeEvents: true, blockBusy: false, lastError: "unavailable" });
    expect(parseCalendarStatus({ ...raw, last_error_code: "boom", google_email: "not an address" })).toMatchObject({ lastError: null, googleEmail: null });
    expect(() => parseCalendarStatus({ ...raw, status: "great" })).toThrow();
  });
  it("only Google's own sign-in address is ever followed", () => {
    expect(googleUrl("https://accounts.google.com/o/oauth2/v2/auth?client_id=x&state=y")).toBeTruthy();
    for (const bad of ["http://accounts.google.com/x", "https://accounts.google.com.evil.test/x", "https://evil.test/https://accounts.google.com/", "javascript:alert(1)", null, 5]) expect(googleUrl(bad), String(bad)).toBeNull();
  });
});

describe("the Google Calendar page", () => {
  it("connected: the email, the last-synced line, the two switches with their plain help, and what Disconnect keeps", () => {
    view();
    expect(screen.getByText("sample.owner@example.com")).toHaveAttribute("dir", "ltr");
    expect(screen.getByText(/^Last synced /)).toBeInTheDocument();
    expect(screen.getByLabelText(/Put our appointments in my calendar/)).toBeChecked();
    expect(screen.getByLabelText(/Do not offer times I am busy/)).not.toBeChecked();
    expect(screen.getByText(/No phone number or e-mail goes in\./)).toBeInTheDocument();
    expect(document.querySelector('[data-part="gcal-remove"]')).toHaveTextContent("Events already in your calendar stay there.");
  });
  it("a switch saves both values at once; Sync now asks the worker; a refusal is a closed sentence", async () => {
    const a = actions({ sync: vi.fn(async () => ({ ok: false, error: "needs_reconnect" }) as CalReply) });
    view({ a });
    await act(async () => fireEvent.click(screen.getByLabelText(/Do not offer times I am busy/)));
    expect(a.save).toHaveBeenCalledWith({ writeEvents: true, blockBusy: true });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Sync now" })));
    expect(await screen.findByRole("alert")).toHaveTextContent("Google no longer accepts the permission. Press Connect again.");
  });
  it("(a browser that refuses the new tab) Connect goes to Google's own address only, as one full-page navigation", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign });
    const a = actions();
    view({ status: { ...SAMPLE_CALENDAR, connected: false, status: "not_connected" }, a });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Connect Google Calendar" })));
    expect(assign).toHaveBeenCalledWith("https://accounts.google.com/o/oauth2/v2/auth?client_id=x");
    cleanup();
    const bad = actions({ connect: vi.fn(async () => ({ ok: true, status: null, url: "https://evil.test/" }) as CalReply) });
    view({ status: { ...SAMPLE_CALENDAR, connected: false, status: "not_connected" }, a: bad });
    assign.mockClear();
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Connect Google Calendar" })));
    expect(assign).not.toHaveBeenCalled();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });
  it("Connect opens Google in a NEW tab (opened inside the click), only at Google's own address; this page waits calmly and Cancel closes the tab", async () => {
    const tab = { closed: false, opener: {} as unknown, document: { title: "", body: { textContent: "" } }, location: { href: "" }, close: vi.fn(() => void (tab.closed = true)) };
    vi.spyOn(window, "open").mockImplementation((() => tab) as never);
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign });
    view({ status: { ...SAMPLE_CALENDAR, connected: false, status: "not_connected" }, a: actions() });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Connect Google Calendar" })));
    expect(tab.location.href).toBe("https://accounts.google.com/o/oauth2/v2/auth?client_id=x");
    expect(tab.opener).toBeNull();
    expect(assign).not.toHaveBeenCalled();
    expect(screen.getByText("Waiting for you to finish in the other tab.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Connect Google Calendar" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(tab.close).toHaveBeenCalled();
    expect(screen.queryByText("Waiting for you to finish in the other tab.")).toBeNull();
    cleanup();
    tab.closed = false;
    tab.location.href = "";
    const bad = actions({ connect: vi.fn(async () => ({ ok: true, status: null, url: "https://evil.test/" }) as CalReply) });
    view({ status: { ...SAMPLE_CALENDAR, connected: false, status: "not_connected" }, a: bad });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Connect Google Calendar" })));
    expect(tab.location.href).toBe(""); // never sent anywhere else
    expect(tab.close).toHaveBeenCalledTimes(2); // the blank tab is closed again
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    vi.restoreAllMocks();
  });
  it("the tab that gets the person back from Google tells the waiting tab, and only when that tab answers says it can be closed and where the first tab is", async () => {
    class Channel {
      static all: Channel[] = [];
      onmessage: ((e: MessageEvent) => void) | null = null;
      constructor(readonly name: string) {
        Channel.all.push(this);
      }
      postMessage(m: unknown) {
        for (const c of Channel.all) if (c !== this) c.onmessage?.({ data: m } as MessageEvent);
      }
      close() {
        Channel.all = Channel.all.filter((c) => c !== this);
      }
    }
    vi.stubGlobal("BroadcastChannel", Channel);
    const waiter = new Channel("connect-signin");
    const heard: unknown[] = [];
    waiter.onmessage = (e) => {
      heard.push(e.data);
      const m = e.data as { type: string; tool: string };
      if (m.type === "connected" || m.type === "failed") waiter.postMessage({ type: "ack", tool: m.tool });
    };
    view({ status: SAMPLE_CALENDAR, result: "connected" });
    expect(await screen.findByText(/You can close this tab\./)).toBeInTheDocument();
    expect(screen.getByText(/Go back to the first tab/)).toBeInTheDocument();
    expect(heard[0]).toEqual({ type: "connected", tool: "google_calendar" });
    cleanup();
    waiter.close();
    view({ status: SAMPLE_CALENDAR, result: "connected" }); // nobody waiting: an ordinary tab adds nothing
    await act(async () => void (await new Promise((r) => setTimeout(r, 1700))));
    expect(screen.queryByText(/You can close this tab\./)).toBeNull();
    vi.unstubAllGlobals();
  });
  it("needs_reconnect says Connect again; not configured says nothing can be connected yet; the return says how it went", () => {
    view({ status: { ...SAMPLE_CALENDAR, status: "needs_reconnect" }, result: "missing_scope" });
    expect(screen.getByRole("button", { name: "Connect again" })).toBeInTheDocument();
    expect(screen.getByText("Both permissions are needed to sync appointments.")).toBeInTheDocument();
    cleanup();
    view({ status: { ...SAMPLE_CALENDAR, configured: false, connected: false, status: "not_connected" } });
    expect(screen.getByText(/not switched on for this system yet/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Connect/ })).toBeNull();
  });
  it("disconnect asks once; an admin may press Sync now and nothing else; the mock changes nothing", async () => {
    const a = actions();
    view({ a });
    fireEvent.click(screen.getByRole("button", { name: "Disconnect" }));
    expect(a.disconnect).not.toHaveBeenCalled();
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Yes, disconnect" })));
    expect(a.disconnect).toHaveBeenCalled();
    cleanup();
    const b = actions();
    view({ owner: false, a: b });
    expect(screen.queryByRole("button", { name: "Disconnect" })).toBeNull();
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Sync now" })));
    expect(b.sync).toHaveBeenCalled();
    cleanup();
    view({ a: undefined });
    expect(screen.getByRole("button", { name: "Connect a different Google account" })).toBeDisabled();
    expect(within(document.body).getByLabelText(/Put our appointments in my calendar/).closest("fieldset")).toBeDisabled();
  });
});
