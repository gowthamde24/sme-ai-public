import { cleanup, render, screen, within } from "@testing-library/react";
import type { ReactElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { notFoundMock, redirectMock } from "@/test/helpers";

let path = "/staff/privacy";
vi.mock("next/navigation", () => ({ redirect: (to: string) => redirectMock(to), notFound: () => notFoundMock(), useRouter: () => ({ refresh: vi.fn() }), usePathname: () => path.split("?")[0] }));
vi.mock("next/headers", () => ({ headers: async () => ({ get: (k: string) => (k === "x-sme-path" ? path : null) }) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u1", email: "staff@example.test", accessToken: "tok" }) }));
vi.mock("@/lib/supabase/server", () => ({ createSupabaseServerClient: async () => ({ auth: { signOut: vi.fn() } }) }));
vi.mock("react", async (importOriginal) => ({ ...(await importOriginal<typeof import("react")>()), cache: <T,>(fn: T) => fn }));
const apiRequest = vi.fn();
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));
const apiMe = vi.fn();
const apiOverview = vi.fn();
vi.mock("@/lib/staff/api", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/staff/api")>()), apiMe: (...a: unknown[]) => apiMe(...a), apiOverview: (...a: unknown[]) => apiOverview(...a) }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { sampleExpiriesJson, sampleStockJson } from "@/lib/staff/numbers";
import { sampleGrievancesJson } from "@/lib/staff/privacy";
import { overviewJson } from "@/lib/staff/staff-fixtures";
import { parseOverview } from "@/lib/staff/types";

import NumbersPage from "./(console)/numbers/page";
import GrievancePage from "./(console)/privacy/[id]/page";
import PrivacyPage from "./(console)/privacy/page";
import { removeExpiryAction, setExpiryAction } from "./numbers-actions";
import { grievanceStepAction, showGrievanceContactAction, waitlistRemoveAction } from "./privacy-actions";

const GID = "7d0c1a2b-0000-4000-8000-000000000001";
const EID = "5e0c1a2b-0000-4000-8000-000000000001";
const keepEnv = { ...process.env };
const draw = async (page: () => Promise<ReactElement | null>) => {
  const el = await page();
  if (el) render(el);
};
const sp = (q: Record<string, string> = {}) => ({ searchParams: Promise.resolve(q) }) as never;
/** The real API (STAFF_CONSOLE=1) as one staff role, with the given answers per path (a function may throw). */
function real(role: "owner" | "support" | "finance", answers: Record<string, unknown>) {
  process.env.STAFF_CONSOLE = "1";
  apiMe.mockResolvedValue({ staffId: "s", name: "X", role, secondFactor: true });
  apiOverview.mockResolvedValue(parseOverview(overviewJson(role)));
  apiRequest.mockImplementation(async (p: string) => {
    const key = Object.keys(answers).find((k) => p.startsWith(k));
    if (!key) throw new ApiRequestError(404, "not_found", "Not found.");
    const a = answers[key];
    if (typeof a === "function") return (a as () => unknown)();
    return a;
  });
}

beforeEach(() => {
  vi.clearAllMocks();
  path = "/staff/privacy";
  process.env.STAFF_CONSOLE = "mock";
});
afterEach(() => {
  cleanup();
  process.env = { ...keepEnv };
});

describe("Privacy (owner and support)", () => {
  it("the owner sees the requests with their clock, the queues, the 'not mailed' sentence and the waitlist form", async () => {
    await draw(() => PrivacyPage(sp()));
    expect(screen.getByRole("heading", { level: 1, name: "Privacy" })).toBeInTheDocument();
    const late = document.querySelector('[data-grievance="GR-2026-000012"]') as HTMLElement;
    expect(within(late).getByRole("link", { name: "GR-2026-000012" })).toHaveAttribute("href", `/staff/privacy/${GID}`);
    expect(late).toHaveTextContent("2 days late");
    expect(document.querySelector('[data-grievance="GR-2026-000015"]')).toHaveTextContent("12 days left");
    expect(document.querySelector('[data-grievance="GR-2026-000009"]')).toBeNull(); // closed: not under Open
    expect(screen.getByText(/NOT mailed to the person/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open" })).toHaveAttribute("aria-current", "true");
    expect(screen.getByRole("link", { name: "Overdue" })).toHaveAttribute("href", "/staff/privacy?status=overdue");
    expect(document.querySelector('[data-part="deletions"]')).toHaveTextContent("Runs in 5 days");
    expect(screen.getByRole("button", { name: "Remove" })).toBeInTheDocument();
  });
  it("support sees no waitlist form; finance gets one plain sentence and nothing is read", async () => {
    path = "/staff/privacy?role=support";
    await draw(() => PrivacyPage(sp({ status: "all" })));
    expect(document.querySelector('[data-grievance="GR-2026-000009"]')).toHaveTextContent("Resolved");
    expect(document.querySelector('[data-part="waitlist"]')).toBeNull();
    cleanup();
    path = "/staff/privacy?role=finance";
    await draw(() => PrivacyPage(sp()));
    expect(screen.getByText("This area is not for your role")).toBeInTheDocument();
    expect(document.querySelector('[data-part="grievances"]')).toBeNull();
  });
  it("a server without the routes (404) says 'Not available yet' in place of each part, and the page still draws", async () => {
    real("owner", {});
    await draw(() => PrivacyPage(sp()));
    expect(screen.getByRole("heading", { level: 1, name: "Privacy" })).toBeInTheDocument();
    expect(document.querySelectorAll('[data-part="not-on"]')).toHaveLength(2);
    expect(document.body.textContent).toContain("Not available yet");
  });
  it("the real API: the filter and the cursor are asked as given; one part failing does not hide the other", async () => {
    real("support", { "/v1/admin/privacy/grievances": sampleGrievancesJson(), "/v1/admin/privacy/requests": () => { throw new ApiRequestError(500, "boom", "x"); } });
    const log = vi.spyOn(console, "error").mockImplementation(() => undefined);
    await draw(() => PrivacyPage(sp({ status: "overdue", cursor: "c1" })));
    expect(apiRequest).toHaveBeenCalledWith("/v1/admin/privacy/grievances?status=overdue&limit=50&cursor=c1", "tok");
    expect(document.querySelector('[data-grievance="GR-2026-000012"]')).not.toBeNull();
    expect(document.querySelector('[data-part="not-loaded"]')).toHaveTextContent("Something went wrong on our side");
    log.mockRestore();
  });
  it("one request: masked name and contact, what they wrote, Show contact, the steps that can follow, the history", async () => {
    await draw(() => GrievancePage({ params: Promise.resolve({ id: GID }) } as never));
    expect(screen.getByRole("heading", { level: 1, name: "GR-2026-000012" })).toBeInTheDocument();
    expect(document.querySelector('[data-part="masked-contact"]')).toHaveTextContent("r•••@example.test");
    expect(document.querySelector('[data-part="details"]')).toHaveTextContent("Please delete everything");
    expect(screen.getByRole("button", { name: "Show contact" })).toBeInTheDocument();
    const steps = within(document.querySelector('[data-part="grievance-step"]') as HTMLElement).getAllByRole("option").map((o) => o.textContent);
    expect(steps).toEqual(["Acknowledged", "In progress", "Resolved", "Rejected"]);
    expect(document.querySelector('[data-part="history"]')).toHaveTextContent("Somebody read it");
    cleanup();
    await draw(() => GrievancePage({ params: Promise.resolve({ id: "7d0c1a2b-0000-4000-8000-000000000099" }) } as never));
    expect(document.querySelector('[data-part="grievance-missing"]')).toHaveTextContent("This request was not found, or this part is not available yet.");
  });
});

describe("Privacy writes (server actions) against the real API", () => {
  it("Show contact sends the reason and returns the contact in clear; the inputs are checked first", async () => {
    real("support", { [`/v1/admin/privacy/grievances/${GID}/open`]: { ...sampleGrievancesJson().items[0], name: "Ravi Kumar", contact: "ravi@example.test", details: "x", closed_at: null, resolution_note: null } });
    const out = await showGrievanceContactAction(GID, "  To answer by e-mail ");
    expect(out.ok && out.data.contact).toBe("ravi@example.test");
    expect(apiRequest).toHaveBeenCalledWith(`/v1/admin/privacy/grievances/${GID}/open`, "tok", { method: "POST", body: JSON.stringify({ reason_text: "To answer by e-mail" }) });
    expect(await showGrievanceContactAction(GID, "ab")).toEqual({ ok: false, failure: "reason_required" });
    expect(await showGrievanceContactAction("GR-1", "a good reason")).toEqual({ ok: false, failure: "invalid" });
  });
  it("a step: a note is needed to close; each refusal is a closed word (409 step_not_possible, 422, 403, 404, 401)", async () => {
    expect(await grievanceStepAction(GID, "resolved", "  ")).toEqual({ ok: false, failure: "invalid" });
    expect(await grievanceStepAction(GID, "received", "")).toEqual({ ok: false, failure: "invalid" });
    const cases: [unknown, string][] = [
      [new ApiRequestError(409, "step_not_possible", "x"), "step_not_possible"],
      [new ApiRequestError(422, "validation_error", "x"), "invalid"],
      [new ApiRequestError(403, "forbidden", "x"), "no_access"],
      [new ApiRequestError(404, "not_found", "x"), "not_found"],
      [new ApiAuthError("x"), "signed_out"],
    ];
    for (const [error, failure] of cases) {
      real("owner", { "/v1/admin/privacy/grievances/": () => { throw error; } });
      const out = await grievanceStepAction(GID, "resolved", "Answered by e-mail");
      expect(out.ok ? null : out.failure).toBe(failure);
    }
    real("owner", { "/v1/admin/privacy/grievances/": { id: GID, reference: "GR-2026-000012", status: "resolved", due_at: "2026-12-14T06:00:00Z", days_left: -2, closed_at: "2026-12-16T06:00:00Z", changed: true } });
    const ok = await grievanceStepAction(GID, "resolved", " Answered by e-mail ");
    expect(ok.ok && ok.data.changed).toBe(true);
    expect(apiRequest).toHaveBeenLastCalledWith(`/v1/admin/privacy/grievances/${GID}/status`, "tok", { method: "POST", body: JSON.stringify({ status: "resolved", note: "Answered by e-mail" }) });
  });
  it("waitlist removal: owner only (support is refused before anything is sent); zero is a plain answer", async () => {
    real("support", { "/v1/admin/privacy/waitlist/remove": { removed: 1 } });
    expect(await waitlistRemoveAction("a@b.in", "They asked")).toEqual({ ok: false, failure: "no_access" });
    expect(apiRequest).not.toHaveBeenCalled();
    real("owner", { "/v1/admin/privacy/waitlist/remove": { removed: 0 } });
    expect(await waitlistRemoveAction(" +91 98765 43210 ", "They asked on the form")).toEqual({ ok: true, data: { removed: 0 } });
    expect(apiRequest).toHaveBeenCalledWith("/v1/admin/privacy/waitlist/remove", "tok", { method: "POST", body: JSON.stringify({ contact: "+91 98765 43210", reason_text: "They asked on the form" }) });
    expect(await waitlistRemoveAction("a@b.in", "x")).toEqual({ ok: false, failure: "reason_required" });
  });
});

describe("Numbers and channels (read: owner, support, finance; write: owner)", () => {
  it("finance reads the recorded Plivo balance, VoiceLink's live figures and the dates, with no forms", async () => {
    path = "/staff/numbers?role=finance";
    await draw(() => NumbersPage());
    expect(screen.getByRole("heading", { level: 1, name: "Numbers and channels" })).toBeInTheDocument();
    expect(document.querySelector('[data-part="stock"]')).toHaveTextContent("Plivo balance (recorded by the daily check)");
    expect(document.querySelector('[data-part="wallet"]')).toHaveTextContent("₹812.50");
    expect(document.querySelector('[data-part="vl-wallet"]')).toHaveTextContent("₹4,000");
    expect(document.querySelector('[data-part="for-sale"]')).toHaveTextContent("7 mobile, 100 or more landline");
    expect(document.querySelector('[data-part="our-numbers"]')).toHaveTextContent("+91 94294 92464");
    expect(document.querySelector(`[data-expiry="${EID}"]`)).toHaveTextContent("7 days or less");
    expect(document.querySelector('[data-part="expiry-form"]')).toBeNull();
    expect(screen.queryByRole("button", { name: /Remove/ })).toBeNull();
  });
  it("the owner gets the form and a Remove per date; a viewer is refused", async () => {
    await draw(() => NumbersPage());
    expect(document.querySelector('[data-part="expiry-form"]')).not.toBeNull();
    expect(screen.getAllByRole("button", { name: /^Remove / })).toHaveLength(2);
    cleanup();
    real("owner", {});
    apiOverview.mockResolvedValue(parseOverview(overviewJson("viewer")));
    await draw(() => NumbersPage());
    expect(screen.getByText("Staff access is required")).toBeInTheDocument();
  });
  it("VoiceLink's reason in words, 'Not read yet' for empty figures; a server without the routes says 'Not available yet'", async () => {
    real("support", { "/v1/admin/telephony/stock": { ...sampleStockJson(), wallet_inr: null, wallet_seen_at: null, wallet_provider: null, numbers_for_sale: null, voicelink_wallet_inr: null, voicelink_free_channels: null, our_numbers: [], voicelink_reason: "unreachable" } });
    await draw(() => NumbersPage());
    expect(document.querySelector('[data-part="voicelink-reason"]')).toHaveTextContent("VoiceLink did not answer");
    expect(document.querySelector('[data-part="wallet"]')).toHaveTextContent("Not read yet");
    expect(document.querySelector('[data-part="vl-wallet"]')).toHaveTextContent("Not read yet");
    expect(document.querySelectorAll('[data-part="not-on"]')).toHaveLength(2); // the expiry dates and the platform switches: 404
    cleanup();
    real("owner", {});
    await draw(() => NumbersPage());
    expect(document.querySelectorAll('[data-part="not-on"]')).toHaveLength(3);
  });
  it("the platform switches (C1's PR-1/PR-2, 18 Dec 2026): everyone sees the picker and WhatsApp sending; only the staff Owner gets the buttons", async () => {
    const platform = { flags: { outbox_enabled: false }, picker: { enabled: true, daily_cap: 10, max_per_workspace: 1, today: 4 } };
    real("support", { "/v1/admin/telephony/stock": sampleStockJson(), "/v1/admin/platform/settings": platform });
    await draw(() => NumbersPage());
    const card = document.querySelector('[data-part="platform-switches"]') as HTMLElement;
    expect(card).toHaveTextContent("4 of 10 picked today (India day)");
    expect(card).toHaveTextContent("STOPPED: no WhatsApp message goes out");
    expect(card.querySelector("button")).toBeNull();
    cleanup();
    real("owner", { "/v1/admin/telephony/stock": sampleStockJson(), "/v1/admin/platform/settings": platform });
    await draw(() => NumbersPage());
    const mine = document.querySelector('[data-part="platform-switches"]') as HTMLElement;
    expect(mine.querySelector('[data-part="picker-switch"]')).toHaveTextContent("Turn the picker off");
    expect(mine.querySelector('[data-part="outbox-switch"]')).toHaveTextContent("Start WhatsApp sending again");
  });
  it("set and remove: owner only, checked first, the API's refusals as closed words", async () => {
    const form = { provider: "voicelink", kind: "did", label: "+919429492464", expiresOn: "2026-12-31", reason: "Renewed for a month" };
    real("finance", {});
    expect(await setExpiryAction(form)).toEqual({ ok: false, failure: "no_access" });
    expect(apiRequest).not.toHaveBeenCalled();
    expect(await setExpiryAction({ ...form, label: "<b>" })).toEqual({ ok: false, failure: "invalid" });
    real("owner", { "/v1/admin/provider-expiries": sampleExpiriesJson().items[0] });
    expect((await setExpiryAction(form)).ok).toBe(true);
    expect(apiRequest).toHaveBeenCalledWith("/v1/admin/provider-expiries", "tok", { method: "PUT", body: JSON.stringify({ provider: "voicelink", kind: "did", label: "+919429492464", expires_on: "2026-12-31", reason: "Renewed for a month" }) });
    real("owner", { "/v1/admin/provider-expiries": () => { throw new ApiRequestError(422, "validation_error", "x"); } });
    const bad = await setExpiryAction(form);
    expect(bad.ok ? null : bad.failure).toBe("invalid");
    real("owner", { [`/v1/admin/provider-expiries/${EID}/remove`]: { removed: true } });
    expect(await removeExpiryAction(EID, "Number given back")).toEqual({ ok: true, data: { removed: true } });
    expect(await removeExpiryAction(EID, "no")).toEqual({ ok: false, failure: "reason_required" });
    real("owner", {});
    const gone = await removeExpiryAction(EID, "Number given back");
    expect(gone.ok ? null : gone.failure).toBe("not_found");
  });
});

describe("the menu", () => {
  it("has Privacy (owner, support) and Numbers and channels (owner, support, finance)", async () => {
    const { NAV, navOpen } = await import("@/lib/staff/nav");
    const { activeNav } = await import("@/lib/staff/nav-active");
    expect(NAV.find((n) => n.key === "privacy")).toMatchObject({ label: "Privacy", href: "/staff/privacy" });
    expect(NAV.find((n) => n.key === "numbers")).toMatchObject({ label: "Numbers and channels", href: "/staff/numbers" });
    expect(["owner", "support", "finance", "viewer"].map((r) => navOpen("privacy", r))).toEqual([true, true, false, false]);
    expect(["owner", "support", "finance", "viewer"].map((r) => navOpen("numbers", r))).toEqual([true, true, true, false]);
    expect(activeNav(`/staff/privacy/${GID}`)).toBe("privacy");
  });
});
