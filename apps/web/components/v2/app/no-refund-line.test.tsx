import fs from "node:fs";
import path from "node:path";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { wordsFor } from "@/i18n/app-words";

import { NoRefundLine } from "./NoRefundLine";

afterEach(cleanup);

describe("under every button that pays (owner's refund policy, 30 Nov 2026)", () => {
  it("says the rule and links the policy in a new tab, so the payment on the screen is not lost", () => {
    render(<NoRefundLine words={wordsFor("en", ["pay."])} />);
    expect(screen.getByText(/Payments are non-refundable\./)).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "See the refund policy." });
    expect(link).toHaveAttribute("href", "/refunds");
    expect(link).toHaveAttribute("target", "_blank");
  });
  it("is drawn by each screen that starts a payment, and the page that feeds it loads its words", () => {
    const read = (f: string) => fs.readFileSync(path.resolve(__dirname, "../../..", f), "utf8");
    for (const f of ["components/v2/app/credits/AddCredits.tsx", "components/v2/app/credits/PlanCard.tsx", "components/v2/app/billing/TopupSheet.tsx", "components/v2/app/plan/PlanPicker.tsx"]) expect(read(f), f).toContain("<NoRefundLine ");
    for (const f of ["app/app/tenants/[tenantId]/billing/page.tsx", "app/app/tenants/[tenantId]/plans/page.tsx", "app/app/tenants/[tenantId]/settings/all/page.tsx"]) expect(read(f), f).toContain('"pay."');
  });
});
