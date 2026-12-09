import { describe, expect, it } from "vitest";

import site from "@/i18n/strings/site.json";

type Entry = { en: string; te: string; hi: string; kn: string };
const S = site as unknown as Record<string, Entry>;

describe("the public site words that slipped on 9 Dec 2026", () => {
  it("the greeting at the top of the home page is each page's own word, not the Telugu one", () => {
    expect(S["v9.hero.1"].hi).toMatch(/^नमस्कार · /);
    expect(S["v9.hero.1"].kn).toMatch(/^ನಮಸ್ಕಾರ · /);
    expect(S["v9.hero.1"].te).toMatch(/^నమస్కారం · /);
    expect(S["v9.hero.1"].hi).not.toMatch(/[ఀ-౿]/);
    expect(S["v9.hero.1"].kn).not.toMatch(/[ఀ-౿]/);
  });
  it("Telugu names the plans Pay as you go and Business in Telugu letters, like Hindi and Kannada do (not English words)", () => {
    for (const key of ["v9.finder.17", "v9.finder.21", "v9.pricing.4", "h2.plans.ld", "meta.pricing.description", "pp.hint"]) {
      expect(S[key].te, key).not.toMatch(/Pay as you go|Business/);
    }
    expect(S["v9.finder.17"].te).toBe("పే యాజ్ యు గో");
    expect(S["v9.finder.21"].te).toBe("బిజినెస్");
  });
});
