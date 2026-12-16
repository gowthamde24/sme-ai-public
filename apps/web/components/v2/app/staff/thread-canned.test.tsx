import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const replyAction = vi.fn();
vi.mock("@/app/staff/actions", () => ({ replyAction: (...a: unknown[]) => replyAction(...a), statusAction: vi.fn(), assignAction: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: vi.fn() }));

import { parseCanned } from "@/lib/staff/inbox-source";
import { threadJson, ticketId } from "@/lib/staff/staff-fixtures";
import { parseThread } from "@/lib/staff/types";

import { TicketThreadView } from "./TicketThreadView";

const NOW = new Date("2026-11-14T06:00:00Z");
const thread = () => parseThread(threadJson(ticketId(1), NOW));
const CANNED = parseCanned({
  items: [
    { id: "c1", title: "Thanks, we will call", body: "Thank you, we will call you tomorrow.", archived: false },
    { id: "c2", title: "Old wording", body: "This one is archived.", archived: true },
    { id: "c3", title: "Number works now", body: "Your number answers calls again.", archived: false },
  ],
});

beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

describe("saved replies in the ticket's reply box (GET /v1/admin/support/canned)", () => {
  it("lists the saved replies that are not archived", () => {
    render(<TicketThreadView initial={thread()} myStaffId="staff-owner" canned={CANNED} />);
    const picker = screen.getByRole("combobox", { name: /Saved replies/ });
    const names = Array.from(picker.querySelectorAll("option")).map((o) => o.textContent);
    expect(names).toEqual(["Insert a saved reply…", "Thanks, we will call", "Number works now"]);
  });
  it("puts the reply's words in the box (after what is there) and sends nothing", () => {
    render(<TicketThreadView initial={thread()} myStaffId="staff-owner" canned={CANNED} />);
    const box = screen.getByRole("textbox") as HTMLTextAreaElement;
    const picker = screen.getByRole("combobox", { name: /Saved replies/ }) as HTMLSelectElement;
    fireEvent.change(picker, { target: { value: "c1" } });
    expect(box.value).toBe("Thank you, we will call you tomorrow.");
    fireEvent.change(picker, { target: { value: "c3" } });
    expect(box.value).toBe("Thank you, we will call you tomorrow.\n\nYour number answers calls again.");
    expect(picker.value).toBe(""); // ready to pick again
    expect(replyAction).not.toHaveBeenCalled();
  });
  it("no saved replies, no picker", () => {
    render(<TicketThreadView initial={thread()} myStaffId="staff-owner" />);
    expect(screen.queryByRole("combobox")).toBeNull();
  });
});
