import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";

import { BackTop } from "./BackTop";

afterEach(cleanup);
const words = (lang: "en" | "te" | "hi" | "kn") => Object.fromEntries(Object.entries(appDict(lang) as Record<string, string>).filter(([k]) => k.startsWith("bk.")));

describe("BackTop", () => {
  it("a named sub-page gets '← Back to <parent>' at the top: a real link in a labelled nav, with the arrow hidden from a screen reader", () => {
    render(<BackTop path="/settings/business" base="/app/tenants/T" words={words("en")} />);
    const nav = screen.getByRole("navigation", { name: "Back" });
    const link = screen.getByRole("link", { name: "Back to Settings" });
    expect(nav).toContainElement(link);
    expect(link).toHaveAttribute("href", "/app/tenants/T/settings");
    expect(link.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
    expect(link.className).toContain("min-h-11");
  });
  it("says it in te, hi and kn", () => {
    for (const lang of ["te", "hi", "kn"] as const) {
      cleanup();
      render(<BackTop path="/jobs/new" base="/app/tenants/T" words={words(lang)} />);
      const d = appDict(lang) as Record<string, string>;
      expect(screen.getByRole("link")).toHaveTextContent(d["bk.to"].replace("{name}", d["bk.n.jobs"]));
    }
  });
  it("draws nothing for a top-level page or for a page that has its own back link", () => {
    const { container } = render(<BackTop path="/leads" base="/app/tenants/T" words={words("en")} />);
    expect(container).toBeEmptyDOMElement();
    render(<BackTop path="/catalogue/new" base="/app/tenants/T" words={words("en")} />);
    expect(screen.queryByRole("link")).toBeNull();
  });
});
