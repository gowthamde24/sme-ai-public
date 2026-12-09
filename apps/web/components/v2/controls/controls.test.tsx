import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const push = vi.fn();
const assign = vi.fn();
const reload = vi.fn();
/** jsdom cannot move to another page, so the address bar is a stand-in. */
const stubLocation = (pathname: string) => vi.stubGlobal("location", { pathname, search: "", protocol: "http:", href: `http://localhost${pathname}`, assign, reload });
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push }) }));

import { LangSelect } from "@/components/v2/controls/LangSelect";
import { SiteLangSelect } from "@/components/v2/controls/SiteLangSelect";
import { SITE_LANGS } from "@/i18n/site-lang";
import { ThemeButton } from "@/components/v2/controls/ThemeButton";

const clearCookies = () => {
  for (const c of document.cookie.split(";")) document.cookie = `${c.split("=")[0].trim()}=; Max-Age=0; Path=/`;
};
const system = (dark: boolean) => {
  window.matchMedia = vi.fn().mockReturnValue({ matches: dark, addEventListener: vi.fn(), removeEventListener: vi.fn() });
};
beforeEach(() => {
  refresh.mockClear();
  push.mockClear();
  assign.mockClear();
  reload.mockClear();
  clearCookies();
  system(false);
  stubLocation("/");
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("LangSelect", () => {
  it("lists the four languages by their own names and starts on the server's language", () => {
    render(<LangSelect lang="hi" label="Language" />);
    const select = screen.getByLabelText("Language") as HTMLSelectElement;
    expect([...select.options].map((o) => o.textContent)).toEqual(["English", "తెలుగు", "हिन्दी", "ಕನ್ನಡ"]);
    expect(select.value).toBe("hi");
  });
  it("writes the sme_lang cookie and asks the server to render again", async () => {
    render(<LangSelect lang="en" label="Language" />);
    fireEvent.change(screen.getByLabelText("Language"), { target: { value: "te" } });
    expect(document.cookie).toContain("sme_lang=te");
    await vi.waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
  });
  it("on a page of the public site, the choice goes to the same page in that language (an address, not a refresh)", async () => {
    const hrefs = { en: "/pricing", te: "/te/pricing", hi: "/hi/pricing", kn: "/kn/pricing", ta: "/ta/pricing" } as const;
    render(<LangSelect lang="en" label="Language" hrefs={hrefs} />);
    fireEvent.change(screen.getByLabelText("Language"), { target: { value: "kn" } });
    await vi.waitFor(() => expect(push).toHaveBeenCalledWith("/kn/pricing"));
    expect(refresh).not.toHaveBeenCalled();
    expect(document.cookie).toContain("sme_lang=kn");
  });
  it("the public site's switch also offers Tamil (the app's does not), and Tamil goes to its own address", async () => {
    const hrefs = { en: "/pricing", te: "/te/pricing", hi: "/hi/pricing", kn: "/kn/pricing", ta: "/ta/pricing" } as const;
    render(<SiteLangSelect lang="en" label="Language" hrefs={hrefs} langs={SITE_LANGS} />);
    const select = screen.getByLabelText("Language") as HTMLSelectElement;
    expect([...select.options].map((o) => o.textContent)).toEqual(["English", "తెలుగు", "हिन्दी", "ಕನ್ನಡ", "தமிழ்"]);
    fireEvent.change(select, { target: { value: "ta" } });
    expect(assign).toHaveBeenCalledWith("/ta/pricing");
    expect(document.cookie).toContain("sme_lang=ta");
  });
  it("the public site's switch loads the page again in full (the document's language and the cookie notice come from the server): the same address reloads, another one is opened", () => {
    const hrefs = { en: "/pricing", te: "/te/pricing", hi: "/hi/pricing", kn: "/kn/pricing", ta: "/ta/pricing" } as const;
    stubLocation("/pricing");
    render(<SiteLangSelect lang="te" label="Language" hrefs={hrefs} />);
    fireEvent.change(screen.getByLabelText("Language"), { target: { value: "en" } });
    expect(reload).toHaveBeenCalledTimes(1);
    expect(assign).not.toHaveBeenCalled();
    cleanup();
    render(<SiteLangSelect lang="en" label="Language" />); // the legal pages: the cookie decides
    fireEvent.change(screen.getByLabelText("Language"), { target: { value: "hi" } });
    expect(reload).toHaveBeenCalledTimes(2);
    expect(push).not.toHaveBeenCalled();
  });
  it("the app's switch refuses Tamil: it is not in its list", () => {
    render(<LangSelect lang="en" label="Language" />);
    fireEvent.change(screen.getByLabelText("Language"), { target: { value: "ta" } });
    expect(document.cookie).not.toContain("sme_lang=ta");
  });
  it("never writes a value outside the allow-list", () => {
    render(<LangSelect lang="en" label="Language" />);
    const select = screen.getByLabelText("Language");
    fireEvent.change(select, { target: { value: "fr" } });
    expect(document.cookie).not.toContain("fr");
  });
});

describe("ThemeButton", () => {
  it("offers the opposite of the saved theme", () => {
    render(<ThemeButton initial="dark" toDark="To dark" toLight="To light" />);
    expect(screen.getByRole("button", { name: "To light" })).toBeTruthy();
  });
  it("saves sme_theme and flips data-theme on the v2 wrapper at once", () => {
    render(
      <div data-ui="v2" data-theme="light">
        <ThemeButton initial="light" toDark="To dark" toLight="To light" />
      </div>,
    );
    fireEvent.click(screen.getByRole("button", { name: "To dark" }));
    expect(document.cookie).toContain("sme_theme=dark");
    expect(document.querySelector('[data-ui="v2"]')?.getAttribute("data-theme")).toBe("dark");
    expect(screen.getByRole("button", { name: "To light" })).toBeTruthy();
  });
  it("with no saved choice, follows the system after mount", () => {
    system(true);
    render(<ThemeButton toDark="To dark" toLight="To light" />);
    expect(screen.getByRole("button", { name: "To light" })).toBeTruthy();
  });
});
