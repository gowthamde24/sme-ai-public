import { describe, expect, it } from "vitest";

import { parseStatus } from "./business-kyc";

describe("The verification status from a newer API (C1, 18 Dec 2026): new words never break the screen", () => {
  it("pan_reused is a reason next to a verified state: the state stays verified and the reason is kept for its own line", () => {
    const s = parseStatus({ state: "verified", reason: "pan_reused" });
    expect(s.state).toBe("verified");
    expect(s.reason).toBe("pan_reused");
  });

  it("a reason word this screen does not know is dropped, never 'refused'", () => {
    expect(parseStatus({ state: "verified", reason: "something_new" }).reason).toBeNull();
  });

  it("an unknown state reads as in progress: never verified, never a screen that cannot open", () => {
    expect(parseStatus({ state: "something_new" }).state).toBe("in_progress");
  });

  it("a known reason is kept", () => {
    expect(parseStatus({ state: "stuck", reason: "pan_mismatch" }).reason).toBe("pan_mismatch");
  });
});
