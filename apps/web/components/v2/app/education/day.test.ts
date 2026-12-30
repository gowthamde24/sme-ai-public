import { describe, expect, it } from "vitest";

import { eduDay } from "./day";

describe("a day on the education pages", () => {
  it("is written like every other page of the app, in the person's language, never as 2026-06-01", () => {
    expect(eduDay({ "vi.lang.code": "en" }, "2026-06-01")).toBe("1 Jun 2026");
    expect(eduDay({}, "2026-12-30")).toBe("30 Dec 2026");
    expect(eduDay({ "vi.lang.code": "te" }, "2026-06-01")).toBe("1 జూన్ 2026");
    expect(eduDay({ "vi.lang.code": "hi" }, "2026-06-01")).toBe("1 जून 2026");
    expect(eduDay({ "vi.lang.code": "kn" }, "2026-06-01")).toBe("1 ಜೂನ್ 2026");
  });
  it("keeps a time of day off, and returns anything that is not a day as it is", () => {
    expect(eduDay({}, "2026-06-01T10:00:00Z")).toBe("1 Jun 2026");
    expect(eduDay({}, "soon")).toBe("soon");
    expect(eduDay({}, null)).toBe("");
  });
});
