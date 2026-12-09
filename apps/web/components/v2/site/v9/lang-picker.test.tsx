import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LangPicker } from "./LangPicker";
import { V9Hdr } from "./generated";
import { siteT } from "@/i18n/site";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/" }));

const hrefs = { en: "/", te: "/te", hi: "/hi", kn: "/kn" } as const;
const assign = vi.fn();
const reload = vi.fn();
const at = (pathname: string) => vi.stubGlobal("location", { pathname, search: "", protocol: "http:", href: `http://localhost${pathname}`, assign, reload });

beforeEach(() => {
  assign.mockClear();
  reload.mockClear();
  document.cookie = "sme_lang=; Max-Age=0; Path=/";
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  document.body.innerHTML = "";
});

describe("the home header's language picker (owner, 9 Dec 2026)", () => {
  it("is a real list of the four languages, each in its own script, showing the page's language", () => {
    render(<LangPicker lang="te" label="భాష" hrefs={hrefs} />);
    const select = screen.getByLabelText("భాష") as HTMLSelectElement;
    expect([...select.options].map((o) => o.textContent)).toEqual(["English", "తెలుగు", "हिन्दी", "ಕನ್ನಡ"]);
    expect(select.value).toBe("te");
    expect(document.querySelector(".lang-name")).toHaveTextContent("తెలుగు");
  });
  it("remembers the choice and opens this page in that language", () => {
    at("/");
    render(<LangPicker lang="en" label="Language" hrefs={hrefs} />);
    fireEvent.change(screen.getByLabelText("Language"), { target: { value: "hi" } });
    expect(document.cookie).toContain("sme_lang=hi");
    expect(assign).toHaveBeenCalledWith("/hi");
  });
  it("keeps the visitor's place: the section they were reading goes with them", () => {
    at("/te");
    document.body.innerHTML = '<main><section id="hero"></section><section id="pricing"></section></main><div id="root"></div>';
    Object.defineProperty(window, "scrollY", { configurable: true, value: 4000 });
    const tops = { hero: -4000, pricing: -20 };
    for (const [id, top] of Object.entries(tops)) document.getElementById(id)!.getBoundingClientRect = () => ({ top }) as DOMRect;
    render(<LangPicker lang="te" label="Language" hrefs={hrefs} />, { container: document.getElementById("root")! });
    fireEvent.change(screen.getByLabelText("Language"), { target: { value: "kn" } });
    expect(assign).toHaveBeenCalledWith("/kn#pricing");
    Object.defineProperty(window, "scrollY", { configurable: true, value: 0 });
  });
  it("English chosen on '/' (where the cookie decides) loads the same address again", () => {
    at("/");
    render(<LangPicker lang="te" label="Language" hrefs={hrefs} />);
    fireEvent.change(screen.getByLabelText("Language"), { target: { value: "en" } });
    expect(reload).toHaveBeenCalledTimes(1);
    expect(assign).not.toHaveBeenCalled();
  });
  it("the home header draws it, and nothing in the header is a label that looks like a button", () => {
    const html = renderToStaticMarkup(<V9Hdr t={siteT("kn")} lang="kn" hrefs={hrefs} />);
    expect(html).toContain('<label class="lang-chip">');
    expect(html).toContain("<select");
    expect(html).not.toContain('<span class="lang-chip">');
  });
});
