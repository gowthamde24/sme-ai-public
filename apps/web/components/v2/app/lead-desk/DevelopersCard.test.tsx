import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";

import { DevelopersCard } from "./DevelopersCard";

afterEach(cleanup);
const words = (lang: "en" | "te" | "hi" | "kn") => Object.fromEntries(Object.entries(appDict(lang) as Record<string, string>).filter(([k]) => k.startsWith("lsrc.dev.")));

describe("the For developers card on the Connectors page (owner, 5 Dec 2026: Developers is no menu row any more)", () => {
  it("is a labelled section with one link to the Developers page of the workspace", () => {
    render(<DevelopersCard words={words("en")} base="/app/tenants/T" />);
    expect(screen.getByRole("region", { name: "For developers" })).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "Open Developers" });
    expect(link).toHaveAttribute("href", "/app/tenants/T/developers");
    expect(link.className).toContain("min-h-11");
  });
  it("says it in te, hi and kn", () => {
    for (const lang of ["te", "hi", "kn"] as const) {
      cleanup();
      render(<DevelopersCard words={words(lang)} base="/app/tenants/T" />);
      const d = appDict(lang) as Record<string, string>;
      expect(screen.getByRole("link")).toHaveTextContent(d["lsrc.dev.open"]);
    }
  });
});
