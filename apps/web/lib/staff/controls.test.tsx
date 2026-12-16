import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

const controlAction = vi.fn();
vi.mock("@/app/staff/control-actions", () => ({ controlAction: (...a: unknown[]) => controlAction(...a) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/staff" }));
// the dialog is its own chunk in the page (control-dialog.tsx); here it is there at once
vi.mock("next/dynamic", async () => { const m = await import("@/components/v2/app/staff/control-dialog"); return { default: () => m.ControlDialog }; });

import { BusinessControls } from "@/components/v2/app/staff/BusinessControls";
import { ControlButton } from "@/components/v2/app/staff/ControlButton";
import { TeamList } from "@/components/v2/app/staff/TeamList";

import { parseControls, parseStaff, SAMPLE_STAFF_JSON, sampleControl, sampleControlsJson } from "./controls";

const T = "00000000-0000-4000-8000-000000000001";
const reason = (text = "The owner asked on the phone", confirm?: string) => ({ code: "customer_asked", text, ...(confirm !== undefined ? { confirm } : {}) });
const errOf = (run: () => unknown) => {
  try {
    run();
    return null;
  } catch (e) {
    return (e as { code?: string }).code ?? "thrown";
  }
};
afterEach(() => {
  cleanup();
  controlAction.mockReset();
});

describe("the controls answer (C1's admin-console-plus.md)", () => {
  it("reads {controls, people} and a bare controls answer", () => {
    const c = parseControls(sampleControlsJson(T, "Sample Bricks"));
    expect(c.name).toBe("Sample Bricks");
    expect(c.people).toHaveLength(2);
    expect(c.effective.callMinutes).toBe(1500);
    expect(parseControls(sampleControlsJson(T).controls).people).toEqual([]);
    expect(() => parseControls({ controls: { ...sampleControlsJson(T).controls, effective: "x" } })).toThrow(/effective/);
  });
  it("the staff list", () => {
    expect(parseStaff(SAMPLE_STAFF_JSON).map((s) => s.role)).toEqual(["owner", "support", "viewer"]);
  });
});

describe("the sample refuses what the API refuses", () => {
  const name = () => "Sample Bricks";
  it("roles: the owner only, except a status (owner and support)", () => {
    expect(errOf(() => sampleControl({ kind: "limits", tenantId: T, limits: { callMinutes: 10, lines: null, leadFinderPerMonth: null } }, reason(), "support", name))).toBe("forbidden");
    expect(errOf(() => sampleControl({ kind: "early_status", id: T, status: "reached" }, { code: "", text: "" }, "support", name))).toBeNull();
    expect(errOf(() => sampleControl({ kind: "early_status", id: T, status: "reached" }, { code: "", text: "" }, "viewer", name))).toBe("forbidden");
  });
  it("words always, 20 characters to archive, and the typed confirmation", () => {
    expect(errOf(() => sampleControl({ kind: "restore", tenantId: T }, reason("ok"), "owner", name))).toBe("reason_required");
    expect(errOf(() => sampleControl({ kind: "archive", tenantId: T }, reason("too short", "Sample Bricks"), "owner", name))).toBe("reason_required");
    expect(errOf(() => sampleControl({ kind: "archive", tenantId: T }, reason("The shop closed down for good, owner asked", "Sample bricks"), "owner", name))).toBe("confirm_mismatch");
    expect(sampleControl({ kind: "archive", tenantId: T }, reason("The shop closed down for good, owner asked", "Sample Bricks"), "owner", name).controls?.archived).toBe(true);
    expect(errOf(() => sampleControl({ kind: "reset_two_step", tenantId: T, userId: T }, reason(undefined, "reset"), "owner", name))).toBe("confirm_mismatch");
    expect(errOf(() => sampleControl({ kind: "number_rent", on: false }, reason(undefined, "RENT"), "owner", name))).toBeNull();
  });
  it("the real-data door opens only with four references like adr:0014", () => {
    const refs = { erasure: "adr:0014", hosting: "adr:0015", dpdpReview: "adr:0016", restoreDrill: "nope" };
    expect(errOf(() => sampleControl({ kind: "real_data", tenantId: T, on: true, refs }, reason(undefined, "Sample Bricks"), "owner", name))).toBe("validation_error");
    expect(sampleControl({ kind: "real_data", tenantId: T, on: true, refs: { ...refs, restoreDrill: "drill:2026-12" } }, reason(undefined, "Sample Bricks"), "owner", name).controls?.realDataOn).toBe(true);
  });
});

describe("the request check of the server action", () => {
  it("passes only what the screen could have made", async () => {
    vi.resetModules();
    vi.doUnmock("@/app/staff/control-actions");
    const { checkRequest } = await import("@/app/staff/control-actions");
    expect(await checkRequest({ kind: "limits", tenantId: T, limits: { callMinutes: 600, lines: null, leadFinderPerMonth: null } })).not.toBeNull();
    expect(await checkRequest({ kind: "limits", tenantId: T, limits: { callMinutes: -1, lines: null, leadFinderPerMonth: null } })).toBeNull();
    expect(await checkRequest({ kind: "billing_exempt", tenantId: "not-a-uuid", exempt: true })).toBeNull();
    expect(await checkRequest({ kind: "staff_invite", email: "a@b.in", name: "", role: "support" })).toBeNull();
    expect(await checkRequest({ kind: "staff_invite", email: "a@b.in", name: "Anu", role: "owner" })).toBeNull(); // owner only in the terminal
    expect(await checkRequest({ kind: "early_status", id: T, status: "won" })).toBeNull();
    expect(await checkRequest({ kind: "drop_database" })).toBeNull();
  });
});

describe("the panel and the Team page", () => {
  it("the owner gets buttons, support the state only", () => {
    const c = parseControls(sampleControlsJson(T, "Sample Bricks"));
    const owner = renderToStaticMarkup(<BusinessControls c={c} owner />);
    for (const part of ["billing-exempt", "limits-edit", "archive", "real-data-close", "number-rent-switch", "reset-two-step"]) expect(owner).toContain(`data-part="${part}"`);
    const support = renderToStaticMarkup(<BusinessControls c={c} owner={false} />);
    expect(support).not.toContain("<button");
    expect(support).toContain("Only the owner can change these.");
  });
  it("Team: never a Remove for yourself or the owner", () => {
    const staff = parseStaff(SAMPLE_STAFF_JSON);
    const html = renderToStaticMarkup(<TeamList staff={staff} meId={staff[0]!.staffId} />);
    expect(html.match(/data-part="remove"/g)).toHaveLength(2);
    expect(html).toContain("Terminal only, on purpose");
  });
});

describe("the dialog", () => {
  it("checks the typed confirmation before sending; asks for no code (owner 14 Dec 2026): a stray second_confirm_required says to sign in again, and the retry is the SAME request", async () => {
    render(<ControlButton label="Archive" title="Archive" request={{ kind: "archive", tenantId: T }} confirm="Sample Bricks" minWords={20} />);
    fireEvent.click(screen.getByRole("button", { name: "Archive" }));
    fireEvent.click(screen.getByLabelText("The business asked me to look"));
    fireEvent.change(screen.getByLabelText(/Say what happened/), { target: { value: "The shop closed down for good, owner asked" } });
    fireEvent.change(screen.getByLabelText("Type Sample Bricks to confirm"), { target: { value: "sample bricks" } });
    fireEvent.submit(screen.getByRole("dialog").querySelector("form")!);
    expect(await screen.findByRole("alert")).toHaveTextContent("does not match");
    expect(controlAction).not.toHaveBeenCalled();
    controlAction.mockResolvedValueOnce({ ok: false, failure: "second_confirm_required" }).mockResolvedValueOnce({ ok: true, data: { controls: null } });
    fireEvent.change(screen.getByLabelText("Type Sample Bricks to confirm"), { target: { value: "Sample Bricks" } });
    fireEvent.submit(screen.getByRole("dialog").querySelector("form")!);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Sign in to the console again, then try once more."));
    expect(screen.queryByLabelText("6-digit code")).toBeNull();
    expect(screen.getByRole("dialog")).not.toHaveTextContent(/authenticator/i);
    fireEvent.submit(screen.getByRole("dialog").querySelector("form")!);
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("audit trail"));
    expect(controlAction).toHaveBeenCalledTimes(2);
    expect(controlAction.mock.calls[1]).toEqual(controlAction.mock.calls[0]);
  });
  it("says a refusal in plain words", async () => {
    controlAction.mockResolvedValue({ ok: false, failure: "no_login_yet" });
    render(<ControlButton label="Add a person" title="Add a person" request={{ kind: "staff_invite" }} fields="invite" />);
    fireEvent.click(screen.getByRole("button", { name: "Add a person" }));
    fireEvent.change(screen.getByLabelText("Their name"), { target: { value: "Anu" } });
    fireEvent.change(screen.getByLabelText(/Their e-mail address/), { target: { value: "anu@example.test" } });
    fireEvent.click(screen.getByLabelText("A support ticket"));
    fireEvent.change(screen.getByLabelText(/Say what happened/), { target: { value: "New support hire" } });
    fireEvent.submit(screen.getByRole("dialog").querySelector("form")!);
    expect(await screen.findByRole("alert")).toHaveTextContent("Create the login first in Supabase");
    expect(controlAction.mock.calls[0]![0]).toMatchObject({ kind: "staff_invite", email: "anu@example.test", name: "Anu", role: "support" });
  });
});
