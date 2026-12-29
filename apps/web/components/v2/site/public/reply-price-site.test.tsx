import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { htmlText } from "@/test/html-text";

vi.mock("@/components/v2/site/v9/lazy", async (orig) => ({ ...(await orig<typeof import("@/components/v2/site/v9/lazy")>()), FaqClient: ({ items }: { items: { q: string; a: string }[] }) => items.map((i) => <p key={i.q}>{i.q} {i.a}</p>) }));

import { pubT } from "@/i18n/public";
import { siteT } from "@/i18n/site";

import { PricingPublic } from "./PublicPages";

const LANGS = ["en", "te", "hi", "kn"] as const;
const draw = (lang: (typeof LANGS)[number] = "en", launched = true) => htmlText(renderToStaticMarkup(<PricingPublic t={siteT(lang, launched)} p={pubT(lang, launched)} lang={lang} launched={launched} />)).replace(/\s+/g, " ");
afterEach(() => vi.unstubAllEnvs());

/** The other prices on the public Pricing page (29 Dec 2026): the extra line is live and always shown; the reply price waits for SITE_REPLY_PRICE=1 (it goes live with the charging). */
describe("other prices", () => {
  it("the extra line's price is there without any switch, in the list and as a question; not one word about what replies cost", () => {
    vi.stubEnv("SITE_REPLY_PRICE", "");
    for (const lang of LANGS) expect(draw(lang).match(/199/g)?.length, lang).toBeGreaterThanOrEqual(2);
    const t = draw();
    expect(t).toContain("Extra line (one more call at the same time) 199 credits a month");
    expect(t).toContain("Another business number 499 credits a month");
    expect(t).toContain("WhatsApp messages are charged at Meta's rates.");
    expect(t).not.toMatch(/Automatic WhatsApp|per 100|Replies you type|300/);
  });
  it.each(["0", "true", "mock"])("SITE_REPLY_PRICE=%s is off too", (v) => {
    vi.stubEnv("SITE_REPLY_PRICE", v);
    expect(draw()).not.toMatch(/per 100/);
  });
  it("with SITE_REPLY_PRICE=1: free ones, the price after them, own replies free, WhatsApp's fees to Meta without a rate", () => {
    vi.stubEnv("SITE_REPLY_PRICE", "1");
    const t = draw();
    expect(t).toContain("300 a month free with a paid number, then 15 credits per 100");
    expect(t).toContain("Replies you type yourself Free");
    expect(t).toContain("WhatsApp's own fees You pay these directly to Meta");
    expect(t).toContain("Meta's WhatsApp fee is paid to Meta, with no markup from us. Replies the assistant writes and sends: with a paid number 300 a month free, then 15 credits per 100. Our team helps");
    expect(t).not.toContain("charged at Meta's rates");
    expect(draw("en", false)).toContain("then 15 credits per 100. Calls and WhatsApp are set up with you during early access.");
    expect(t).toContain("What do automatic WhatsApp replies cost?");
    for (const lang of LANGS) {
      expect(draw(lang), lang).toMatch(/300/);
      expect(draw(lang), lang).not.toMatch(/\{\w+\}|pub\.price/);
    }
  });
});
