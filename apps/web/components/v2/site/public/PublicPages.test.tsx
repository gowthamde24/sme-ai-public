import { cleanup, fireEvent, render as rtl, screen, waitFor } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { sentenceFormsIn } from "@/test/helpers/no-sentence-form";
import { htmlText } from "@/test/html-text";

vi.mock("@/design/fonts", () => ({ v2FontClassName: () => "font-vars", teluguFontVariable: "te-font", teluguDemoFontVariable: "te-demo-font" }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/" }));
// the lazy wrapper is a Next chunk boundary; in a test the form itself is drawn
vi.mock("@/components/v2/site/public/LazyTalkForm", async () => ({ TalkForm: (await import("./TalkForm")).TalkForm }));
vi.mock("@/components/v2/controls/Turnstile", () => ({ Turnstile: () => null }));
// the pricing questions use the home page's accordion (a lazy chunk in the page): the real one here
vi.mock("@/components/v2/site/v9/lazy", async (orig) => ({ ...(await orig<typeof import("@/components/v2/site/v9/lazy")>()), FaqClient: (await import("@/components/v2/site/v9/below")).FaqClient }));

import { pubDict } from "@/i18n/public";
import type { SiteLang } from "@/i18n/lang";
import { SITE_LANGS } from "@/i18n/site-lang";
import { HELP_ARTICLES, INCIDENTS } from "@/lib/public/data";
import type { Health } from "@/lib/public/health";
import { sitePath, type SiteTarget } from "@/lib/site/paths";

import { SitePage, type SiteActions } from "../SitePage";
import { hasWaitlist } from "../WaitlistSection";
import { TalkForm, type TalkWords } from "./TalkForm";

afterEach(cleanup);

const actions = (extra: Partial<SiteActions> = {}): SiteActions => ({ contactChat: vi.fn(), quoteChat: vi.fn(), chatAvailable: true, talk: vi.fn(async () => ({ ok: true as const })), ...extra });
const html = (lang: SiteLang, target: SiteTarget, extra: Partial<SiteActions> = {}) => renderToStaticMarkup(<SitePage lang={lang} target={target} actions={actions(extra)} />);
const page = (p: "pricing" | "help" | "status" | "acceptable-use" | "refunds" | "talk-to-us"): SiteTarget => ({ kind: "page", page: p });
const text = (h: string) => htmlText(h).replace(/\s+/g, " ");

describe("pricing (the approved mock)", () => {
  const h = html("en", page("pricing"));
  it("says early access is free with limits and offers no free credit while sign-up is closed; the home page's two cards, the minute first (owner, 11 Dec 2026)", () => {
    const t = text(h);
    expect(t).toContain("Early access is free, with monthly limits we tell you when we set you up.");
    expect(t).toContain("Pay per use. Payments are not open yet."); // pay per use only (planner 14 Dec 2026): no "plans" on the website
    expect(t).not.toMatch(/paid plans/i);
    expect(t).not.toMatch(/₹100|₹30\b|free to start|no card|never run out|just pay for the calls/i);
    for (const s of ["Pay per use", "For any business that gets calls", "₹5", "/ minute", "+ ₹499 / month for your business number", "Includes", "High volume", "For many calls or several branches", "Custom", "Talk to us", "WhatsApp messages are charged at Meta’s rates."]) expect(t, s).toContain(s);
    expect(t).not.toMatch(/₹1,999|₹5,999|Business ₹|number included|No other monthly fee/);
    expect(text(h.slice(h.indexOf('data-part="plans"'), h.indexOf('data-part="minutes-billed"')))).not.toMatch(/Lead Finder|1 credit/); // (the header names Lead Finder; the cards do not price it)
    expect([...h.matchAll(/data-plan="(\w+)"/g)].map((m) => m[1])).toEqual(["payg", "volume"]);
    expect(h).toContain('href="/contact"');
  });
  it("answers what a credit is and whether there can be more numbers; has no draft tags and says GST is extra", () => {
    const t = text(h);
    for (const s of ["What is a credit?", "1 credit = ₹1. Credits you add never expire.", "Can I have more than one number?", "499 credits a month"]) expect(t, s).toContain(s);
    expect(h).not.toContain('data-part="draft-tag"');
    expect(t).not.toContain("Draft: to be confirmed");
    expect(t).toContain("excluding GST");
  });
  it("has one start button, to sign-up", () => {
    expect(h).toContain('href="/signup"');
  });
  it("keeps 'How minutes are billed' with the plans' own numbers (owner, 26 Nov 2026)", () => {
    const t = text(h);
    expect(h).toContain('data-part="minutes-billed"');
    for (const x of ["How minutes are billed", "every 30 seconds", "Testing is free"]) expect(t, x).toContain(x);
    expect(t).not.toContain("minutes your plan includes");
  });
  it("shows the cards and the billing rules in every site language", () => {
    for (const lang of SITE_LANGS) {
      const out = html(lang, page("pricing"));
      expect(out, lang).toContain('data-part="plans"');
      expect(out, lang).toContain('data-part="minutes-billed"');
    }
  });
});

describe("help center", () => {
  it("finds the billing article by the words people use for a refund, in every language, and the article links to the refunds page (site audit, 22 Dec 2026)", async () => {
    const { HelpSearch } = await import("./HelpSearch");
    const billing = HELP_ARTICLES.find((a) => a.slug === "billing-and-credits");
    const item = { slug: "billing-and-credits", href: "/help/billing-and-credits", title: "Billing", summary: "s", text: billing?.find ?? "" };
    rtl(<HelpSearch items={[item]} words={{ label: "Search for help", button: "Search", none: "Nothing found." }} />);
    for (const word of ["Refund", "money back", "cancel", "రీఫండ్", "रिफ़ंड", "ರೀಫಂಡ್"]) {
      fireEvent.change(screen.getByRole("searchbox"), { target: { value: word } });
      expect(screen.queryByText("Nothing found."), word).toBeNull();
    }
    expect(html("en", page("help"))).toContain("billing-and-credits");
    for (const lang of ["en", "te"] as const) expect(html(lang, { kind: "article", slug: "billing-and-credits" })).toMatch(new RegExp(`data-part="help-more"><a[^>]*href="${sitePath(lang, page("refunds"))}"`));
  });
  it("lists the ten articles, each linking to its own address in the page's language", () => {
    for (const lang of SITE_LANGS) {
      const out = html(lang, page("help"));
      expect(HELP_ARTICLES).toHaveLength(10);
      for (const a of HELP_ARTICLES) expect(out, `${lang} ${a.slug}`).toContain(`href="${sitePath(lang, { kind: "article", slug: a.slug })}"`);
    }
  });
  it("has the search box and the contact entry (write to support@, Talk to us; M4, 16 Dec 2026)", () => {
    const out = html("en", page("help"));
    expect(out).toContain('type="search"');
    expect(out).toContain("support@stack19.com");
    expect(out).toContain(`href="${sitePath("en", page("talk-to-us"))}"`);
  });
  it.each(HELP_ARTICLES.map((a) => [a.slug, a] as const))("article %s: a title, three steps, the way back, and no unfilled {word}", (_s, a) => {
    const out = html("en", { kind: "article", slug: a.slug });
    expect(out.match(/<h1[\s>]/g)).toHaveLength(1);
    expect(out.match(/data-part="steps"/g)).toHaveLength(1);
    expect(htmlText(out)).not.toMatch(/\{[a-z_]+\}/);
    expect(out).toContain(`href="${sitePath("en", page("help"))}"`);
    expect(out.includes('data-part="draft-tag"')).toBe(Boolean(a.draft));
  });
  it("the articles state the numbers of the product, not typed ones (GST, 7 days, 48 hours, 10 am to 9 pm), and promise no free credit and no reply time", () => {
    const t = (slug: string) => text(html("en", { kind: "article", slug }));
    expect(t("billing-and-credits")).toContain("Payments are not open yet.");
    expect(t("billing-and-credits")).not.toMatch(/₹100|never run out/i);
    for (const slug of ["billing-and-credits", "contact-us"]) expect(t(slug), slug).not.toMatch(/within a day/i);
    expect(t("get-a-phone-number")).toContain("choosing a number inside the app comes later.");
    expect(t("connect-lead-sources")).toContain("Facebook and Instagram lead ads are not open yet.");
    expect(t("billing-and-credits")).toContain("18% GST");
    expect(t("delete-your-data")).toMatch(/after 7 days/);
    expect(t("delete-your-data")).toMatch(/within 48 hours/);
    expect(t("calling-rules")).toContain("between 10 am and 9 pm");
  });
  it("search narrows the list by title, summary and the words of the article, and says so when nothing is found", async () => {
    const { HelpSearch } = await import("./HelpSearch");
    const items = HELP_ARTICLES.slice(0, 3).map((a) => ({ slug: a.slug, href: `/help/${a.slug}`, title: `T-${a.slug}`, summary: "s", text: a.slug === "add-what-you-sell" ? "spreadsheet" : "other" }));
    rtl(<HelpSearch items={items} words={{ label: "Search for help", button: "Search", none: "Nothing found." }} />);
    expect(screen.getAllByRole("link")).toHaveLength(3);
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "spreadsheet" } });
    expect(screen.getAllByRole("link")).toHaveLength(1);
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "zzz" } });
    expect(screen.getByText("Nothing found.")).toBeInTheDocument();
  });
});

describe("status", () => {
  const up: Health = { api: "up", checkedAt: "2026-11-25T10:00:00.000Z" };
  it("everything working: one dot and a sentence, two honest rows, no problems reported", () => {
    const out = html("en", page("status"), { health: up });
    expect(out).toContain('data-state="ok"');
    const t = text(out);
    expect(t).toContain("The website and app server are working");
    expect(t).toContain("Calls and WhatsApp are not checked on this page.");
    expect(t).not.toMatch(/Everything is working|calls and chats service/i);
    expect(t).toContain("No problems reported.");
    expect(t).toContain("Checked 25 Nov, 3:30 pm"); // India time
    expect(INCIDENTS).toEqual([]);
  });
  it("the API's /health failing says so; no reading says we could not check (never 'working')", () => {
    expect(text(html("en", page("status"), { health: { api: "down", checkedAt: up.checkedAt } }))).toContain("We have a problem and are looking at it");
    const none = html("en", page("status"));
    expect(none).toContain('data-state="unknown"');
    expect(text(none)).toContain("We could not check just now");
  });
});

describe("acceptable use and refunds (both approved by the owner, 30 Nov 2026)", () => {
  it("acceptable use has five rules and the support@ address, with no Draft tag", () => {
    const out = html("en", page("acceptable-use"));
    expect(out).not.toContain('data-part="draft-tag"');
    expect(text(out)).not.toMatch(/draft|approval|advocate|lawyer/i);
    expect(htmlText(out).match(/\bOnly contact people who agreed\b/g)).toHaveLength(1);
    const rows = out.match(/<li class="grid grid-cols-\[2rem/g);
    expect(rows).toHaveLength(5);
    expect(out).toContain("support@stack19.com");
  });
  it("acceptable use lists the business's four duties as plain bullets, and the end line", () => {
    const out = html("en", page("acceptable-use"));
    const duties = out.slice(out.indexOf('data-part="aup-duties"'));
    const t = text(duties);
    expect(t).toContain("Your duties as the business that calls");
    expect(duties.slice(0, duties.indexOf("</ul>")).match(/<li>/g)).toHaveLength(4);
    expect(t).toContain("7 days only");
    expect(t).toContain("are yours, not ours");
    expect(t).toContain("We may pause or stop calling on your account at any time");
    expect(t).toContain("If these rules are broken we can pause your calling or close the account.");
    expect(t).not.toMatch(/I confirm|business confirms/);
    expect(text(out)).toContain("whose consent is recorded");
  });
  it.each(SITE_LANGS)("neither page says draft or names an adviser in %s (page and its description)", (lang) => {
    const out = text(html(lang, page("acceptable-use"))) + " " + pubDict(lang)["pub.aup.meta.d"];
    expect(out).not.toMatch(/Draft for approval|ఆమోదం కోసం|अप्रूवल के लिए|ಒಪ್ಪಿಗೆಗಾಗಿ|advocate|lawyer|వకీలు|న్యాయవాది|वकील|अधिवक्ता|ವಕೀಲ/i);
  });
  it("refunds says the owner's policy word for word, with no Draft tag and none of the old promises (16 Dec 2026: no refund once the wallet is recharged)", () => {
    const out = html("en", page("refunds"));
    expect(out).not.toContain('data-part="draft-tag"');
    const body = out.slice(out.indexOf('data-part="refund-policy"'));
    const said = htmlText(body).replace(/&#x27;/g, "'");
    for (const line of [
      "Payments are non-refundable: top-ups and the credits in your wallet are not refunded.",
      "Credits you have used (for calls, numbers or messages) are never refunded, and free-start or promo credits are never refundable.",
      "Credits you add never expire. Credits left when an account is closed are not refunded.",
      "We put it right only when there was a mistake, by a refund to the way you paid or by adding the credits:",
      "you were charged twice for the same top-up,",
      "the payment was taken but the credits were not added, or",
      "we charged you wrongly.",
      "We check each case against the payment record.",
      "with the payment reference or the invoice number.",
      "A refund reaches the way you paid as fast as the bank allows, usually in 5 to 7 working days.",
      "This doesn't limit your legal rights.",
    ]) expect(said, line).toContain(line);
    expect(out).not.toMatch(/14 days|within 7 days|stop the service|didn't authorise|Unused credits|Credits never expire|Draft for approval|\bplan\b/);
  });
});

const words = (): TalkWords => {
  const d = pubDict("en");
  return { name: d["pub.talk.name"], contact: d["pub.talk.contact"], type: d["pub.talk.type"], choose: "Choose", time: d["pub.talk.time"], what: d["pub.talk.what"], consent: d["pub.talk.consent"], callOk: d["pub.talk.callok"], privacy: d["pub.talk.privacy"], submit: d["pub.talk.submit"], note: d["pub.talk.note"], okTitle: "Thank you", okBody: "ok", errBusy: "busy", okRef: "We received it. Reference {ref}.", errName: "need name", errContact: "need contact", errConsent: "need consent", errRate: "rate", errCheck: "check", errGeneric: "generic", types: [{ id: "clinic", label: "Clinic" }], times: [{ id: "morning", label: "Morning" }] };
};

describe("Talk to us", () => {
  it("shows the reference when the request was stored, and the busy refusal as one sentence", async () => {
    const ok = vi.fn(async () => ({ ok: true as const, reference: "TQ-1A2B3C4D" }));
    rtl(<TalkForm lang="en" words={words()} action={ok} privacyHref="/privacy" />);
    fireEvent.change(screen.getByLabelText("Your name"), { target: { value: "Asha" } });
    fireEvent.change(screen.getByLabelText(/Phone, WhatsApp number or e-mail/), { target: { value: "98480 12345" } });
    fireEvent.click(screen.getByRole("checkbox", { name: /You can contact me about this/ }));
    fireEvent.click(screen.getByRole("button", { name: "Ask for a demo" }));
    await waitFor(() => expect(screen.getByText("We received it. Reference TQ-1A2B3C4D.")).toBeInTheDocument());
    cleanup();
    const busy = vi.fn(async () => ({ ok: false as const, error: "busy" as const }));
    rtl(<TalkForm lang="en" words={words()} action={busy} privacyHref="/privacy" />);
    fireEvent.change(screen.getByLabelText("Your name"), { target: { value: "Asha" } });
    fireEvent.change(screen.getByLabelText(/Phone, WhatsApp number or e-mail/), { target: { value: "98480 12345" } });
    fireEvent.click(screen.getByRole("checkbox", { name: /You can contact me about this/ }));
    fireEvent.click(screen.getByRole("button", { name: "Ask for a demo" }));
    await waitFor(() => expect(screen.getByText("busy")).toBeInTheDocument());
  });

  it("with the form switched off there is no form, no thank-you and no reply time: plain words, WhatsApp and the e-mail address, in every language the page is served in", () => {
    for (const value of ["off", ""]) {
      vi.stubEnv("TALK_FORM", value);
      for (const lang of SITE_LANGS) {
        const out = html(lang, page("talk-to-us"));
        expect(out, lang).toContain('data-part="talk-closed"');
        expect(out, lang).not.toMatch(/id="tk-|type="checkbox"|<form/);
        expect(out, lang).toContain('href="https://wa.me/');
        expect(out, lang).toContain('href="mailto:support@stack19.com"');
        expect(text(out), lang).not.toMatch(/pub\.talk\./);
      }
      const en = text(html("en", page("talk-to-us")));
      expect(en).toContain("Message us on WhatsApp or send us an e-mail"); expect(en).not.toContain("not open yet");
      expect(en).not.toMatch(/thank you|within a day|we will be in touch/i);
    }
    vi.unstubAllEnvs();
  });
  it("has its own switch: the early-access form's switch does not open it, and its switch does not open the early-access form; a real form needs the check box's site key", () => {
    const talk = () => html("en", page("talk-to-us"));
    vi.stubEnv("WAITLIST", "1");
    expect(talk()).toContain('data-part="talk-closed"');
    expect(hasWaitlist(vi.fn())).toBe(true);
    vi.stubEnv("WAITLIST", "");
    vi.stubEnv("TALK_FORM", "1");
    expect(talk()).toContain('data-part="talk-closed"'); // no TURNSTILE_SITE_KEY: nobody would check a sender
    vi.stubEnv("TURNSTILE_SITE_KEY", "1x00000000000000000000AA");
    expect(talk()).toContain('id="tk-name"');
    expect(talk()).not.toContain('data-part="talk-closed"');
    expect(hasWaitlist(vi.fn())).toBe(false);
    vi.unstubAllEnvs();
  });
  it("is plain labelled fields: name, phone or e-mail, kind of business, a good time, what you sell, the consent box; no sentence form", () => {
    vi.stubEnv("TALK_FORM", "mock"); // the form is drawn only where it can store (or in review's mock mode)
    const out = html("en", page("talk-to-us"));
    vi.unstubAllEnvs();
    for (const id of ["tk-name", "tk-contact", "tk-type", "tk-time", "tk-what"]) expect(out).toContain(`id="${id}"`);
    expect(out).toContain('type="checkbox"');
    const host = document.createElement("div");
    host.innerHTML = out;
    expect(sentenceFormsIn(host)).toEqual([]);
  });
  it("does not call the action without a name, a contact or consent... the server says why; a good one shows the thank-you with the fallback address", async () => {
    const action = vi.fn(async () => ({ ok: true as const }));
    rtl(<TalkForm lang="en" words={words()} action={action} privacyHref="/privacy" />);
    fireEvent.change(screen.getByLabelText("Your name"), { target: { value: "Asha" } });
    fireEvent.change(screen.getByLabelText(/Phone, WhatsApp number or e-mail/), { target: { value: "98480 12345" } });
    fireEvent.click(screen.getByRole("checkbox", { name: /You can contact me about this/ }));
    fireEvent.click(screen.getByRole("button", { name: "Ask for a demo" }));
    await waitFor(() => expect(screen.getByText("Thank you")).toBeInTheDocument());
    expect(action).toHaveBeenCalledTimes(1);
    expect((action.mock.calls[0] as unknown[])[0]).toMatchObject({ name: "Asha", contact: "98480 12345", consent: true, type: "other" });
  });
  it("'Yes, call me about my enquiry' is never pre-ticked and never needed; it is sent only when ticked with a phone number, and not offered for an e-mail", async () => {
    const action = vi.fn(async () => ({ ok: true as const }));
    rtl(<TalkForm lang="en" words={words()} action={action} privacyHref="/privacy" />);
    const call = () => screen.queryByRole("checkbox", { name: "Yes, call me about my enquiry" });
    expect(call()).not.toBeNull();
    expect(call()).not.toBeChecked();
    expect(call()).not.toBeRequired();
    fireEvent.change(screen.getByLabelText(/Phone, WhatsApp number or e-mail/), { target: { value: "asha@example.test" } });
    expect(call()).toBeNull();
    fireEvent.change(screen.getByLabelText("Your name"), { target: { value: "Asha" } });
    fireEvent.change(screen.getByLabelText(/Phone, WhatsApp number or e-mail/), { target: { value: "98480 12345" } });
    fireEvent.click(call()!);
    fireEvent.click(screen.getByRole("checkbox", { name: /You can contact me about this/ }));
    fireEvent.click(screen.getByRole("button", { name: "Ask for a demo" }));
    await waitFor(() => expect(action).toHaveBeenCalled());
    expect((action.mock.calls[0] as unknown[])[0]).toMatchObject({ callOk: true, consent: true });
  });
  it("shows the server's refusal as a dot and a sentence", async () => {
    const action = vi.fn(async () => ({ ok: false as const, error: "contact" as const }));
    rtl(<TalkForm lang="en" words={words()} action={action} privacyHref="/privacy" />);
    fireEvent.change(screen.getByLabelText("Your name"), { target: { value: "Asha" } });
    fireEvent.change(screen.getByLabelText(/Phone, WhatsApp number or e-mail/), { target: { value: "98480" } });
    fireEvent.click(screen.getByRole("checkbox", { name: /You can contact me about this/ }));
    fireEvent.click(screen.getByRole("button", { name: "Ask for a demo" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("need contact"));
  });
  it("the send button is never grey without a reason: pressing it names what is missing, top to bottom, and sends nothing (app audit 22 Dec)", async () => {
    const action = vi.fn(async () => ({ ok: true as const }));
    rtl(<TalkForm lang="en" words={words()} action={action} privacyHref="/privacy" turnstile="site-key" />);
    const send = screen.getByRole("button", { name: "Ask for a demo" });
    expect(send).not.toBeDisabled();
    fireEvent.click(send);
    expect(screen.getByRole("alert")).toHaveTextContent("need name");
    fireEvent.change(screen.getByLabelText("Your name"), { target: { value: "Asha" } });
    fireEvent.click(send);
    expect(screen.getByRole("alert")).toHaveTextContent("need contact");
    fireEvent.change(screen.getByLabelText(/Phone, WhatsApp number or e-mail/), { target: { value: "98480 12345" } });
    fireEvent.click(send);
    expect(screen.getByRole("alert")).toHaveTextContent("need consent");
    fireEvent.click(screen.getByRole("checkbox", { name: /You can contact me about this/ }));
    fireEvent.click(send);
    expect(screen.getByRole("alert")).toHaveTextContent("check"); // the robot check has not answered yet
    expect(action).not.toHaveBeenCalled();
  });
});

describe("every launch page, every language: no sentence form, no raw key, own script", () => {
  const targets: SiteTarget[] = [page("pricing"), page("help"), page("status"), page("acceptable-use"), page("refunds"), page("talk-to-us"), { kind: "article", slug: "billing-and-credits" }];
  it.each(targets.flatMap((t) => SITE_LANGS.map((l) => [`${t.kind === "article" ? t.slug : t.kind === "page" ? t.page : ""} ${l}`, l, t] as const)))("%s", (_n, lang, target) => {
    const out = html(lang, target);
    const host = document.createElement("div");
    host.innerHTML = out;
    expect(sentenceFormsIn(host)).toEqual([]);
    expect(htmlText(out)).not.toMatch(/\bpub\.[a-z]+\.[a-z0-9_.]+\b/);
    expect(htmlText(out)).not.toMatch(/\{(?!customer\}|business\})[a-z_]+\}/);
  });
});
