import { beforeEach, describe, expect, it, vi } from "vitest";

const access = vi.fn();
vi.mock("@/lib/api/billing-access", () => ({ getBillingAccess: (...a: unknown[]) => access(...a) }));

import { schoolMessagesEnabled, schoolMessagesMode } from "./school-messages";

beforeEach(() => access.mockReset());

describe("Messages to parents, per business (SCHOOL_MESSAGES_SCREENS)", () => {
  it("the modes: unset and anything else is off; demo; 1 and mock are on", () => {
    expect(schoolMessagesMode(undefined)).toBe("off");
    expect(schoolMessagesMode("")).toBe("off");
    expect(schoolMessagesMode("0")).toBe("off");
    expect(schoolMessagesMode("demo")).toBe("demo");
    expect(schoolMessagesMode("1")).toBe("on");
    expect(schoolMessagesMode("mock")).toBe("on");
  });
  it("off: nobody, and nothing is read; 1: everybody, and nothing is read", async () => {
    expect(await schoolMessagesEnabled("tok", "t", undefined)).toBe(false);
    expect(await schoolMessagesEnabled("tok", "t", "1")).toBe(true);
    expect(access).not.toHaveBeenCalled();
  });
  it("demo: only a business the API says is a demo business; a real one, or one that cannot be read, gets the older pages", async () => {
    access.mockResolvedValueOnce({ readOnly: false, demo: true });
    expect(await schoolMessagesEnabled("tok", "t", "demo")).toBe(true);
    access.mockResolvedValueOnce({ readOnly: false, demo: false });
    expect(await schoolMessagesEnabled("tok", "t", "demo")).toBe(false);
    access.mockResolvedValueOnce({ readOnly: false }); // (no demo word at all)
    expect(await schoolMessagesEnabled("tok", "t", "demo")).toBe(false);
    access.mockRejectedValueOnce(new Error("down"));
    expect(await schoolMessagesEnabled("tok", "t", "demo")).toBe(false);
    expect(access).toHaveBeenCalledWith("tok", "t");
  });
});
