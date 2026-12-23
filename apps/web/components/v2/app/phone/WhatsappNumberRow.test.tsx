import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";
import { parseAccount } from "@/lib/api/whatsapp";

import { WhatsappNumberRow } from "./WhatsappNumberRow";

afterEach(cleanup);
const href = "/app/tenants/t1/integrations/whatsapp";
const account = (status: string, token = true) => parseAccount({ configured: true, status, waba_id: "1234", phone_number_id: "5678", display_phone: "+1 555 188 6186", coexistence: false, token_ref: "WA_TOKEN", token_available: token, updated_at: null });

describe("the WhatsApp number on the Phone numbers page", () => {
  for (const lang of ["en", "te", "hi", "kn"] as const) {
    it(`${lang}: a connected number shows the number, Connected, and the link to its settings`, () => {
      const words = appDict(lang) as Record<string, string>;
      render(<WhatsappNumberRow account={account("active")} words={words} href={href} />);
      expect(screen.getByRole("heading", { name: words["phn.wa.title"] })).toBeTruthy();
      expect(document.body.textContent).toContain("+1 555 188 6186");
      expect(document.body.textContent).toContain(words["wa.state.connected"]);
      expect(screen.getByRole("link", { name: words["phn.wa.open"] })).toHaveAttribute("href", href);
      expect(document.body.textContent).not.toMatch(/phn\.wa|wa\.state/);
    });
  }
  it("not connected says so and offers Connect WhatsApp; switched off or a missing key is Needs attention; unread is no row", () => {
    const words = appDict("en") as Record<string, string>;
    const { container, rerender } = render(<WhatsappNumberRow account={parseAccount({ configured: false })} words={words} href={href} />);
    expect(container.textContent).toContain(words["wa.state.not_connected"]);
    expect(screen.getByRole("link", { name: words["phn.wa.connect"] })).toBeTruthy();
    rerender(<WhatsappNumberRow account={account("disabled")} words={words} href={href} />);
    expect(container.textContent).toContain(words["wa.state.needs_attention"]);
    expect(screen.getByRole("link", { name: "Connect WhatsApp again" })).toHaveAttribute("href", href);
    rerender(<WhatsappNumberRow account={account("active", false)} words={words} href={href} />);
    expect(container.textContent).toContain(words["wa.state.needs_attention"]);
    rerender(<WhatsappNumberRow account={account("pending")} words={words} href={href} />);
    expect(container.textContent).toContain(words["wa.state.connecting"]);
    rerender(<WhatsappNumberRow account={null} words={words} href={href} />);
    expect(container.textContent).toBe("");
  });
  for (const lang of ["en", "te", "hi", "kn"] as const) {
    it(`${lang}: switched off by the shop or by Meta says who, and offers Connect WhatsApp again (not "Open WhatsApp settings")`, () => {
      const words = appDict(lang) as Record<string, string>;
      for (const reason of ["by_owner", "by_meta"] as const) {
        const a = parseAccount({ configured: true, status: "disabled", disconnect_reason: reason, waba_id: "1234", phone_number_id: "5678", display_phone: "+1 555 188 6186", coexistence: false, token_ref: "WA_TOKEN", token_available: true });
        const { container, unmount } = render(<WhatsappNumberRow account={a} words={words} href={href} />);
        expect(container.textContent).toContain(words["wa.state.needs_attention"]);
        expect(container.querySelector('[data-part="wa-why"]')?.textContent).toBe(words[`wa.state.needs_attention.${reason}`]);
        expect(screen.getByRole("link", { name: words["phn.wa.again"] })).toHaveAttribute("href", href);
        expect(screen.queryByRole("link", { name: words["phn.wa.open"] })).toBeNull();
        unmount();
      }
    });
  }
  it("switched off with no reason (an older API) has no who-sentence and still offers Connect WhatsApp again", () => {
    const words = appDict("en") as Record<string, string>;
    const { container } = render(<WhatsappNumberRow account={account("disabled")} words={words} href={href} />);
    expect(container.querySelector('[data-part="wa-why"]')).toBeNull();
    expect(screen.getByRole("link", { name: "Connect WhatsApp again" })).toBeTruthy();
  });
});
