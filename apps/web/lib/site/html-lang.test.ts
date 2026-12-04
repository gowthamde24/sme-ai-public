import { describe, expect, it } from "vitest";

import { htmlLangFor } from "./html-lang";

describe("htmlLangFor", () => {
  it("reads the language from the address prefix", () => {
    expect(htmlLangFor("/te")).toBe("te");
    expect(htmlLangFor("/te/pricing")).toBe("te");
    expect(htmlLangFor("/hi/help/languages?x=1")).toBe("hi");
    expect(htmlLangFor("/kn?x=1")).toBe("kn");
    expect(htmlLangFor("/ta/contact")).toBe("ta");
  });
  it("is English for English pages, the app, and look-alike words", () => {
    for (const p of ["/", "/pricing", "/app/tenants/x", "/login", "/terms", "/tech", "/hindi", "/kn-x", null, undefined, ""]) expect(htmlLangFor(p as string | null | undefined)).toBe("en");
  });
});
