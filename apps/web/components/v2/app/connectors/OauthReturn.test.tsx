import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const router = vi.hoisted(() => ({ replace: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

import { appDict } from "@/i18n/app";
import type { CrmReturn } from "@/lib/connectors/crm-return";

import type { ConnectorActions } from "./actions";
import { OauthReturn } from "./OauthReturn";

afterEach(() => {
  cleanup();
  window.sessionStorage.clear();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});
beforeEach(() => vi.clearAllMocks());
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("crm.")));
const PATH = "/app/tenants/T/connectors";
const draw = (back: CrmReturn, finish: ConnectorActions["finish"], readOnly = false) => render(<OauthReturn words={words} back={back} finish={finish} path={PATH} readOnly={readOnly} />);
const ready: CrmReturn = { connector: "zoho_crm", result: "ready", ticket: "abc123DEF456" };
const conn = { id: "c" } as never;

describe("the line at the top of the Connectors page when Zoho or Salesforce has sent the person back", () => {
  it("ready: saves the connection with the ticket once, says it is connected, cleans the address and refreshes the cards", async () => {
    const finish = vi.fn(async () => ({ ok: true as const, connection: conn }));
    draw(ready, finish);
    expect(screen.getByRole("status")).toHaveTextContent("Connecting Zoho…");
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Zoho is connected."));
    expect(finish).toHaveBeenCalledTimes(1);
    expect(finish).toHaveBeenCalledWith("zoho_crm", "abc123DEF456");
    expect(router.replace).toHaveBeenCalledWith(PATH);
    expect(router.refresh).toHaveBeenCalled();
  });
  it("a used or old ticket says to press Connect again; a refusal of the second step says so", async () => {
    draw(ready, vi.fn(async () => ({ ok: false as const, error: "ticket_invalid" as const })));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("That took too long. Press Connect with Zoho again."));
    cleanup();
    draw({ ...ready, connector: "salesforce" }, vi.fn(async () => ({ ok: false as const, error: "mfa" as const })));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Confirm your sign-in code first, then try again."));
  });
  it("cancelled, expired, error and invalid are said in one plain sentence each, nothing is saved, the address is cleaned", () => {
    const finish = vi.fn();
    const say = (result: CrmReturn["result"]) => {
      cleanup();
      draw({ connector: "salesforce", result, ticket: null }, finish);
      return screen.getByRole("status").textContent;
    };
    expect(say("denied")).toBe("You cancelled, so nothing was connected.");
    expect(say("expired")).toBe("That took too long. Press Connect with Salesforce again.");
    expect(say("error")).toContain("Something went wrong, nothing was connected.");
    expect(say("invalid")).toContain("Something went wrong, nothing was connected.");
    expect(finish).not.toHaveBeenCalled();
    expect(router.replace).toHaveBeenCalledWith(PATH);
  });
  it("the review sample (read only) saves nothing", () => {
    const finish = vi.fn();
    draw(ready, finish, true);
    expect(finish).not.toHaveBeenCalled();
    expect(screen.getByRole("status")).toHaveTextContent(/Something went wrong/);
  });

  describe("another tab is waiting (it answers the message)", () => {
    const said: unknown[] = [];
    class Channel {
      static all: Channel[] = [];
      onmessage: ((e: MessageEvent) => void) | null = null;
      constructor(readonly name: string) {
        Channel.all.push(this);
      }
      postMessage(m: unknown) {
        said.push(m);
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
    beforeEach(() => {
      said.length = 0;
      Channel.all = [];
      vi.stubGlobal("BroadcastChannel", Channel);
    });
    it("saves the ticket HERE, tells the waiting tab only 'connected' (never the ticket), and once the waiting tab has answered says this tab can be closed, where the first tab is, and closes itself", async () => {
      vi.useFakeTimers({ shouldAdvanceTime: true });
      waitingTab();
      const close = vi.spyOn(window, "close").mockImplementation(() => {});
      const finish = vi.fn(async () => ({ ok: true as const, connection: conn }));
      draw(ready, finish);
      await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Zoho is connected. You can close this tab. Go back to the first tab: it shows Connected."));
      expect(finish).toHaveBeenCalledWith("zoho_crm", "abc123DEF456");
      expect(said[0]).toEqual({ type: "connected", tool: "zoho_crm" });
      expect(JSON.stringify(said)).not.toContain("abc123DEF456");
      await vi.advanceTimersByTimeAsync(700);
      expect(close).toHaveBeenCalled();
      close.mockRestore();
    });
    it("a refusal or a cancelled sign-in is said here, passed on as one closed word, the tab may be closed by the person, and it is NOT closed by script", async () => {
      vi.useFakeTimers({ shouldAdvanceTime: true });
      waitingTab();
      const close = vi.spyOn(window, "close").mockImplementation(() => {});
      draw({ connector: "salesforce", result: "denied", ticket: null }, vi.fn());
      await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("You cancelled, so nothing was connected. You can close this tab."));
      expect(said[0]).toEqual({ type: "failed", tool: "salesforce", word: "denied" });
      cleanup();
      said.length = 0;
      draw(ready, vi.fn(async () => ({ ok: false as const, error: "mfa" as const })));
      await waitFor(() => expect(said[0]).toEqual({ type: "failed", tool: "zoho_crm", word: "crm_mfa" }));
      await vi.advanceTimersByTimeAsync(2000);
      expect(close).not.toHaveBeenCalled();
      close.mockRestore();
    });
    it("with no answer from any tab (an ordinary visit, or a browser that refused the new tab) it still tells (nobody may be listening) but says nothing about closing and does not close", async () => {
      vi.useFakeTimers({ shouldAdvanceTime: true });
      const close = vi.spyOn(window, "close").mockImplementation(() => {});
      draw(ready, vi.fn(async () => ({ ok: true as const, connection: conn })));
      await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Zoho is connected."));
      await vi.advanceTimersByTimeAsync(2000);
      expect(said[0]).toEqual({ type: "connected", tool: "zoho_crm" });
      expect(screen.getByRole("status")).not.toHaveTextContent("close this tab");
      expect(close).not.toHaveBeenCalled();
      close.mockRestore();
    });
    it("a sign-in tab that kept its flag but heard no answer (the first tab was closed) still says it can be closed, and tries to close", async () => {
      vi.useFakeTimers({ shouldAdvanceTime: true });
      window.sessionStorage.setItem("connect.signin.tab", "1");
      const close = vi.spyOn(window, "close").mockImplementation(() => {});
      draw(ready, vi.fn(async () => ({ ok: true as const, connection: conn })));
      await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Zoho is connected. You can close this tab."));
      await vi.advanceTimersByTimeAsync(3000); // (it waits 1.5 s for an answer, then 0.6 s before it closes)
      expect(close).toHaveBeenCalled();
      close.mockRestore();
    });
  });
});
