import { describe, expect, it } from "vitest";

import { practiceStartLanguage } from "./business-language";

describe("where a practice starts (owner, 24 Dec 2026)", () => {
  it("in the phone line's language, even when the business lists another first", () => {
    expect(practiceStartLanguage("te", "en")).toBe("te");
    expect(practiceStartLanguage("kn", "te")).toBe("kn");
  });
  it("without a line language (an older API, or no phone side): the business's own, as before", () => {
    expect(practiceStartLanguage(undefined, "te")).toBe("te");
    expect(practiceStartLanguage(null, "hi")).toBe("hi");
    expect(practiceStartLanguage(null, null)).toBeNull();
  });
});
