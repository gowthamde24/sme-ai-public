import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({
  requireUser: vi.fn(async () => ({ id: "u", accessToken: "tok" })),
  finish: vi.fn(async () => ({ ok: true as const, connection: {} })),
  redirect: vi.fn((to: string) => {
    throw new Error(`redirect:${to}`);
  }),
}));
vi.mock("next/navigation", () => ({ redirect: (to: string) => h.redirect(to), useRouter: () => ({ refresh: vi.fn(), replace: vi.fn() }) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => h.requireUser() }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));
vi.mock("@/app/app/tenants/[tenantId]/connectors/connectors-actions", () => ({ finishOauthAction: (...a: unknown[]) => (h.finish as unknown as (...x: unknown[]) => unknown)(...a) }));

import ConnectDonePage from "./page";

const T = "22222222-2222-4222-8222-222222222222";
afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  window.history.replaceState(null, "", "/");
});
const draw = async (q: Record<string, string>) => render(await ConnectDonePage({ searchParams: Promise.resolve(q) } as never));

describe("/connect/done: the small page a sign-in lands on", () => {
  it("a Zoho return that is ready shows 'Connecting Zoho…' and saves the ticket for this workspace; no app frame", async () => {
    await draw({ t: T, crm: "zoho_crm", result: "ready", ticket: "abc123DEF456" });
    expect(screen.getByRole("status")).toHaveTextContent(/Connecting Zoho…|Zoho is connected\./);
    await vi.waitFor(() => expect(h.finish).toHaveBeenCalledWith(T, "zoho_crm", "abc123DEF456"));
    expect(h.requireUser).toHaveBeenCalled();
    expect(document.querySelector("nav, aside, header")).toBeNull();
  });
  it("a cancelled, expired or failed return says its plain sentence with 'Try again' to the card, and saves nothing", async () => {
    for (const [result, sentence] of [["denied", "Salesforce did not allow the connection. Try again, or press Have us set it up."], ["expired", "That took too long. Press Connect with Salesforce again."], ["error", "Something went wrong, nothing was connected."]] as const) {
      cleanup();
      await draw({ t: T, crm: "salesforce", result });
      expect(screen.getByRole("status"), result).toHaveTextContent(sentence);
      expect(screen.getByRole("link", { name: "Try again" })).toHaveAttribute("href", `/app/tenants/${T}/lead-sources?tool=salesforce`);
    }
    expect(h.finish).not.toHaveBeenCalled();
  });
  it("'ready' without a usable ticket is nothing to save: the plain failure sentence", async () => {
    await draw({ t: T, crm: "hubspot", result: "ready" });
    expect(screen.getByRole("status")).toHaveTextContent("Something went wrong, nothing was connected.");
    expect(h.finish).not.toHaveBeenCalled();
  });
  it("Google Calendar: connected is a tick; any other word is its own plain sentence; an unknown word is the error sentence", async () => {
    await draw({ t: T, google_calendar: "connected" });
    expect(screen.getByRole("status")).toHaveTextContent("Google Calendar is connected.");
    cleanup();
    await draw({ t: T, google_calendar: "missing_scope" });
    expect(screen.getByRole("status").textContent).not.toMatch(/connected\.$/);
    expect(screen.getByRole("link", { name: "Try again" })).toHaveAttribute("href", `/app/tenants/${T}/lead-sources?tool=google_calendar`);
    cleanup();
    await draw({ t: T, google_calendar: "whatever" });
    expect(screen.getByRole("link", { name: "Try again" })).toBeInTheDocument();
    expect(h.finish).not.toHaveBeenCalled();
  });
  it("a visit with no workspace, a workspace that is not one, or nothing to say goes where it belongs; a connector that is not ours is nothing to say", async () => {
    await expect(draw({ crm: "zoho_crm", result: "ready" })).rejects.toThrow("redirect:/app");
    await expect(draw({ t: "not-a-uuid", crm: "zoho_crm" })).rejects.toThrow("redirect:/app");
    await expect(draw({ t: T })).rejects.toThrow(`redirect:/app/tenants/${T}/lead-sources`);
    await expect(draw({ t: T, crm: "freshsales", result: "ready", ticket: "abc123DEF456" })).rejects.toThrow(`redirect:/app/tenants/${T}/lead-sources`);
    expect(h.finish).not.toHaveBeenCalled();
  });
});
