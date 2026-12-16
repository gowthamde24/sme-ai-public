import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
const P = { showGrievanceContactAction: vi.fn(), grievanceStepAction: vi.fn(), waitlistRemoveAction: vi.fn() };
vi.mock("@/app/staff/privacy-actions", () => ({
  showGrievanceContactAction: (...a: unknown[]) => P.showGrievanceContactAction(...a),
  grievanceStepAction: (...a: unknown[]) => P.grievanceStepAction(...a),
  waitlistRemoveAction: (...a: unknown[]) => P.waitlistRemoveAction(...a),
}));
const N = { setExpiryAction: vi.fn(), removeExpiryAction: vi.fn() };
vi.mock("@/app/staff/numbers-actions", () => ({ setExpiryAction: (...a: unknown[]) => N.setExpiryAction(...a), removeExpiryAction: (...a: unknown[]) => N.removeExpiryAction(...a) }));

import { ExpiryForm, ExpiryRemove } from "./NumbersForms";
import { GrievanceStep, ShowContact, WaitlistRemove } from "./PrivacyForms";

const ID = "7d0c1a2b-0000-4000-8000-000000000001";
const type = (el: HTMLElement, value: string) => fireEvent.change(el, { target: { value } });
const assign = vi.fn();
beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal("location", { assign });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Show contact", () => {
  it("needs a reason, then shows the name and contact in clear", async () => {
    P.showGrievanceContactAction.mockResolvedValue({ ok: true, data: { name: "Ravi Kumar", contact: "ravi@example.test" } });
    render(<ShowContact id={ID} />);
    fireEvent.click(screen.getByRole("button", { name: "Show contact" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Say why, in 3 to 300 characters.");
    expect(P.showGrievanceContactAction).not.toHaveBeenCalled();
    type(screen.getByRole("textbox"), "To answer by e-mail");
    fireEvent.click(screen.getByRole("button", { name: "Show contact" }));
    expect(await screen.findByText("ravi@example.test")).toBeInTheDocument();
    expect(screen.getByText("Ravi Kumar")).toBeInTheDocument();
    expect(P.showGrievanceContactAction).toHaveBeenCalledWith(ID, "To answer by e-mail");
  });
  it("a session that ended goes to its own page", async () => {
    P.showGrievanceContactAction.mockResolvedValue({ ok: false, failure: "signed_out" });
    render(<ShowContact id={ID} />);
    type(screen.getByRole("textbox"), "To answer by e-mail");
    fireEvent.click(screen.getByRole("button", { name: "Show contact" }));
    await vi.waitFor(() => expect(assign).toHaveBeenCalledWith("/staff/signed-out"));
  });
});

describe("Record a step", () => {
  it("offers only the steps that can follow; a note is needed to close; then the page is read again", async () => {
    P.grievanceStepAction.mockResolvedValue({ ok: true, data: { changed: true } });
    render(<GrievanceStep id={ID} status="acknowledged" />);
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["In progress", "Resolved", "Rejected"]);
    type(screen.getByRole("combobox"), "resolved");
    fireEvent.click(screen.getByRole("button", { name: "Save step" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Write a note to close the request.");
    type(screen.getByRole("textbox"), "Answered by e-mail on 16 Dec");
    fireEvent.click(screen.getByRole("button", { name: "Save step" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Saved.");
    expect(P.grievanceStepAction).toHaveBeenCalledWith(ID, "resolved", "Answered by e-mail on 16 Dec");
    expect(refresh).toHaveBeenCalled();
  });
  it("409 step_not_possible in plain words; a closed request offers no step", async () => {
    P.grievanceStepAction.mockResolvedValue({ ok: false, failure: "step_not_possible" });
    render(<GrievanceStep id={ID} status="received" />);
    fireEvent.click(screen.getByRole("button", { name: "Save step" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("That step cannot follow the current one. A closed request stays closed.");
    cleanup();
    render(<GrievanceStep id={ID} status="rejected" />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText(/A closed request stays closed/)).toBeInTheDocument();
  });
});

describe("Remove from the waitlist (owner)", () => {
  it("sends the contact and the reason; zero is said plainly", async () => {
    P.waitlistRemoveAction.mockResolvedValue({ ok: true, data: { removed: 0 } });
    render(<WaitlistRemove />);
    const [contact, reason] = screen.getAllByRole("textbox");
    type(contact!, "a@b.in");
    type(reason!, "They asked on the form");
    fireEvent.click(screen.getByRole("button", { name: "Remove" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Nobody on the waitlist matched. Nothing was removed.");
    expect(P.waitlistRemoveAction).toHaveBeenCalledWith("a@b.in", "They asked on the form");
  });
  it("a refusal in plain words", async () => {
    P.waitlistRemoveAction.mockResolvedValue({ ok: false, failure: "no_access" });
    render(<WaitlistRemove />);
    const [contact, reason] = screen.getAllByRole("textbox");
    type(contact!, "a@b.in");
    type(reason!, "They asked");
    fireEvent.click(screen.getByRole("button", { name: "Remove" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Your role cannot do that.");
  });
});

describe("Expiry dates (owner)", () => {
  it("the form is checked first, then sent; the page is read again", async () => {
    N.setExpiryAction.mockResolvedValue({ ok: true, data: {} });
    const { container } = render(<ExpiryForm />);
    fireEvent.click(screen.getByRole("button", { name: "Save date" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Fill in every field");
    const [label, reason] = screen.getAllByRole("textbox");
    type(label!, "+919429492464");
    type(container.querySelector('input[type="date"]') as HTMLElement, "2026-12-31");
    type(reason!, "Renewed for a month");
    fireEvent.click(screen.getByRole("button", { name: "Save date" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Saved.");
    expect(N.setExpiryAction).toHaveBeenCalledWith({ provider: "voicelink", kind: "did", label: "+919429492464", expiresOn: "2026-12-31", reason: "Renewed for a month" });
    expect(refresh).toHaveBeenCalled();
  });
  it("a refusal from the API in plain words", async () => {
    N.setExpiryAction.mockResolvedValue({ ok: false, failure: "invalid" });
    const { container } = render(<ExpiryForm />);
    const [label, reason] = screen.getAllByRole("textbox");
    type(label!, "x");
    type(container.querySelector('input[type="date"]') as HTMLElement, "1990-01-01");
    type(reason!, "Old date");
    fireEvent.click(screen.getByRole("button", { name: "Save date" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("a date not more than a year past");
  });
  it("Remove asks for a reason in place, then removes", async () => {
    N.removeExpiryAction.mockResolvedValue({ ok: true, data: { removed: true } });
    render(<ExpiryRemove id="5e0c1a2b-0000-4000-8000-000000000001" label="+919429492464" />);
    fireEvent.click(screen.getByRole("button", { name: "Remove +919429492464" }));
    fireEvent.click(screen.getByRole("button", { name: "Remove this date" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Write a reason of 3 to 300 characters.");
    type(screen.getByRole("textbox"), "Number given back");
    fireEvent.click(screen.getByRole("button", { name: "Remove this date" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Removed.");
    expect(N.removeExpiryAction).toHaveBeenCalledWith("5e0c1a2b-0000-4000-8000-000000000001", "Number given back");
  });
});
