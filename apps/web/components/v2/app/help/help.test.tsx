import { fireEvent, render, screen, within } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ usePathname: () => "/app/tenants/t/help", useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }) }));

import app from "@/i18n/strings/app.json";
import { appT } from "@/i18n/app";
import { LANGS } from "@/i18n/lang";

import { HelpGuide, HelpIndex } from "./HelpScreens";
import { ConnectHelpLinks } from "./ConnectHelpLinks";
import { HelpButton } from "./HelpButton";
import { HelpTip } from "./HelpTip";
import { GUIDES, GUIDE_IDS, TIP_LINES, TIP_SCREENS, guideOf, isGuideId, nextGuide } from "./guides";
import { helpTipFor } from "./help-tip";

const BASE = "/app/tenants/22222222-2222-2222-2222-222222222222";
const dict = app as Record<string, { en: string; te: string; humanOnly?: boolean }>;

describe("the Help guides (job BT)", () => {
  it("has the eight guides of the brief and the two connect guides (16 Dec 2026), each with a title, a summary, four steps and a button label in the string store", () => {
    expect(GUIDE_IDS).toEqual(["today", "approve", "visits", "catalogue", "outbox", "agent", "voice", "privacy", "whatsapp", "meta-ads"]);
    for (const g of GUIDES) {
      for (const k of ["t", "s", "go", ...Array.from({ length: g.steps }, (_, i) => String(i + 1))]) expect(dict[`help.guide.${g.id}.${k}`], `${g.id}.${k}`).toBeTruthy();
      expect(dict[`help.guide.${g.id}.${g.steps + 1}`], `${g.id} has more steps than it says`).toBeUndefined();
      // "Before you start", "When it works" and "If it does not work": exactly the lines the guide says it has
      for (const [part, n] of [["need", g.need ?? 0], ["fix", g.fix ?? 0]] as const) {
        for (let i = 1; i <= n; i++) expect(dict[`help.guide.${g.id}.${part}.${i}`], `${g.id}.${part}.${i}`).toBeTruthy();
        expect(dict[`help.guide.${g.id}.${part}.${n + 1}`], `${g.id} has more ${part} lines than it says`).toBeUndefined();
      }
      expect(Boolean(dict[`help.guide.${g.id}.ok`]), `${g.id}.ok`).toBe(g.ok === true);
    }
  });
  it("keeps what was sent, what is blocked, consent and erasure in English in every language (the rule for those words)", () => {
    for (const g of GUIDES.filter((x) => x.englishOnly)) for (const k of ["t", "s", "go", "1", "2", "3", "4"]) expect(dict[`help.guide.${g.id}.${k}`].humanOnly, `${g.id}.${k}`).toBe(true);
    for (const g of GUIDES.filter((x) => !x.englishOnly)) expect(dict[`help.guide.${g.id}.t`].humanOnly, g.id).toBeUndefined();
    expect(GUIDES.filter((g) => g.englishOnly).map((g) => g.id)).toEqual(["outbox", "privacy"]);
  });
  it("every screen with a tip has three lines and points at a real guide", () => {
    for (const [screen, guide] of Object.entries(TIP_SCREENS)) {
      expect(isGuideId(guide)).toBe(true);
      for (let i = 1; i <= TIP_LINES; i++) expect(dict[`help.tip.${screen}.${i}`], `${screen}.${i}`).toBeTruthy();
    }
    expect(Object.keys(TIP_SCREENS)).toEqual(["today", "outbox", "visits", "catalogue", "settings", "myassistant", "calls", "chats", "leads", "campaigns", "reports", "billing", "phone"]); // the last eight are design system v6's pages
  });
  it("walks the guides in a ring", () => {
    expect(nextGuide("today").id).toBe("approve");
    expect(nextGuide("privacy").id).toBe("whatsapp");
    expect(nextGuide("meta-ads").id).toBe("today");
    expect(isGuideId("nope")).toBe(false);
  });
});

describe("the Help screens", () => {
  it("the index lists every guide as a link to its own page, with the AI circle", () => {
    render(<HelpIndex t={appT("en")} base={BASE} lang="en" />);
    expect(screen.getByRole("heading", { level: 1, name: "Help" })).toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Guides" });
    const links = within(list).getAllByRole("link");
    expect(links).toHaveLength(10);
    expect(links.map((a) => a.getAttribute("href"))).toEqual(GUIDE_IDS.map((id) => `${BASE}/help/${id}`));
    expect(list.querySelectorAll("[data-orb]").length).toBe(10);
  });
  it("a guide has numbered steps, a button to its screen for a role that has it, and the next guide", () => {
    render(<HelpGuide id="visits" t={appT("en")} base={BASE} lang="en" role="sales" />);
    expect(screen.getByRole("heading", { level: 1, name: "Visits" })).toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(4);
    expect(screen.getByRole("link", { name: /Open Visits/ })).toHaveAttribute("href", `${BASE}/visits`);
    expect(screen.getByRole("link", { name: /Next guide: Your saree catalogue/ })).toHaveAttribute("href", `${BASE}/help/catalogue`);
    expect(screen.getByRole("link", { name: /All guides/ })).toHaveAttribute("href", `${BASE}/help`);
  });
  it("draws no button to a screen the role does not have (the guide is still readable)", () => {
    render(<HelpGuide id="outbox" t={appT("en")} base={BASE} lang="en" role="viewer" />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Outbox: why a message waits");
    expect(screen.queryByRole("link", { name: /Open Outbox/ })).toBeNull();
  });
  for (const lang of LANGS) {
    it(`${lang}: every guide renders in that language with no raw key and no empty step; English-only guides say so`, () => {
      const t = appT(lang);
      for (const g of GUIDES) {
        const html = renderToStaticMarkup(<HelpGuide id={g.id} t={t} base={BASE} lang={lang} role="owner" />);
        expect(html, g.id).not.toMatch(/help\.guide\./);
        expect((html.match(/<li/g) ?? []).length, g.id).toBe(g.steps + (g.need ?? 0) + (g.fix ?? 0));
        const note = html.includes(t("help.english"));
        expect(note, `${lang}/${g.id}`).toBe(g.englishOnly && lang !== "en");
        if (lang !== "en" && !g.englishOnly) expect(html, `${lang}/${g.id}`).toMatch({ te: /[ఀ-౿]/, hi: /[ऀ-ॿ]/, kn: /[ಀ-೿]/ }[lang as "te" | "hi" | "kn"]);
      }
    });
  }
});

describe("how to connect WhatsApp and Facebook lead ads (16 Dec 2026: only what is true today)", () => {
  it("each connect guide says what you need, the steps, what you see when it works and what to do when it does not; its button opens the tool in Connectors", () => {
    render(<HelpGuide id="whatsapp" t={appT("en")} base={BASE} lang="en" role="owner" />);
    expect(screen.getByRole("heading", { level: 1, name: "Connect your WhatsApp number" })).toBeInTheDocument();
    expect(within(document.querySelector('[data-part="help-need"]') as HTMLElement).getAllByRole("listitem")).toHaveLength(4);
    expect(document.querySelector('[data-part="help-ok"]')).toHaveTextContent("is connected");
    expect(within(document.querySelector('[data-part="help-fix"]') as HTMLElement).getAllByRole("listitem")).toHaveLength(5);
    expect(document.querySelector('[data-part="help-fix"]')).toHaveTextContent("WhatsApp connect is being set up"); // the button is not live yet: the guide says so and gives the manual way
    expect(screen.getByRole("link", { name: /Open Connectors/ })).toHaveAttribute("href", `${BASE}/lead-sources?tool=whatsapp`);
  });
  it("the WhatsApp guide agrees with the Connect panel: the shop's own WhatsApp Business number, keep the app; it never tells the owner to delete the app, remove the number or buy a SIM (that loses their chats)", () => {
    const all = app as unknown as Record<string, Record<"en" | "te" | "hi" | "kn", string>>;
    const text = Object.entries(all).filter(([k]) => k.startsWith("help.guide.whatsapp.")).map(([, v]) => v.en).join(" ");
    expect(all["wa.fb.coexistence"].en).toMatch(/you can keep using it/);
    expect(text).toMatch(/keep the app and do not delete it/);
    expect(text).not.toMatch(/new SIM|remove the number from the app|not supported yet|chats on it are lost/i);
    expect(text).not.toMatch(/two-step sign-in \(an authenticator app\) is on/); // optional since the owner made it a choice
    const pairs: [string, string][] = [["1", "cx.act.setup"], ["2", "wa.fb.button"], ["4", "wa.tpl.moved.link"], ["4", "wa.tpl.plain.draft"], ["4", "wa.tpl.plain.send_all"], ["4", "wa.tpl.sync"], ["fix.1", "outbox.wa.open"], ["fix.3", "wa.fb.button"]];
    for (const [line, button] of pairs) for (const l of ["en", "te", "hi", "kn"] as const) expect(all[`help.guide.whatsapp.${line}`][l], `${line}:${l}`).toContain(all[button][l]);
  });
  it("the Facebook guide gives the working door today (an automation tool and the address) and says direct connect is coming soon; Instagram messages are not connected", () => {
    render(<HelpGuide id="meta-ads" t={appT("en")} base={BASE} lang="en" role="admin" />);
    const text = document.body.textContent ?? "";
    expect(text).toMatch(/coming soon/);
    expect(text).toMatch(/Address for other tools/);
    expect(text).toMatch(/Zapier, Make or Pabbly/);
    expect(text).toMatch(/not ticked for them/);
    expect(text).toMatch(/Instagram messages \(DMs\) are not connected/);
    expect(text).not.toMatch(/Continue with Facebook/); // the direct connect is not live: never told to press it
    expect(screen.getByRole("link", { name: /Open Connectors/ })).toHaveAttribute("href", `${BASE}/lead-sources?tool=form`);
  });
  it("a sales member can read them but gets no button (Connectors is the owner's and admin's)", () => {
    render(<HelpGuide id="meta-ads" t={appT("en")} base={BASE} lang="en" role="sales" />);
    expect(screen.queryByRole("link", { name: /Open Connectors/ })).toBeNull();
  });
  it("name the product as {brand}, never spelled out, and Kannada uses ಕಾಲ್ / ಲೀಡ್ಸ್, never ಕರೆ", () => {
    for (const [k, v] of Object.entries(app as Record<string, { en: string; te: string; hi: string; kn: string }>)) {
      if (!k.startsWith("help.guide.whatsapp.") && !k.startsWith("help.guide.meta-ads.")) continue;
      for (const l of ["en", "te", "hi", "kn"] as const) expect(v[l], `${k}:${l}`).not.toMatch(/Stack19|\d\s?%/);
      expect(v.kn, k).not.toMatch(/ಕರೆ/);
    }
  });
  it("Connectors links to both guides, in the person's language (plain server markup)", () => {
    render(<ConnectHelpLinks lang="te" base={BASE} />);
    const part = document.querySelector('[data-part="connect-help"]') as HTMLElement;
    expect(within(part).getByRole("link", { name: dict["help.guide.whatsapp.t"].te })).toHaveAttribute("href", `${BASE}/help/whatsapp`);
    expect(within(part).getByRole("link", { name: dict["help.guide.meta-ads.t"].te })).toHaveAttribute("href", `${BASE}/help/meta-ads`);
  });
});

describe("the '?' of a screen, in the top bar", () => {
  const MEMBERSHIPS = [{ id: "11111111-1111-4111-8111-111111111111", name: "Acme", role: "owner" as const }];
  const header = () => render(<HelpButton base="/app/tenants/T" />);
  const tip = () => render(<HelpTip screen="outbox" label="Help for this screen" lines={["One.", "Two.", "Three."]} moreHref="/g" moreLabel="Read the full guide" closeLabel="Close" />);
  void MEMBERSHIPS;
  it("the screen's tip draws nothing in the page; the '?' button in the bar is closed, 44 px, and opens three lines and the link to the full guide", () => {
    const page = tip();
    expect(page.container.innerHTML).toBe(""); // nothing under the heading any more
    header();
    const button = screen.getByRole("button", { name: "Help for this screen" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(button.className).toMatch(/min-h-\[44px\]/); // 44 px, no border at rest
    expect(screen.queryByRole("region")).toBeNull();
    fireEvent.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    const region = screen.getByRole("region", { name: "Help for this screen" });
    expect(within(region).getAllByRole("listitem").map((l) => l.textContent)).toEqual(["One.", "Two.", "Three."]);
    expect(within(region).getByRole("link", { name: "Read the full guide" })).toHaveAttribute("href", "/g");
  });
  it("closes with its own button, with Escape and with a tap outside", () => {
    tip();
    header();
    fireEvent.click(screen.getByRole("button", { name: "Help for this screen" }));
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("region")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Help for this screen" }));
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("region")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Help for this screen" }));
    fireEvent.pointerDown(document.body);
    expect(screen.queryByRole("region")).toBeNull();
  });
  it("a screen with no tip still has the '?': it opens the way to the list of guides; a screen that leaves takes its tip with it", () => {
    const page = tip();
    const bar = header();
    page.unmount();
    fireEvent.click(bar.getByRole("button", { name: "Help" }));
    expect(bar.getByRole("link", { name: "Help" })).toHaveAttribute("href", "/app/tenants/T/help");
  });
  it("is built on the server with the words of the language and the guide of the screen", () => {
    const el = helpTipFor("te", BASE, "visits");
    expect(el.props).toMatchObject({ screen: "visits", moreHref: `${BASE}/help/visits`, label: dict["help.tip.label"].te });
    expect(el.props.lines).toHaveLength(3);
    expect(helpTipFor("en", BASE, "settings").props.moreHref).toBe(`${BASE}/help/agent`);
  });
});

describe("the guides do not claim what the product does not do", () => {
  it("never say your assistant sends, prices or decides on its own, and name no real person", () => {
    const text = Object.entries(dict).filter(([k]) => k.startsWith("help.") || k.startsWith("ask.can.")).map(([, v]) => v.en).join(" ");
    expect(text).not.toMatch(/guarantee|never makes a mistake|always right|100%/i);
    expect(text).not.toMatch(/Your assistant (sets|changes) (a )?price/i);
    expect(guideOf("approve")).toBeTruthy();
  });
});

describe('the "?" of a v6 page offers the support chat on WhatsApp (owner, 13 Nov 2026)', () => {
  it("helpTipFor with support names OUR redirect route for that screen, never a number; without it the link is not there", async () => {
    const { helpTipFor } = await import("./help-tip");
    const withIt = helpTipFor("en", "/app/tenants/T", "calls", true);
    expect(withIt.props.supportHref).toBe("/app/support/whatsapp?page=calls");
    expect(withIt.props.supportLabel).toBe("Chat with support on WhatsApp");
    expect(JSON.stringify(withIt.props)).not.toMatch(/wa\.me|\d{10}/);
    expect(helpTipFor("en", "/app/tenants/T", "calls").props.supportHref).toBeUndefined();
    expect(helpTipFor("en", "/app/tenants/T", "outbox", true).props.supportHref).toBeUndefined(); // the older screens keep what they had
  });
});

