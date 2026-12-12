import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { siteT } from "@/i18n/site";
import { PLAN_FACTS } from "@/lib/site/plans";

import { MinutesBilled, PlanCompare, compareRows } from "./PlanDetails";

/** The detailed pricing page (owner, 26 Nov 2026): every number in the comparison comes from lib/site/plans.ts (the one source), and the page states only billing rules that are true today (docs/contracts/call-billing.md). */
afterEach(cleanup);

describe("what the plan includes (one plan since 11 Dec 2026)", () => {
  const t = siteT("en");
  it("has one row for each thing, with the numbers of PLAN_FACTS", () => {
    const rows = Object.fromEntries(compareRows(t).map((r) => [r.id, r.value]));
    expect(rows.xnumber).toContain(`${PLAN_FACTS.extraNumber} credits a month each`);
    expect(rows.xline).toBe(`${PLAN_FACTS.extraLine} credits a month each`);
    expect(rows.line).toBe("Included with the number");
    expect(JSON.stringify(rows)).not.toMatch(/1 included|500 minutes|Priority/);
  });
  it("is one list, the same on a phone and a laptop: no table, no second plan, no sideways scroll", () => {
    const { container } = render(<PlanCompare t={t} />);
    expect(container.querySelector("table")).toBeNull();
    expect(container.querySelectorAll("[data-row]")).toHaveLength(compareRows(t).length);
    expect(container.textContent).not.toMatch(/\bPro\b|Business ₹/);
  });
  it("is worded in Telugu with the same numbers", () => {
    const rows = Object.fromEntries(compareRows(siteT("te")).map((r) => [r.id, r.value]));
    expect(rows.xline).toContain(`${PLAN_FACTS.extraLine}`);
  });
});

describe("how minutes are billed", () => {
  it("says only what is true: 30-second blocks, nobody-answers free, the same rate both ways, testing free, GST on credits, and no free-credit offer while sign-up is closed", () => {
    const { container } = render(<MinutesBilled t={siteT("en")} lang="en" />);
    const text = container.textContent ?? "";
    expect(text).toContain("every 30 seconds");
    expect(text).toContain("nobody answers cost nothing");
    expect(text).toContain("cost the same as calls we make for you");
    expect(text).toContain("Testing is free");
    expect(text).toContain("18% GST is added when you add credits, not on each call");
    expect(text).not.toMatch(/free start|sign up with your e-mail|verify your phone|90 days/i);
    expect(text).not.toMatch(/never expire|14 days|unlimited/i);
    expect(container.querySelector("a")?.getAttribute("href")).toMatch(/refunds/);
  });
});
