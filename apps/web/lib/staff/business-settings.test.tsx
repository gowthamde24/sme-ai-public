import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { BusinessSettings } from "@/components/v2/app/staff/BusinessSettings";

import { parseBusinessSettings, readBusinessSettings, sampleBusinessSettingsJson } from "./business-settings";

const NOW = new Date("2026-12-18T12:00:00Z");
const group = (gs: ReturnType<typeof parseBusinessSettings>, key: string) => gs.find((g) => g.key === key)!;
const row = (gs: ReturnType<typeof parseBusinessSettings>, key: string, label: string) => group(gs, key).rows.find((r) => r.label === label)?.value;
afterEach(() => vi.unstubAllEnvs());

describe("a business's settings, read-only (C1's #1572 admin_business_settings)", () => {
  it("turns every part into plain rows: yes/no, India dates, call hours, masked contacts, rupees", () => {
    const gs = parseBusinessSettings(sampleBusinessSettingsJson(NOW));
    expect(gs.map((g) => g.key)).toEqual(["account", "privacy", "assistant", "calling", "whatsapp", "team", "numbers", "verification", "billing", "sources"]);
    expect(gs.every((g) => !g.unknown)).toBe(true);
    expect(row(gs, "account", "Owner's e-mail confirmed")).toBe("Yes");
    expect(row(gs, "account", "Phone number")).toBe("ready");
    expect(group(gs, "account").lists[0]!.items).toContain("terms · version 2026-12-14 · 6 Dec");
    expect(row(gs, "assistant", "Helpers switched off")).toBe("follow up");
    expect(row(gs, "calling", "Call hours")).toBe("10:00 to 21:00 (India time)");
    expect(row(gs, "whatsapp", "Account")).toContain("+91 98••• ••210");
    expect(group(gs, "numbers").lists[0]!.items[0]).toMatch(/^ending 2464 · calls on · voicelink · bought .* · ₹499 a month$/);
    expect(row(gs, "billing", "Plan")).toBe("Pay per use (no plan)");
    expect(row(gs, "billing", "AI spend cap")).toBe("₹50 a day");
    expect(group(gs, "privacy").lists.map((l) => l.items.length)).toEqual([0, 0]);
  });

  it("one part in a shape it does not know is 'Not known' on its own; the others still show", () => {
    const json = { ...sampleBusinessSettingsJson(NOW), calling: "nope", team: { members: "x" } };
    const gs = parseBusinessSettings(json);
    expect(group(gs, "calling").unknown).toBe(true);
    expect(group(gs, "team").unknown).toBeFalsy(); // a list that is not a list reads as empty
    expect(group(gs, "team").lists[0]!.items).toEqual([]);
    expect(group(gs, "assistant").unknown).toBeFalsy();
    expect(parseBusinessSettings(null).every((g) => g.unknown || g.key === "verification")).toBe(true);
  });

  it("no verification yet reads 'Not started'; odd values read 'Not set', never raw text", () => {
    const gs = parseBusinessSettings({ ...sampleBusinessSettingsJson(NOW), verification: null, assistant: { live: "maybe", name: "<b>x</b>".repeat(40) } });
    expect(row(gs, "verification", "State")).toBe("Not started");
    expect(row(gs, "assistant", "Live")).toBe("Not set");
    expect(row(gs, "assistant", "Name")!.length).toBeLessThanOrEqual(60);
  });

  it("the card: one box per part, a 'Not known' line for an unknown part, no buttons", () => {
    const gs = parseBusinessSettings({ ...sampleBusinessSettingsJson(NOW), billing: 5 });
    const html = renderToStaticMarkup(<BusinessSettings groups={gs} />);
    expect(html).toContain('data-part="business-settings"');
    expect(html).toContain('data-group="numbers"');
    expect(html.match(/data-part="group-unknown"/g)).toHaveLength(1);
    expect(html).not.toContain("<button");
    expect(html).not.toContain("<form");
  });

  it("the sample refuses what the API refuses: owner and support only, and only with the open access", async () => {
    vi.stubEnv("STAFF_CONSOLE", "mock");
    expect((await readBusinessSettings("support", "t", "mock-access-t")).ok).toBe(true);
    expect(await readBusinessSettings("finance", "t", "mock-access-t")).toMatchObject({ ok: false });
    expect(await readBusinessSettings("owner", "t", "guess")).toMatchObject({ ok: false, failure: "access_required" });
  });
});
