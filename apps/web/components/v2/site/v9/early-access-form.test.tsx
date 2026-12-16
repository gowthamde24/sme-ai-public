// @vitest-environment node
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/components/v2/site/LazyIslands", () => ({ WaitlistForm: (p: { privacyHref: string }) => <form data-part="waitlist-form" data-privacy={p.privacyHref} /> }));

import { siteT } from "@/i18n/site";

import { V9Cta } from "./generated";

afterEach(() => vi.unstubAllEnvs());
const action = async () => ({ ok: true as const, status: "joined" as const });

describe("the early-access section at the foot of the home page (9 Dec 2026)", () => {
  it("is the real form when the waitlist is on, with the e-mail line kept as the fallback", () => {
    vi.stubEnv("WAITLIST", "mock");
    for (const lang of ["en", "te", "hi", "kn"] as const) {
      const html = renderToStaticMarkup(<V9Cta t={siteT(lang)} lang={lang} waitlist={action as never} />);
      expect(html, lang).toContain('data-part="waitlist-form"');
      expect(html, lang).toContain('data-privacy="/privacy"');
      expect(html, lang).toContain("support@");
      expect(html, lang).not.toContain("mailto:support@stack19.com?subject=Early%20access");
    }
  });
  it("is the e-mail button as before while the waitlist is off (nothing is switched on by this change)", () => {
    vi.stubEnv("WAITLIST", "off");
    const html = renderToStaticMarkup(<V9Cta t={siteT("en")} lang="en" waitlist={action as never} />);
    expect(html).not.toContain('data-part="waitlist-form"');
    expect(html).toContain("mailto:");
    expect(renderToStaticMarkup(<V9Cta t={siteT("en")} lang="en" />)).toContain("mailto:");
  });
});
