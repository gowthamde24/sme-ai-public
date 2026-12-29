// @vitest-environment node
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), apiRequest: api }));

const lang = vi.hoisted(() => ({ now: "en" }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => lang.now }));

import app from "@/i18n/strings/app.json";
import { wordsFor } from "@/i18n/app-words";
import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { parseReplyPrice, readReplyPrice, type ReplyPrice } from "@/lib/api/reply-price";

import { REPLY_KINDS } from "@/lib/billing/reply-kinds";
import { replyNotice } from "@/lib/billing/reply-notice";
import { parseStatement } from "@/lib/api/credits";
import { statementInWords } from "@/lib/credits/statement-words";
import { parseNeedsYouItem } from "@/lib/api/today";

import { AutoReply } from "../assistant/AutoReply";
import { AutonomyChoice } from "../assistant-autonomy/AutonomyChoice";
import { Statement } from "../credits/Statement";
import { HowYouPay } from "./HowYouPay";
import { ReplyPriceForOwner } from "./ReplyPriceForOwner";
import { ReplyPriceCard, ReplyPriceLines } from "./ReplyPriceLines";

const T = "11111111-1111-4111-8111-111111111111";
const ANSWER = { enabled: true, used: 120, free_limit: 300, has_paid_number: true, resets_on: "2027-01-10", price_credits_per_100: 15, charged_credits: 0, wallet_credits: 1240, low_credits: false };
const LANGS = ["en", "te", "hi", "kn"] as const;
const P = (over: object = {}): ReplyPrice => parseReplyPrice({ ...ANSWER, ...over }) as ReplyPrice;
const ADD = <button type="button">Add credits</button>;
const draw = (over: object = {}, lang: (typeof LANGS)[number] = "en") => renderToStaticMarkup(<ReplyPriceLines price={P(over)} words={wordsFor(lang, ["rp."])} lang={lang} add={ADD} />);
afterEach(() => api.mockReset());

describe("reading the answer", () => {
  it("asks the one route and reads every field", async () => {
    api.mockResolvedValue(ANSWER);
    expect(await readReplyPrice("tok", T)).toEqual({ used: 120, freeLimit: 300, hasPaidNumber: true, resetsOn: "2027-01-10", per100: 15, charged: 0, credits: 1240, lowCredits: false });
    expect(api).toHaveBeenCalledWith(`/v1/tenants/${T}/billing/auto-replies`, "tok");
  });
  it("says nothing while the charging is off, when the route is not there, and when the answer does not add up; a rejected session is passed on", async () => {
    api.mockResolvedValue({ enabled: false });
    expect(await readReplyPrice("tok", T)).toBeNull();
    api.mockRejectedValue(new ApiRequestError(404, "not_found", "no"));
    expect(await readReplyPrice("tok", T)).toBeNull();
    for (const over of [{ used: -1 }, { resets_on: "2027-13-10" }, { price_credits_per_100: "15" }, { wallet_credits: null }]) {
      api.mockResolvedValue({ ...ANSWER, ...over });
      expect(await readReplyPrice("tok", T), JSON.stringify(over)).toBeNull();
    }
    api.mockRejectedValue(new ApiAuthError("out"));
    await expect(readReplyPrice("tok", T)).rejects.toThrow(ApiAuthError);
  });
});

describe("the lines", () => {
  it("under 80 %: used of free, what comes after, the day; no credits and no button", () => {
    const html = draw();
    expect(html).toContain("120 of 300 free replies used this month.");
    expect(html).toContain("After the free ones: 15 credits per 100 replies. The free replies start again on 10 January.");
    expect(html).not.toMatch(/Credits left|Add credits|Credits taken/);
  });
  it("from 80 % exactly: the credits left and Add credits; the warning only when the API says low", () => {
    expect(draw({ used: 239 })).not.toContain("Credits left");
    const html = draw({ used: 240 });
    expect(html).toContain("Credits left: 1,240.");
    expect(html).toContain("Add credits");
    expect(html).not.toContain("Credits are low");
    expect(draw({ used: 240, low_credits: true, wallet_credits: 3.5 })).toMatch(/Credits left: 3\.5\..*Credits are low/);
  });
  it("after the free ones: what was taken; without a paid number: charged from the first one, no free ones named", () => {
    const over = draw({ used: 300, charged_credits: 12.45 });
    expect(over).toContain("300 of 300 free replies used this month.");
    expect(over).toContain("Now 100 replies cost 15 credits.");
    expect(over).toContain("Credits taken this month: 12.45.");
    const none = draw({ has_paid_number: false, free_limit: 0, used: 0 });
    expect(none).toContain("charged from the first one: 15 credits per 100");
    expect(none).not.toMatch(/free|Credits taken/);
    expect(none).toContain("Credits left");
  });
  it("in four languages every number is the answer's own", () => {
    for (const lang of LANGS)
      for (const over of [{ used: 77, free_limit: 90 }, { used: 95, free_limit: 90, charged_credits: 7, low_credits: true }, { has_paid_number: false, used: 5, charged_credits: 7 }]) {
        const html = draw({ price_credits_per_100: 23, ...over }, lang);
        expect(html).toContain("23");
        expect(html, lang).not.toMatch(/\{\w+\}|\brp\.|300|\b15\b/);
      }
  });
  it("on Billing it is a card under the page's own words; where the switch is, only the Owner gets the way to Billing", () => {
    expect(renderToStaticMarkup(<ReplyPriceCard price={P()} words={wordsFor("en", ["rp."], ["ar.title"])} lang="en" />)).toContain("Automatic replies");
    const at = (owner: boolean) => renderToStaticMarkup(<ReplyPriceForOwner price={P({ used: 300 })} lang="en" base="/app/tenants/x" owner={owner} />);
    expect(at(true)).toContain('href="/app/tenants/x/billing"');
    expect(at(true)).not.toContain("underline");
    expect(at(false)).not.toContain("href=");
  });
  it("stands right above the switch that turns automatic replies on, and above Save of the three choices; nothing there while they cost nothing", () => {
    const cost = <ReplyPriceForOwner price={P({ used: 0 })} lang="en" base="/x" owner />;
    const off = { enabled: false, changedAt: null, answeredToday: 0, heldToday: 0, dailyLimit: 5000, rules: [] };
    const sw = (c: React.ReactNode, canEdit = true) => renderToStaticMarkup(<AutoReply words={wordsFor("en", ["ar."])} initial={off} canEdit={canEdit} change={vi.fn()} securityHref="/s" cost={c} />);
    expect(sw(cost)).toMatch(/15 credits per 100 replies.*Turn on automatic replies/);
    expect(sw(cost, false)).toContain("15 credits per 100 replies");
    expect(sw(null)).not.toContain("reply-cost");
    const three = (c: React.ReactNode) => renderToStaticMarkup(<AutonomyChoice words={wordsFor("en", ["sg."])} initial={{ level: "ask_all", autoReply: false, bookVisits: false, saved: true }} canEdit save={vi.fn()} rulesHref="/r" cost={c} />);
    expect(three(cost)).toMatch(/15 credits per 100 replies.*data-part="autonomy-save"/);
    expect(three(null)).not.toContain("reply-cost");
  });
  it("How paying works says it only while the charging is on", () => {
    for (const lang of LANGS) {
      const words = wordsFor(lang, ["payhow."]);
      const on = renderToStaticMarkup(<HowYouPay words={words} numberFee="499" payable replies={{ free: "90", price: "23" }} />);
      expect(on).toMatch(/data-part="pay-replies".*90.*23.*data-part="pay-own-replies"/);
      expect(renderToStaticMarkup(<HowYouPay words={words} numberFee="499" payable replies={{ free: null, price: "23" }} />)).not.toContain("pay-replies");
      expect(renderToStaticMarkup(<HowYouPay words={words} numberFee="499" payable />)).not.toMatch(/pay-(own-)?replies/);
    }
  });
});

describe("the notices' words", () => {
  const dict = app as unknown as Record<string, Record<(typeof LANGS)[number], string>>;
  it.each(["reply_paid_from_first", "reply_free_80", "reply_free_used", "reply_free_used_add_credits", "reply_credits_low", "reply_credits_empty"])("%s has a title and one or two sentences in four languages, no number typed but the unit 100", (kind) => {
    for (const lang of LANGS) {
      expect(dict[`rn.${kind}.t`][lang]).toBeTruthy();
      const text = dict[`rn.${kind}.d`][lang];
      expect(text.replace(/\b100/g, ""), lang).not.toMatch(/\d/);
      expect(text.match(/[.।](?=\s|$)/g)?.length, `${lang} ${kind}`).toBeLessThanOrEqual(2);
    }
  });
  it("are worded from the API's ref in four languages; a ref that does not read keeps the API's own words", () => {
    for (const lang of LANGS)
      for (const kind of REPLY_KINDS) {
        const n = replyNotice(kind, "240|300|15|99.85|2027-01-21", lang) as { customer: string; summary: string };
        expect(`${n.customer} ${n.summary}`, `${lang} ${kind}`).not.toMatch(/\{\w+\}|\brn\./);
      }
    expect(replyNotice("reply_free_used", "300|300|15|99.85|2027-01-21", "en")).toEqual({ customer: "Your free replies are used", summary: "From now on, 15 credits per 100 automatic replies are taken from your credits. Free replies start again on 21 January." });
    expect(replyNotice("reply_credits_low", "310|300|15|9.85|2027-01-21", "en")).toMatchObject({ summary: expect.stringContaining("You have 9.85 credits left, for WhatsApp replies and for calls.") });
    for (const ref of [undefined, "", "a|b|c|d|e", "300|300|15|99"]) expect(replyNotice("reply_free_80", ref, "te")).toEqual({});
  });
  it("without a paid number: the price from the first reply, and what a paid number gives free", () => {
    expect(replyNotice("reply_paid_from_first", "0|0|23|40|2027-01-01", "en")).toEqual({ customer: "Automatic replies cost credits", summary: "You have no paid phone number, so 23 credits per 100 automatic replies are taken from your credits, from the first one. With a paid number, 300 a month are free." });
  });
  it("Today reads all six kinds (none is dropped or generic)", () => {
    for (const kind of REPLY_KINDS) expect(parseNeedsYouItem({ kind, id: T, customer: "x", city: null, agent: "followup_desk", summary: "s", at: "2026-12-29T10:00:00Z", amount_paise: null, target: { type: "billing", id: T }, ref: "240|300|15|99.85|2027-01-21" })).toMatchObject({ kind, customer: "Your balance", ref: "240|300|15|99.85|2027-01-21" });
  });
  it("the credit history (worded on the server) words the replies of a day and one paid back; other lines keep their label", async () => {
    const line = (ref: string) => ({ at: "2026-12-29T10:00:00Z", kind: "usage", label: "L", amount_paise: -15, amount_text: "0.15", balance_after_text: "9", invoice_number: null, ref });
    const s = parseStatement({ items: [line("auto_replies:2026-12-29:12"), line("reply:abc"), line("number:x")], has_more: false });
    expect(s.items.map((i) => i.replies)).toEqual([12, "back", undefined]);
    const html = renderToStaticMarkup(<Statement first={await statementInWords(s)} words={wordsFor("en", ["cr."])} base="/x" load={vi.fn()} />);
    for (const x of ["Automatic WhatsApp replies: 12", "Reply not delivered, credits back", ">L<"]) expect(html).toContain(x);
    lang.now = "te";
    const te = await statementInWords(s);
    lang.now = "en";
    expect(te.items.map((i) => i.label)).toEqual([app["cr.history.autoReplies"].te.replace("{n}", "12"), app["cr.history.replyBack"].te, "L"]);
    expect(te.items.every((i) => !("replies" in i))).toBe(true); // nothing left for the browser to word
  });
});
