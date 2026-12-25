import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SITE_LANGS } from "@/i18n/site-lang";
import { siteT } from "@/i18n/site";
import { SITE_PACKS, textIn } from "@/lib/site/packs";
import { WAITLIST_LANGS, WAITLIST_LANG_NAMES } from "@/lib/waitlist/types";

const offer = vi.fn(async (): Promise<{ pixelId: string } | null> => null);
vi.mock("@/app/ad-measurement-actions", () => ({ adMeasurementOffer: () => offer() }));
const loadPixel = vi.fn();
const trackLead = vi.fn();
const revokePixel = vi.fn();
vi.mock("@/lib/ads/meta-pixel", () => ({ loadPixel: (id: string) => loadPixel(id), revokePixel: () => revokePixel(), trackLead: (id: string) => trackLead(id), newEventId: () => "evt-12345678" }));

import { WaitlistForm } from "./WaitlistForm";
import { waitlistWords } from "./WaitlistSection";

afterEach(cleanup);
const draw = (lang: (typeof SITE_LANGS)[number], action = vi.fn(async () => ({ ok: true }) as const)) => {
  const t = siteT(lang);
  render(<WaitlistForm lang={lang} types={SITE_PACKS.map((p) => ({ slug: p.slug, name: textIn(p.names, lang) })).concat([{ slug: "other", name: t("contact.type.other") }])} langs={WAITLIST_LANGS.map((code) => ({ code, name: WAITLIST_LANG_NAMES[code] }))} words={waitlistWords(t)} action={action} privacyHref="/privacy" />);
  return { t, action };
};
const fill = (t: ReturnType<typeof siteT>) => {
  fireEvent.change(screen.getByLabelText(t("demo.name")), { target: { value: "Lakshmi" } });
  fireEvent.change(screen.getByLabelText(t("demo.city")), { target: { value: "Guntur" } });
  fireEvent.change(screen.getByLabelText(t("demo.contact")), { target: { value: "9876543210" } });
  fireEvent.click(document.querySelector('[data-part="consent"]') as HTMLElement); // the consent box is never ticked for the visitor
};

describe("Book a demo / join the waitlist (job DQ)", () => {
  describe("the optional ad tick (docs/contracts/ad-measurement.md, browser half)", () => {
    it("is not there unless the server offers it; then it is unticked, separate from the marketing box, and the pixel loads only after the tick", async () => {
      offer.mockResolvedValueOnce(null);
      draw("en");
      await waitFor(() => expect(offer).toHaveBeenCalled());
      expect(document.querySelector('[data-part="ad-optin"]')).toBeNull();
      cleanup();
      offer.mockResolvedValueOnce({ pixelId: "1857738698678366" });
      draw("en");
      await waitFor(() => expect(document.querySelector('[data-part="ad-optin"]')).not.toBeNull());
      const tick = document.querySelector('[data-part="ad-optin"]') as HTMLInputElement;
      expect(tick.checked).toBe(false);
      expect(document.querySelector('[data-part="marketing-optin"]')).not.toBe(tick);
      expect(screen.getByText(/Tell Meta that I signed up, to measure Stack19.s adverts\. My e-mail and phone are sent only in scrambled form\. \(Optional\)/)).toBeInTheDocument();
      expect(loadPixel).not.toHaveBeenCalled();
      fireEvent.click(tick);
      expect(loadPixel).toHaveBeenCalledWith("1857738698678366");
      fireEvent.click(tick); // unticked: the consent is taken back
      expect(revokePixel).toHaveBeenCalledTimes(1);
    });
    it("ticked: the post carries one event id with the page, and the pixel's Lead goes with the same id only after the sign-up succeeds; unticked: neither", async () => {
      offer.mockResolvedValue({ pixelId: "1857738698678366" });
      const { t, action } = draw("en", vi.fn(async () => ({ ok: true, fresh: true }) as const));
      await waitFor(() => expect(document.querySelector('[data-part="ad-optin"]')).not.toBeNull());
      fill(t);
      fireEvent.click(document.querySelector('[data-part="ad-optin"]') as HTMLElement);
      fireEvent.click(screen.getByRole("button", { name: t("demo.submit") }));
      await waitFor(() => expect(action).toHaveBeenCalled());
      expect((action.mock.calls[0] as unknown[])[0]).toMatchObject({ adMeasurement: { consent: true, eventId: "evt-12345678", pageUrl: expect.stringMatching(/^http/) } });
      await waitFor(() => expect(trackLead).toHaveBeenCalledWith("evt-12345678"));
      cleanup();
      trackLead.mockClear();
      const second = draw("en", vi.fn(async () => ({ ok: true, fresh: true }) as const));
      await waitFor(() => expect(document.querySelector('[data-part="ad-optin"]')).not.toBeNull());
      fill(second.t);
      fireEvent.click(screen.getByRole("button", { name: second.t("demo.submit") }));
      await waitFor(() => expect(second.action).toHaveBeenCalled());
      expect((second.action.mock.calls[0] as unknown[])[0]).not.toHaveProperty("adMeasurement");
      expect(trackLead).not.toHaveBeenCalled();
      offer.mockReset();
      offer.mockResolvedValue(null);
    });
    it("a repeat sign-up (already joined) sends no browser Lead: the server sends nothing for it either", async () => {
      offer.mockResolvedValue({ pixelId: "1857738698678366" });
      const { t, action } = draw("en", vi.fn(async () => ({ ok: true, fresh: false }) as const));
      await waitFor(() => expect(document.querySelector('[data-part="ad-optin"]')).not.toBeNull());
      fill(t);
      fireEvent.click(document.querySelector('[data-part="ad-optin"]') as HTMLElement);
      fireEvent.click(screen.getByRole("button", { name: t("demo.submit") }));
      await waitFor(() => expect(action).toHaveBeenCalled());
      await waitFor(() => expect(document.querySelector('[data-part="waitlist-thanks"]')).not.toBeNull());
      expect(trackLead).not.toHaveBeenCalled();
      offer.mockReset();
      offer.mockResolvedValue(null);
    });
  });

  it("has the fields the API needs, and the marketing box is NOT ticked", () => {
    const { t } = draw("en");
    for (const k of ["demo.name", "contact.type", "demo.city", "demo.contact", "demo.lang"] as const) expect(screen.getByLabelText(t(k))).toBeInTheDocument();
    const box = document.querySelector('[data-part="marketing-optin"]') as HTMLInputElement;
    expect(box).not.toBeChecked();
    expect(document.querySelector('[data-part="consent"]')).not.toBeChecked();
    expect(screen.getByText(t("demo.consent"))).toBeInTheDocument();
    expect(screen.getByText(t("demo.marketing"))).toBeInTheDocument();
    expect(screen.getByRole("link", { name: t("contact.privacy") })).toHaveAttribute("href", "/privacy");
    expect(screen.getAllByRole("checkbox")).toHaveLength(2); // the consent to be contacted about early access (required) and the optional marketing one, both unticked
  });

  it("offers the three business types and 'something else', and six languages in their own script", () => {
    draw("en");
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(expect.arrayContaining(["Something else", "English", "తెలుగు", "हिन्दी", "ಕನ್ನಡ", "தமிழ்", "മലയാളം"]));
    expect(screen.getAllByRole("option")).toHaveLength(SITE_PACKS.length + 1 + 6);
  });

  it("sends marketing as false when the box is left alone, and true only when the visitor ticks it", async () => {
    const { t, action } = draw("en");
    fill(t);
    fireEvent.click(screen.getByRole("button", { name: t("demo.submit") }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    expect(action).toHaveBeenLastCalledWith({ name: "Lakshmi", businessType: SITE_PACKS[0].slug, city: "Guntur", contact: "9876543210", language: "en", consent: true, marketingOptIn: false, website: "", turnstileToken: null });
    cleanup();
    const second = draw("en");
    fill(second.t);
    fireEvent.click(document.querySelector('[data-part="marketing-optin"]') as HTMLElement);
    fireEvent.click(screen.getByRole("button", { name: second.t("demo.submit") }));
    await waitFor(() => expect(second.action).toHaveBeenCalledTimes(1));
    expect(second.action).toHaveBeenLastCalledWith(expect.objectContaining({ marketingOptIn: true }));
  });

  it("the page's language is the language preselected", async () => {
    const { t, action } = draw("kn");
    fill(t);
    fireEvent.click(screen.getByRole("button", { name: t("demo.submit") }));
    await waitFor(() => expect(action).toHaveBeenCalled());
    expect(action).toHaveBeenLastCalledWith(expect.objectContaining({ language: "kn" }));
  });

  it.each(SITE_LANGS)("%s: after a good answer the form is replaced by the thank-you in that language", async (lang) => {
    const { t } = draw(lang);
    fill(t);
    fireEvent.click(screen.getByRole("button", { name: t("demo.submit") }));
    expect(await screen.findByText(t("demo.thanks.t"))).toBeInTheDocument();
    expect(screen.getByText(t("demo.thanks.d"))).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: t("demo.submit") })).toBeNull();
  });

  it.each([
    ["name", "demo.err.name"],
    ["city", "demo.err.city"],
    ["consent", "demo.err.consent"],
    ["contact", "demo.err.contact"],
    ["rate", "contact.err.rate"],
    ["down", "demo.err.down"],
  ] as const)("a refusal '%s' is said in the page's language and the form stays", async (error, key) => {
    const { t } = draw("hi", vi.fn(async () => ({ ok: false, error }) as never));
    fill(t);
    fireEvent.click(screen.getByRole("button", { name: t("demo.submit") }));
    expect(await screen.findByRole("alert")).toHaveTextContent(t(key));
    await waitFor(() => expect(screen.getByRole("button", { name: t("demo.submit") })).toBeEnabled());
  });

  it("the button is on from the start and names what is missing, top to bottom, the robot check last; nothing is sent before (site audit, 22 Dec 2026)", async () => {
    const t = siteT("te");
    const action = vi.fn(async () => ({ ok: true }) as const);
    render(<WaitlistForm lang="te" types={[{ slug: "other", name: t("contact.type.other") }]} langs={[{ code: "te", name: "తెలుగు" }]} words={waitlistWords(t)} action={action} privacyHref="/privacy" turnstile="site-key" />);
    const button = screen.getByRole("button", { name: t("demo.submit") });
    const steps = [
      ["demo.err.name", () => fireEvent.change(screen.getByLabelText(t("demo.name")), { target: { value: "Lakshmi" } })],
      ["demo.err.city", () => fireEvent.change(screen.getByLabelText(t("demo.city")), { target: { value: "Guntur" } })],
      ["demo.err.contact", () => fireEvent.change(screen.getByLabelText(t("demo.contact")), { target: { value: "9876543210" } })],
      ["demo.err.consent", () => fireEvent.click(document.querySelector('[data-part="consent"]') as HTMLElement)],
      ["contact.err.check", () => undefined],
    ] as const;
    for (const [missing, fix] of steps) {
      expect(button).toBeEnabled();
      fireEvent.click(button);
      expect(await screen.findByRole("alert"), missing).toHaveTextContent(t(missing));
      fix();
    }
    expect(action).not.toHaveBeenCalled();
  });

  it("without the consent box ticked nothing is sent, and the form says so in the page's language", async () => {
    const { t, action } = draw("te");
    fireEvent.change(screen.getByLabelText(t("demo.name")), { target: { value: "Lakshmi" } });
    fireEvent.change(screen.getByLabelText(t("demo.city")), { target: { value: "Guntur" } });
    fireEvent.change(screen.getByLabelText(t("demo.contact")), { target: { value: "9876543210" } });
    fireEvent.click(screen.getByRole("button", { name: t("demo.submit") }));
    expect(await screen.findByRole("alert")).toHaveTextContent(t("demo.err.consent"));
    expect(action).not.toHaveBeenCalled();
  });

  it("a script that fills the hidden field is passed on so the server can drop it; a person never sees the field", () => {
    draw("en");
    const trap = document.querySelector('input[name="website"]') as HTMLInputElement;
    expect(trap.closest("[aria-hidden='true']")).not.toBeNull();
    expect(trap).toHaveAttribute("tabindex", "-1");
  });
});
