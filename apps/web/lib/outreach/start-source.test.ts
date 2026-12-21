import { describe, expect, it } from "vitest";

import { startSource } from "./start-source";
import { RULE_SOURCES, WRITTEN_SOURCES } from "./types";

describe("the source a rule from a plan starts with", () => {
  it("the plan's own, else a connected one, else the website form", () => {
    expect(startSource("indiamart", ["website_form"], [])).toBe("indiamart");
    expect(startSource(null, ["meta_lead_ads", "website_form"], [])).toBe("meta_lead_ads");
    expect(startSource(null, [], [])).toBe("website_form");
  });
  it("never one that has a rule already: the press would fail", () => {
    expect(startSource("meta_lead_ads", ["meta_lead_ads", "indiamart"], ["meta_lead_ads"])).toBe("indiamart");
    expect(startSource(null, [], ["website_form"])).toBe("meta_lead_ads");
  });
  it("the sources whose leads asked in writing: Google ads, forwarded e-mail and click-to-WhatsApp are, the shop's own webhook and sheet are not", () => {
    for (const s of ["google_ads", "email_forward", "click_to_whatsapp", "website_form"] as const) expect(WRITTEN_SOURCES).toContain(s);
    for (const s of ["webhook", "google_sheet"] as const) {
      expect(WRITTEN_SOURCES).not.toContain(s);
      expect(RULE_SOURCES).toContain(s);
    }
  });
  it("every source has one: the plan's choice stays, the form says why", () => expect(startSource("indiamart", [], [...WRITTEN_SOURCES])).toBe("indiamart"));
});
