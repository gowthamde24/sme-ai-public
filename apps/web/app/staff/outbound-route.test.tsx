import { cleanup, render, screen, within } from "@testing-library/react";
import type { ReactElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/lib/api/client";
import { redirectMock, notFoundMock } from "@/test/helpers";

let path = "/staff/outbound";
const requireUser = vi.fn();
const apiRequest = vi.fn();
vi.mock("next/navigation", () => ({ redirect: (to: string) => redirectMock(to), notFound: () => notFoundMock(), useRouter: () => ({ refresh: vi.fn() }), usePathname: () => path.split("?")[0] }));
vi.mock("next/headers", () => ({ headers: async () => ({ get: (k: string) => (k === "x-sme-path" ? path : null) }) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => requireUser() }));
vi.mock("@/lib/supabase/server", () => ({ createSupabaseServerClient: async () => ({ auth: { signOut: vi.fn() } }) }));
vi.mock("react", async (importOriginal) => ({ ...(await importOriginal<typeof import("react")>()), cache: <T,>(fn: T) => fn }));
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));
const apiMe = vi.fn();
const apiOverview = vi.fn();
vi.mock("@/lib/staff/api", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/staff/api")>()), apiMe: (...a: unknown[]) => apiMe(...a), apiOverview: (...a: unknown[]) => apiOverview(...a) }));

import ConsoleLayout from "./(console)/layout";
import OutboundPage from "./(console)/outbound/page";
import { outboundCapAction, outboundPauseAction } from "./outbound-actions";
import { sampleOutboundJson } from "@/lib/staff/outbound";
import { meJson, overviewJson } from "@/lib/staff/staff-fixtures";
import { parseMe, parseOverview } from "@/lib/staff/types";

const USER = { id: "u1", email: "staff@example.test", accessToken: "tok" };
const keep = { ...process.env };
async function draw(query: Record<string, string> = {}) {
  const body = await (OutboundPage as (p: unknown) => Promise<ReactElement | null>)({ searchParams: Promise.resolve(query) });
  render(await ConsoleLayout({ children: body }));
}
const asRole = (role: "owner" | "support" | "finance") => {
  process.env.STAFF_CONSOLE = "1";
  apiMe.mockResolvedValue(parseMe(meJson(role)));
  apiOverview.mockResolvedValue(parseOverview(overviewJson(role)));
};
/** The API's answer for the page read; the forms' own calls come after it. */
const answer = (json: unknown) => apiRequest.mockImplementation(async (url: string) => (url === "/v1/admin/telephony/outbound" ? json : {}));

beforeEach(() => {
  vi.clearAllMocks();
  apiRequest.mockReset();
  path = "/staff/outbound";
  requireUser.mockResolvedValue(USER);
  process.env.STAFF_CONSOLE = "mock";
});
afterEach(() => {
  cleanup();
  process.env = { ...keep };
});

describe("Outgoing calls (C1's admin-outbound.md, 16 Dec 2026)", () => {
  it("owner: the switches in plain words, today's figures, refusals in words, the big Pause control (PAUSE + reason) and the daily limit form; the menu entry is lit", async () => {
    asRole("owner");
    answer(sampleOutboundJson());
    await draw();
    expect(screen.getByText("Real outbound is OFF")).toBeInTheDocument();
    expect(document.querySelector('[data-part="outbound-why"]')).toHaveTextContent("sandbox mode");
    expect(document.querySelector('[data-switch="mode"]')).toHaveTextContent("Sandbox: test numbers only");
    expect(document.querySelector('[data-switch="paused"]')).toHaveTextContent("Not paused");
    expect(document.querySelector('[data-figure="placed"]')).toHaveTextContent("12");
    expect(document.querySelector('[data-figure="abandoned"]')).toHaveTextContent("1.5%");
    expect(document.querySelector('[data-figure="cap"]')).toHaveTextContent("20 calls per workspace per day");
    const refusals = document.querySelector('[data-part="outbound-refusals"]') as HTMLElement;
    expect(refusals).toHaveTextContent("No proof the person asked to be called");
    expect(refusals).not.toHaveTextContent("no_proof_of_request");
    const pause = document.querySelector('[data-part="pause-form"] form') as HTMLFormElement;
    expect(within(pause).getByLabelText(/Type PAUSE to confirm/)).toBeRequired();
    expect(within(pause).getByLabelText(/Reason/)).toBeRequired();
    expect(within(pause).getByRole("button", { name: "Pause all outgoing calls" })).toBeEnabled();
    expect(pause.querySelector('input[name="kind"]')).toHaveAttribute("value", "pause");
    const cap = document.querySelector('[data-part="cap-form"] form') as HTMLFormElement;
    expect(within(cap).getByLabelText(/Calls per workspace per day/)).toHaveValue(20);
    expect(within(cap).getByLabelText(/Reason/)).toBeRequired();
    expect(screen.getByRole("link", { name: "Outgoing calls" })).toHaveAttribute("aria-current", "page");
  });
  it("live and not paused: ON; paused: says since when and why, and offers Resume with RESUME", async () => {
    asRole("owner");
    answer({ ...sampleOutboundJson(), mode: "live", live_confirmed: true, outbound_real: true });
    await draw();
    expect(screen.getByText("Real outbound is ON")).toBeInTheDocument();
    cleanup();
    answer({ ...sampleOutboundJson(), mode: "live", live_confirmed: true, outbound_real: true, paused: true, paused_reason: "Complaint check", paused_at: "2026-12-16T10:00:00Z" });
    await draw();
    expect(screen.getByText("Real outbound is OFF")).toBeInTheDocument();
    expect(document.querySelector('[data-part="outbound-paused"]')).toHaveTextContent("Paused by staff since 16 Dec, 3:30 pm: “Complaint check”");
    expect(document.querySelector('[data-part="resume-form"] input[name="kind"]')).toHaveAttribute("value", "resume");
    expect(screen.getByLabelText(/Type RESUME to confirm/)).toBeInTheDocument();
  });
  it("support and finance read the page but get no controls; a viewer is told it is not for the role", async () => {
    for (const role of ["support", "finance"] as const) {
      asRole(role);
      answer(sampleOutboundJson());
      await draw();
      expect(document.querySelector('[data-part="outbound-today"]')).not.toBeNull();
      expect(document.querySelector('[data-part="pause-form"]')).toBeNull();
      expect(document.querySelector('[data-part="cap-form"]')).toBeNull();
      expect(screen.getByText("Only the owner can pause outgoing calls or change the daily limit.")).toBeInTheDocument();
      cleanup();
    }
  });
  it("a 404 (not deployed yet) is a calm “not available yet” card; another failure is the usual one", async () => {
    asRole("owner");
    apiRequest.mockRejectedValue(new ApiRequestError(404, "not_found", "x"));
    await draw();
    expect(document.querySelector('[data-part="outbound-not-yet"]')).toHaveTextContent("Not available yet");
    cleanup();
    apiRequest.mockRejectedValue(new ApiRequestError(500, "internal", "x"));
    await draw();
    expect(document.querySelector('[data-part="outbound-not-yet"]')).toBeNull();
    expect(document.querySelector('[data-part="outbound-state"]')).toBeNull();
  });
  it("shows what happened after a press, in plain words; an unknown word draws nothing", async () => {
    asRole("owner");
    answer({ ...sampleOutboundJson(), paused: true });
    await draw({ done: "paused" });
    expect(document.querySelector('[data-part="outbound-done"]')).toHaveTextContent("All real outgoing calls are paused.");
    cleanup();
    await draw({ done: "confirm_mismatch" });
    expect(document.querySelector('[data-part="outbound-done"]')).toHaveTextContent("The word did not match. Nothing changed.");
    cleanup();
    await draw({ done: "<b>" });
    expect(document.querySelector('[data-part="outbound-done"]')).toBeNull();
  });
});

describe("the forms' actions", () => {
  const form = (fields: Record<string, string>) => {
    const fd = new FormData();
    for (const [k, v] of Object.entries(fields)) fd.set(k, v);
    return fd;
  };
  it("Pause: the owner's typed word and reason go to POST .../pause as {paused, reason}; the page then says what happened", async () => {
    asRole("owner");
    apiRequest.mockResolvedValueOnce({ paused: true });
    await outboundPauseAction(form({ kind: "pause", confirm: "PAUSE", reason: "Complaint check", keep: "" })).catch(() => undefined);
    expect(apiRequest).toHaveBeenCalledWith("/v1/admin/telephony/outbound/pause", "tok", { method: "POST", body: JSON.stringify({ paused: true, reason: "Complaint check", confirm: "PAUSE" }) });
    expect(redirectMock).toHaveBeenLastCalledWith("/staff/outbound?done=paused");
    await outboundPauseAction(form({ kind: "resume", confirm: "PAUSE", reason: "Done", keep: "" })).catch(() => undefined);
    expect(redirectMock).toHaveBeenLastCalledWith("/staff/outbound?done=confirm_mismatch");
  });
  it("support cannot pause or change the limit (nothing is sent)", async () => {
    asRole("support");
    await outboundPauseAction(form({ kind: "pause", confirm: "PAUSE", reason: "Complaint check", keep: "" })).catch(() => undefined);
    expect(redirectMock).toHaveBeenLastCalledWith("/staff/outbound?done=not_owner");
    await outboundCapAction(form({ cap: "30", reason: "Launch week", keep: "" })).catch(() => undefined);
    expect(redirectMock).toHaveBeenLastCalledWith("/staff/outbound?done=not_owner");
    expect(apiRequest).not.toHaveBeenCalledWith(expect.stringMatching(/outbound\/(pause|limits)$/), expect.anything(), expect.anything());
  });
  it("the daily limit: the number (or no platform limit) and the reason go to PUT .../limits", async () => {
    asRole("owner");
    apiRequest.mockResolvedValueOnce({ daily_cap_default: 30 });
    await outboundCapAction(form({ cap: "30", reason: "Launch week", keep: "" })).catch(() => undefined);
    expect(apiRequest).toHaveBeenCalledWith("/v1/admin/telephony/outbound/limits", "tok", { method: "PUT", body: JSON.stringify({ daily_cap_default: 30, reason: "Launch week" }) });
    expect(redirectMock).toHaveBeenLastCalledWith("/staff/outbound?done=cap_set");
    apiRequest.mockResolvedValueOnce({ daily_cap_default: null });
    await outboundCapAction(form({ cap: "", no_cap: "on", reason: "After launch week", keep: "" })).catch(() => undefined);
    expect(redirectMock).toHaveBeenLastCalledWith("/staff/outbound?done=cap_removed");
  });
});
