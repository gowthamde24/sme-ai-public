import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it } from "vitest";

import { siteT } from "@/i18n/site";

import { V9Hdr } from "./generated";
import { NavMenu } from "./NavMenu";

afterEach(cleanup);
const LINKS = [
  { href: "#how", label: "How it works" },
  { href: "#pricing", label: "Pricing" },
  { href: "#contact", label: "Contact" },
];

describe("the header's menu button below 900 px (S1, 16 Dec 2026)", () => {
  it("is a disclosure: closed at first, says whether it is open, and holds the links", () => {
    render(<NavMenu label="Menu" links={LINKS} />);
    const button = screen.getByRole("button", { name: "Menu" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("link", { name: "Pricing" })).toBeNull(); // hidden
    fireEvent.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(screen.getAllByRole("link").map((a) => a.getAttribute("href"))).toEqual(["#how", "#pricing", "#contact"]);
    expect(document.activeElement).toBe(screen.getByRole("link", { name: "How it works" })); // the first link takes the focus
  });
  it("Escape closes it and gives the focus back to the button; a link or a click outside closes it", () => {
    render(<NavMenu label="Menu" links={LINKS} />);
    const button = screen.getByRole("button", { name: "Menu" });
    fireEvent.click(button);
    fireEvent.keyDown(document, { key: "Escape" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(document.activeElement).toBe(button);
    fireEvent.click(button);
    fireEvent.click(screen.getByRole("link", { name: "Pricing" }));
    expect(button).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(button);
    fireEvent.pointerDown(document.body);
    expect(button).toHaveAttribute("aria-expanded", "false");
  });
  it("the header carries it with the same links as the wide header, in the page's language", () => {
    const html = renderToStaticMarkup(<V9Hdr t={siteT("te")} lang="te" hrefs={{ te: "/te" }} />);
    expect(html).toContain('class="nav-menu-btn"');
    expect(html).toContain('aria-label="మెనూ"');
    expect(html).toMatch(/aria-expanded="false"/);
    const wide = [...html.matchAll(/<nav class="nav"[^>]*>(.*?)<\/nav>/g)][0]?.[1] ?? "";
    const narrow = html.slice(html.indexOf('class="nav-menu-panel"'));
    for (const href of [...wide.matchAll(/href="([^"]+)"/g)].map((m) => m[1])) expect(narrow).toContain(`href="${href}"`);
  });
});
