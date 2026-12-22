import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const openAccessAction = vi.fn();
const askOwnerAction = vi.fn();
vi.mock("@/app/staff/actions", () => ({
  openAccessAction: (...a: unknown[]) => openAccessAction(...a),
  askOwnerAction: (...a: unknown[]) => askOwnerAction(...a),
}));

import { ApiContractError } from "@/lib/api/client";
import { askReasonOf } from "@/lib/staff/reasons";
import { parseAccessAsk } from "@/lib/staff/types";

import { AskOwner } from "./AskOwner";
import { ReasonDialog } from "./ReasonDialog";

const ID = "00000000-0000-4000-8000-000000000003";
const REQ = "5a1f0c2e-1111-4222-8333-944455556666";
const asked = (createdAt: string) => ({ ok: true, data: { requested: true, id: REQ, state: "open", createdAt, expiresAt: "2026-12-17T09:15:00Z" } });

afterEach(cleanup);
beforeEach(() => vi.clearAllMocks());

describe("the answer of POST /v1/admin/businesses/{id}/access-request (C1, 16 Dec 2026)", () => {
  it("reads an open request and 'not required', nulls included as the API sends them", () => {
    expect(parseAccessAsk({ requested: true, reason: null, id: REQ, state: "open", created_at: "2026-12-16T09:15:00Z", expires_at: "2026-12-17T09:15:00Z" })).toEqual({ requested: true, id: REQ, state: "open", createdAt: "2026-12-16T09:15:00Z", expiresAt: "2026-12-17T09:15:00Z" });
    expect(parseAccessAsk({ requested: false, reason: "not_required", id: null, state: null, created_at: null, expires_at: null })).toEqual({ requested: false, reason: "not_required" });
  });
  it("refuses any other shape", () => {
    const good = { requested: true, id: REQ, state: "open", created_at: "2026-12-16T09:15:00Z", expires_at: "2026-12-17T09:15:00Z" };
    for (const broken of [null, [], {}, { ...good, requested: "yes" }, { ...good, state: "closed" }, { ...good, id: undefined }, { ...good, expires_at: "tomorrow" }, { requested: false }, { requested: false, reason: "busy" }]) {
      expect(() => parseAccessAsk(broken), JSON.stringify(broken)).toThrow(ApiContractError);
    }
  });
  it("the words sent are the chosen reason and the note (the Owner reads them)", () => {
    expect(askReasonOf("support_ticket", "")).toBe("A support ticket");
    expect(askReasonOf("customer_asked", "  they rang about calls ")).toBe("The business asked me to look: they rang about calls");
    expect(askReasonOf("other", " check the menu ")).toBe("check the menu");
    expect(askReasonOf("junk", "x")).toBe("");
    expect(askReasonOf("support_ticket", "y".repeat(400))).toHaveLength(300);
  });
});

describe("Ask the owner", () => {
  it("appears in the reason box only after 409 owner_ok_required, and sends the reason", async () => {
    vi.spyOn(Date, "now").mockReturnValue(Date.parse("2026-12-16T09:15:20Z"));
    openAccessAction.mockResolvedValue({ ok: false, failure: "owner_ok_required" });
    askOwnerAction.mockResolvedValue(asked("2026-12-16T09:15:00Z"));
    render(<ReasonDialog tenantId={ID} name="Meenakshi Silks" onClose={vi.fn()} />);
    expect(screen.queryByRole("button", { name: "Ask the owner" })).toBeNull();
    fireEvent.click(screen.getByRole("radio", { name: "A support ticket" }));
    fireEvent.change(screen.getByRole("textbox", { name: "What for?" }), { target: { value: "ticket 1042" } });
    fireEvent.click(screen.getByRole("button", { name: "Open read-only view" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The business owner must approve support access first.");
    fireEvent.click(screen.getByRole("button", { name: "Ask the owner" }));
    const status = await screen.findByRole("status");
    expect(askOwnerAction).toHaveBeenCalledWith(ID, "A support ticket: ticket 1042");
    expect(status).toHaveTextContent("Asked. The owner sees it on Today and in Settings > Privacy. It ends by itself at 17 Dec, 2:45 pm India time. After they allow, open the business again (30 minutes).");
    expect(status).not.toHaveTextContent("same request");
    // pressing again answers the same open request: it says so. Wait until the first ask has finished (the button is enabled again): on a busy CI runner the second press
    // used to land while the first was still pending, was ignored, and the 1 s wait ran out (16 Dec 2026, after 20:00 UTC).
    await waitFor(() => expect(screen.getByRole("button", { name: "Ask the owner" })).toBeEnabled(), { timeout: 5000 });
    fireEvent.click(screen.getByRole("button", { name: "Ask the owner" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("You already asked: this is the same open request (asked 16 Dec, 2:45 pm India time)."), { timeout: 5000 });
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    vi.restoreAllMocks();
  });
  it("an open request asked earlier says it is the same one", async () => {
    vi.spyOn(Date, "now").mockReturnValue(Date.parse("2026-12-16T11:00:00Z"));
    askOwnerAction.mockResolvedValue(asked("2026-12-16T09:15:00Z"));
    render(<AskOwner tenantId={ID} reason={null} />);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "  calls are not answered " } });
    fireEvent.click(screen.getByRole("button", { name: "Ask the owner" }));
    expect(await screen.findByRole("status")).toHaveTextContent("You already asked: this is the same open request");
    expect(askOwnerAction).toHaveBeenCalledWith(ID, "calls are not answered");
    vi.restoreAllMocks();
  });
  it("needs 3 to 300 characters before it sends anything", () => {
    render(<AskOwner tenantId={ID} reason={null} />);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: " a " } });
    fireEvent.click(screen.getByRole("button", { name: "Ask the owner" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Say what for, in 3 to 300 characters. The owner reads it.");
    expect(askOwnerAction).not.toHaveBeenCalled();
  });
  it("a business that does not need asking says to open it as usual", async () => {
    askOwnerAction.mockResolvedValue({ ok: true, data: { requested: false, reason: "not_required" } });
    render(<AskOwner tenantId={ID} reason="A support ticket" />);
    fireEvent.click(screen.getByRole("button", { name: "Ask the owner" }));
    expect(await screen.findByRole("status")).toHaveTextContent("This business does not need to be asked. Open it with a reason as usual.");
  });
  it.each([
    ["reason_required", "Say what for, in 3 to 300 characters. The owner reads it."],
    ["no_access", "You do not have access to ask for this business."],
    ["not_found", "This business was not found, or asking the owner is not switched on yet."],
    ["signed_out", "Your staff session ended. Sign in again, then ask."],
    ["unavailable", "Could not ask the owner. Try again."],
  ])("says %s in plain words", async (failure, words) => {
    askOwnerAction.mockResolvedValue({ ok: false, failure });
    render(<AskOwner tenantId={ID} reason="A support ticket" />);
    fireEvent.click(screen.getByRole("button", { name: "Ask the owner" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(words);
  });
});
