import { describe, expect, it } from "vitest";

describe("start_not_free (#1735, 23 Dec)", () => {
  it("is a known word with its own plain sentence in every language", async () => {
    const { appDict } = await import("@/i18n/app");
    const { refusedText, REFUSED_REASONS } = await import("./test-call");
    expect(REFUSED_REASONS).toContain("start_not_free");
    expect(refusedText(appDict("en") as Record<string, string>, "start_not_free")).toBe("The call could not be started just now, so nobody was called. Try again in a minute.");
    for (const l of ["te", "hi", "kn"] as const) expect(refusedText(appDict(l) as Record<string, string>, "start_not_free")).not.toBe("");
  });
});
