import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const getLang = vi.fn(async () => "en");
vi.mock("@/i18n/get-lang", () => ({ getLang: () => getLang() }));
const email = vi.fn(async (): Promise<string | null> => null);
vi.mock("@/lib/auth/session", () => ({ emailIfSignedIn: () => email() }));

import NotFound from "./not-found";

describe("not-found page", () => {
  it("is generic: says nothing about workspaces, ids or permissions, and has one way out", async () => {
    const { container } = render(await NotFound());
    expect(screen.getByRole("heading", { name: "Not found" })).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/permission|member|forbidden|exist|tenant|workspace id/i);
    expect(screen.getByRole("link", { name: /back to your workspaces/i })).toHaveAttribute("href", "/app");
  });
  it("is drawn in the app's look, with the owl, and in the person's language", async () => {
    const { container } = render(await NotFound());
    expect(container.querySelector('[data-ui="v2"] [data-orb]')).not.toBeNull();
    expect(screen.getByRole("link").className).toContain("min-h-12");
    getLang.mockResolvedValueOnce("te");
    document.body.innerHTML = "";
    render(await NotFound());
    expect(screen.getByRole("heading", { level: 1 }).textContent).not.toBe("Not found");
  });
  it("says which account is signed in, so a person with two accounts knows to switch; nothing about the page itself (app audit 22 Dec, item 52)", async () => {
    document.body.innerHTML = "";
    email.mockResolvedValueOnce("owner@example.test");
    const { container } = render(await NotFound());
    expect(container).toHaveTextContent("We could not open this page with this account.");
    expect(container).toHaveTextContent("Signed in as owner@example.test.");
    expect(container.textContent).not.toMatch(/permission|member|forbidden|exist|tenant|workspace id/i);
  });
});
