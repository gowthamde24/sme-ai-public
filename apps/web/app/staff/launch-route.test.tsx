import { cleanup, render, screen, within } from "@testing-library/react";
import type { ReactElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/lib/api/client";
import { RedirectError, redirectMock, notFoundMock } from "@/test/helpers";

let path = "/staff/launch";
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
import LaunchPage from "./(console)/launch/page";
import { signupSettingsFormAction } from "./launch-actions";
import { pressLaunch, sampleLaunchJson } from "@/lib/staff/launch";
import { meJson, overviewJson } from "@/lib/staff/staff-fixtures";
import { parseMe, parseOverview } from "@/lib/staff/types";

const USER = { id: "u1", email: "staff@example.test", accessToken: "tok" };
const keep = { ...process.env };
async function draw(query: Record<string, string> = {}) {
  const body = await (LaunchPage as (p: unknown) => Promise<ReactElement | null>)({ searchParams: Promise.resolve(query) });
  render(await ConsoleLayout({ children: body }));
}
const asRole = (role: "owner" | "support" | "finance") => {
  process.env.STAFF_CONSOLE = "1";
  apiMe.mockResolvedValue(parseMe(meJson(role)));
  apiOverview.mockResolvedValue(parseOverview(overviewJson(role)));
};

beforeEach(() => {
  vi.clearAllMocks();
  path = "/staff/launch";
  requireUser.mockResolvedValue(USER);
  process.env.STAFF_CONSOLE = "mock";
});
afterEach(() => {
  cleanup();
  process.env = { ...keep };
});

describe("Launch (owner, 14 Dec 2026: one button, at a time he chooses)", () => {
  it("shows the state, the pre-flight list (red is a warning, the button stays) and, for the owner, the LAUNCH form with the typed word and a reason; no authenticator code", async () => {
    asRole("owner");
    apiRequest.mockResolvedValue(sampleLaunchJson());
    await draw();
    expect(apiRequest).toHaveBeenCalledWith("/v1/admin/launch", "tok");
    expect(screen.getByText(/Public sign-up is closed/)).toBeInTheDocument();
    const checks = document.querySelectorAll('[data-part="preflight"] [data-check]');
    expect(checks).toHaveLength(4);
    expect(document.querySelector('[data-check="auth_signups"]')).toHaveAttribute("data-status", "red");
    expect(document.querySelector('[data-part="preflight-red"]')).not.toBeNull();
    const form = document.querySelector('[data-part="launch-form"] form') as HTMLFormElement;
    expect(within(form).getByLabelText(/Type LAUNCH to confirm/)).toBeRequired();
    expect(within(form).getByLabelText(/Reason/)).toBeRequired();
    expect(within(form).getByRole("button", { name: /LAUNCH/ })).toBeEnabled();
    expect(form.innerHTML).not.toMatch(/authenticator|6-digit|code from your app/i);
    expect(screen.getByRole("link", { name: "Launch" })).toHaveAttribute("aria-current", "page");
  });
  it("payments not open: a strong warning above the button that names what happens; the button still works (planner, 14 Dec 2026)", async () => {
    asRole("owner");
    const base = sampleLaunchJson();
    apiRequest.mockResolvedValue({ ...base, preflight: [...base.preflight, { key: "payments", label: "Payments open", status: "red", ok: false, detail: "Checkout is not ready." }] });
    await draw();
    const stop = document.querySelector('[data-part="launch-payments-stop"]');
    expect(stop).toHaveTextContent("Do not launch yet: payments are not open.");
    expect(stop).toHaveAttribute("role", "alert");
    const form = document.querySelector('[data-part="launch-form"] form') as HTMLFormElement;
    expect(within(form).getByRole("button", { name: /LAUNCH/ })).toBeEnabled();
  });
  it("payments open (green) or no payments check: no strong warning", async () => {
    asRole("owner");
    const base = sampleLaunchJson();
    apiRequest.mockResolvedValue({ ...base, preflight: [...base.preflight, { key: "payments", label: "Payments open", status: "green", ok: true, detail: null }] });
    await draw();
    expect(document.querySelector('[data-part="launch-payments-stop"]')).toBeNull();
  });
  it("open: says since when, and offers Close sign-ups with CLOSE", async () => {
    asRole("owner");
    apiRequest.mockResolvedValue({ ...sampleLaunchJson(), open: true, since: "2026-12-20T04:30:00Z", by: "Owner" });
    await draw();
    expect(screen.getByText(/Open for sign-ups since/)).toBeInTheDocument();
    expect(document.querySelector('[data-part="close-form"] input[name="kind"]')).toHaveAttribute("value", "close");
    expect(screen.getByLabelText(/Type CLOSE to confirm/)).toBeInTheDocument();
  });
  it("support sees the state and the checks but no button; finance is told it is not for the role", async () => {
    asRole("support");
    apiRequest.mockResolvedValue(sampleLaunchJson());
    await draw();
    expect(document.querySelector('[data-part="launch-form"]')).toBeNull();
    expect(screen.getByText("Only the owner can launch or close sign-ups.")).toBeInTheDocument();
    cleanup();
    asRole("finance");
    await draw();
    expect(document.querySelector('[data-part="launch"]')).toBeNull();
  });
  it("shows what happened after a press, in plain words", async () => {
    asRole("owner");
    apiRequest.mockResolvedValue({ ...sampleLaunchJson(), open: true, since: "2026-12-20T04:30:00Z" });
    await draw({ done: "opened" });
    expect(document.querySelector('[data-part="launch-done"]')).toHaveTextContent("Sign-ups are open");
  });
});

describe("pressing the button", () => {
  it("checks the word and the reason before asking the API, sends only {confirm, reason}, and reads the API's refusals", async () => {
    process.env.STAFF_CONSOLE = "1";
    expect(await pressLaunch("open", "launch", "go")).toBe("confirm_mismatch");
    expect(await pressLaunch("open", "LAUNCH", "x")).toBe("reason");
    expect(apiRequest).not.toHaveBeenCalled();
    apiRequest.mockResolvedValueOnce({});
    expect(await pressLaunch("open", "LAUNCH", "The auspicious time")).toBe("opened");
    expect(apiRequest).toHaveBeenCalledWith("/v1/admin/launch/open", "tok", { method: "POST", body: JSON.stringify({ confirm: "LAUNCH", reason: "The auspicious time" }) });
    apiRequest.mockRejectedValueOnce(new ApiRequestError(409, "already", "x"));
    expect(await pressLaunch("close", "CLOSE", "Pause for a fix")).toBe("already");
    apiRequest.mockRejectedValueOnce(new ApiRequestError(403, "forbidden", "x"));
    expect(await pressLaunch("open", "LAUNCH", "Pause for a fix")).toBe("not_owner");
  });
});

describe("Sign-up settings card (C1's admin-launch-settings.md, 16 Dec 2026)", () => {
  const card = () => document.querySelector('[data-part="signup-settings"]') as HTMLElement | null;
  const row = (k: string) => document.querySelector(`[data-setting="${k}"]`) as HTMLElement;
  it("owner: reads the five settings and today's free starts (with the 05:30 note), and gets Change with the five fields, a reason and LAUNCH-SETTINGS", async () => {
    asRole("owner");
    apiRequest.mockResolvedValue(sampleLaunchJson());
    await draw();
    expect(card()).not.toBeNull();
    expect(row("phone_required")).toHaveTextContent("Yes");
    expect(row("free_start_paise")).toHaveTextContent("₹100");
    expect(row("email_only_paise")).toHaveTextContent("₹30");
    expect(row("free_start_daily_cap")).toHaveTextContent("100");
    expect(row("email_only_daily_cap")).toHaveTextContent("50");
    expect(row("free_starts_today")).toHaveTextContent("7");
    expect(row("free_starts_today")).toHaveTextContent("05:30 India time");
    const form = card()!.querySelector("form") as HTMLFormElement;
    expect(within(form).getByLabelText(/Phone step required/)).toHaveValue("true");
    expect(within(form).getByLabelText(/Free start with a checked phone/)).toHaveValue(100);
    expect(within(form).getByLabelText(/E-mail-only free start \(In/)).toHaveValue(30);
    expect(within(form).getByLabelText(/Free starts a day/)).toHaveValue(100);
    expect(within(form).getByLabelText(/E-mail-only free starts a day/)).toHaveValue(50);
    expect(within(form).getByLabelText(/Reason/)).toBeRequired();
    expect(within(form).getByLabelText(/Type LAUNCH-SETTINGS to confirm/)).toBeRequired();
    expect(form.querySelector('input[name="was_email_only_paise"]')).toHaveAttribute("value", "30");
    expect(form.innerHTML).not.toMatch(/authenticator|6-digit/i);
  });
  it("phone step off: says new customers get the e-mail-only free start and no “One quick check”", async () => {
    asRole("owner");
    apiRequest.mockResolvedValue({ ...sampleLaunchJson(), signup: { ...sampleLaunchJson().signup, phone_required: false, free_starts_today: null } });
    await draw();
    expect(row("phone_required")).toHaveTextContent("No");
    expect(row("phone_required")).toHaveTextContent("e-mail-only free start (₹30) and no “One quick check”");
    expect(row("free_starts_today")).toHaveTextContent("Not known");
  });
  it("support reads the card but gets no form", async () => {
    asRole("support");
    apiRequest.mockResolvedValue(sampleLaunchJson());
    await draw();
    expect(card()).not.toBeNull();
    expect(card()!.querySelector("form")).toBeNull();
    expect(screen.getByText("Only the owner can change these settings.")).toBeInTheDocument();
  });
  it("no `signup` from the API (today's production) or a broken one: no card, the rest of the page draws", async () => {
    asRole("owner");
    const old: Record<string, unknown> = sampleLaunchJson();
    delete old.signup;
    apiRequest.mockResolvedValue(old);
    await draw();
    expect(card()).toBeNull();
    expect(document.querySelector('[data-part="launch-form"]')).not.toBeNull();
    cleanup();
    apiRequest.mockResolvedValue({ ...sampleLaunchJson(), signup: { phone_required: "yes" } });
    await draw();
    expect(card()).toBeNull();
    expect(screen.getByText(/Public sign-up is closed/)).toBeInTheDocument();
  });
  it("after Save: “Changed:” with the new values, or one plain sentence (the form stays open on a refusal)", async () => {
    asRole("owner");
    apiRequest.mockResolvedValue({ ...sampleLaunchJson(), signup: { ...sampleLaunchJson().signup, phone_required: false, email_only_daily_cap: 200 } });
    await draw({ settings: "changed", changed: "email_only_daily_cap,phone_required,bogus" });
    const done = document.querySelector('[data-part="signup-settings-done"]');
    expect(done).toHaveTextContent("Changed: Phone step required (now No), E-mail-only free starts a day (now 200).");
    expect(done).not.toHaveTextContent("bogus");
    expect(document.querySelector('[data-part="signup-settings-change"]')).not.toHaveAttribute("open");
    const words: [string, RegExp][] = [["invalid", /value is not allowed/], ["confirm_mismatch", /did not match LAUNCH-SETTINGS/], ["reason", /Write a reason/], ["not_owner", /Only the owner can change/], ["off", /not switched on yet/]];
    for (const [outcome, text] of words) {
      cleanup();
      await draw({ settings: outcome });
      expect(document.querySelector('[data-part="signup-settings-done"]')).toHaveTextContent(text);
      expect(document.querySelector('[data-part="signup-settings-change"]')).toHaveAttribute("open");
    }
    cleanup();
    await draw({ settings: "<script>" });
    expect(document.querySelector('[data-part="signup-settings-done"]')).toBeNull();
  });
  it("the form action sends only the changed fields with LAUNCH-SETTINGS and shows what happened", async () => {
    process.env.STAFF_CONSOLE = "1";
    apiRequest.mockResolvedValueOnce({ signup: { ...sampleLaunchJson().signup, email_only_paise: 4000 }, changed: ["email_only_paise"] });
    const fd = new FormData();
    const start = { phone_required: "true", free_start_paise: "100", email_only_paise: "30", free_start_daily_cap: "100", email_only_daily_cap: "50" };
    for (const [k, v] of Object.entries(start)) {
      fd.set(k, v);
      fd.set(`was_${k}`, v);
    }
    fd.set("email_only_paise", "40");
    fd.set("confirm", "LAUNCH-SETTINGS");
    fd.set("reason", "Launch day price");
    fd.set("keep", "");
    const to = await signupSettingsFormAction(fd).then(() => "", (e: unknown) => (e instanceof RedirectError ? e.message : String(e)));
    expect(apiRequest).toHaveBeenCalledWith("/v1/admin/launch/signup-settings", "tok", { method: "PUT", body: JSON.stringify({ confirm: "LAUNCH-SETTINGS", reason: "Launch day price", email_only_paise: 4000 }) });
    expect(redirectMock).toHaveBeenCalledWith("/staff/launch?settings=changed&changed=email_only_paise");
    expect(to).not.toBe("");
    apiRequest.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x"));
    await signupSettingsFormAction(fd).catch(() => undefined);
    expect(redirectMock).toHaveBeenLastCalledWith("/staff/launch?settings=off");
  });
});
