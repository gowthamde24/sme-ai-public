import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";

import { ConnectDone } from "./ConnectDone";

afterEach(() => {
  cleanup();
  window.sessionStorage.clear();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => /^(crm\.oauth|crm\.fail|gcal\.res|cd)\./.test(k)));
const T = "abc123DEF456";
const APP = "/app/tenants/T/lead-sources?tool=zoho_crm";

/** A stand-in for BroadcastChannel in which every instance hears every other instance of the same name. */
class Channel {
  static all: Channel[] = [];
  static said: unknown[] = [];
  onmessage: ((e: MessageEvent) => void) | null = null;
  constructor(readonly name: string) {
    Channel.all.push(this);
  }
  postMessage(m: unknown) {
    Channel.said.push(m);
    for (const c of Channel.all) if (c !== this) c.onmessage?.({ data: m } as MessageEvent);
  }
  close() {
    Channel.all = Channel.all.filter((c) => c !== this);
  }
}
/** The waiting tab: it answers any result with 'I am here'. */
const waitingTab = () => {
  const other = new Channel("connect-signin");
  other.onmessage = (e) => {
    const m = e.data as { type: string; tool: string };
    if (m.type === "connected" || m.type === "failed") other.postMessage({ type: "ack", tool: m.tool });
  };
};
const draw = (over: Partial<Parameters<typeof ConnectDone>[0]> = {}) =>
  render(<ConnectDone words={words} brand="Stack19" tool="Zoho" connector="zoho_crm" ticket={T} initial={{ kind: "saving" }} finish={vi.fn(async () => ({ ok: true as const, connection: {} as never }))} appHref={APP} retryHref={APP} failWord="invalid" {...over} />);
beforeEach(() => {
  Channel.all = [];
  Channel.said = [];
  vi.stubGlobal("BroadcastChannel", Channel);
  vi.spyOn(window.history, "replaceState").mockImplementation(() => {});
});

describe("the small page a sign-in lands on (no app frame)", () => {
  it("is ONE centred card: the mark, the breathing logo (no spinner) and 'Connecting Zoho…' while the ticket is saved; no menu, no header, no other card", async () => {
    let done!: (r: { ok: true; connection: never }) => void;
    draw({ finish: vi.fn(() => new Promise((resolve) => (done = resolve as never))) as never });
    expect(screen.getByRole("status")).toHaveTextContent("Connecting Zoho…");
    expect(document.querySelector('[data-part="logo-loading"] svg[data-mark]')).not.toBeNull();
    expect(document.querySelector('[data-part="spinner"]')).toBeNull();
    expect(document.querySelectorAll("main")).toHaveLength(1);
    expect(document.querySelector("nav, aside, header, [data-frame]")).toBeNull();
    expect(screen.getByText("Stack19")).toBeInTheDocument(); // the mark and the name
    done({ ok: true, connection: {} as never });
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Zoho is connected."));
    expect(document.querySelector('[data-part="tick"]')).not.toBeNull();
  });
  it("saves the ticket ONCE, tells the waiting tab only 'connected' (never the ticket), and cleans the address", async () => {
    const finish = vi.fn(async () => ({ ok: true as const, connection: {} as never }));
    draw({ finish });
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Zoho is connected."));
    expect(finish).toHaveBeenCalledTimes(1);
    expect(finish).toHaveBeenCalledWith("zoho_crm", T);
    expect(Channel.said[0]).toEqual({ type: "connected", tool: "zoho_crm" });
    expect(JSON.stringify(Channel.said)).not.toContain(T);
    expect(window.history.replaceState).toHaveBeenCalledWith(null, "", APP);
  });
  it("once the waiting tab has answered: 'You can close this tab.' and where the first tab is, and the tab closes itself", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    waitingTab();
    const close = vi.spyOn(window, "close").mockImplementation(() => {});
    draw();
    await waitFor(() => expect(screen.getByText("You can close this tab.")).toBeInTheDocument());
    expect(screen.getByText("Go back to the first tab: it shows Connected.")).toBeInTheDocument();
    expect(screen.queryByRole("link")).toBeNull();
    await vi.advanceTimersByTimeAsync(700);
    expect(close).toHaveBeenCalled();
  });
  it("with nobody waiting (a same-tab visit) it says it is connected and offers a plain 'Open Stack19' button; it never closes", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const close = vi.spyOn(window, "close").mockImplementation(() => {});
    draw();
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Zoho is connected."));
    await vi.advanceTimersByTimeAsync(2000);
    const open = await screen.findByRole("link", { name: "Open Stack19" });
    expect(open).toHaveAttribute("href", APP);
    expect(screen.queryByText("You can close this tab.")).toBeNull();
    expect(close).not.toHaveBeenCalled();
  });
  it("a failure is one plain sentence and ONE button 'Try again'; the waiting tab is told one closed word", async () => {
    const finish = vi.fn(async () => ({ ok: false as const, error: "ticket_invalid" as const }));
    draw({ finish, retryHref: "/retry" });
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("That took too long. Press Connect with Zoho again."));
    expect(screen.getByRole("link", { name: "Try again" })).toHaveAttribute("href", "/retry");
    expect(screen.getAllByRole("link")).toHaveLength(1);
    expect(document.querySelector('[data-part="cross"]')).not.toBeNull();
    expect(Channel.said[0]).toEqual({ type: "failed", tool: "zoho_crm", word: "expired" });
    cleanup();
    Channel.said = [];
    draw({ finish: vi.fn(async () => ({ ok: false as const, error: "mfa" as const })) });
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Confirm your sign-in code first, then try again."));
    expect(Channel.said[0]).toEqual({ type: "failed", tool: "zoho_crm", word: "crm_mfa" });
  });
  it("a visit that is already a failure (cancelled, too long) saves nothing, says the sentence, and tells the waiting tab the word", async () => {
    const finish = vi.fn();
    draw({ ticket: null, initial: { kind: "say", key: "crm.oauth.denied" }, finish, failWord: "denied" });
    expect(screen.getByRole("status")).toHaveTextContent("Zoho did not allow the connection. Try again, or press Have us set it up.");
    expect(screen.getByRole("link", { name: "Try again" })).toBeInTheDocument();
    await waitFor(() => expect(Channel.said[0]).toEqual({ type: "failed", tool: "zoho_crm", word: "denied" }));
    expect(finish).not.toHaveBeenCalled();
  });
  it("Google Calendar: nothing to save, it is connected already; the tab says so and tells the waiting tab", async () => {
    waitingTab();
    draw({ tool: "Google Calendar", connector: "google_calendar", ticket: null, initial: { kind: "done" }, finish: null, appHref: "/app/tenants/T/lead-sources?tool=google_calendar" });
    expect(screen.getByRole("status")).toHaveTextContent("Google Calendar is connected.");
    await waitFor(() => expect(screen.getByText("You can close this tab.")).toBeInTheDocument());
    expect(Channel.said[0]).toEqual({ type: "connected", tool: "google_calendar" });
  });
  it("a sign-in tab that kept its flag but heard no answer (the first tab was closed) still says it can be closed and tries to close", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    window.sessionStorage.setItem("connect.signin.tab", "1");
    const close = vi.spyOn(window, "close").mockImplementation(() => {});
    draw();
    await waitFor(() => expect(screen.getByText("You can close this tab.")).toBeInTheDocument());
    await vi.advanceTimersByTimeAsync(3000);
    expect(close).toHaveBeenCalled();
  });
});
