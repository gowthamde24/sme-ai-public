import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { hasForm } from "./has-form";

const PAGES = readFileSync(resolve(__dirname, "pages.tsx"), "utf8");

describe("the Change button of a campaign", () => {
  it("is not offered for an offer while offer screens are off", () => {
    expect(hasForm("offer", "off")).toBe(false);
    expect(hasForm("offer", "on")).toBe(true);
    expect(hasForm("payment_reminder", "off")).toBe(true);
  });
  it("and the form page asks the same question", () => {
    expect(PAGES).toContain('canEdit={canEdit && hasForm(campaign.kind, offerScreens())}');
    expect(PAGES).toContain('if (!hasForm("offer", offerScreens())) notFound();');
  });
});
