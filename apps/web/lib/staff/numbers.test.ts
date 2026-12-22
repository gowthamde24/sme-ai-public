import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u1", accessToken: "tok" }) }));

import { ApiContractError } from "@/lib/api/client";

import { checkExpiry, parseExpiries, parseExpiry, parseStock, readExpiries, readStock, removeExpiry, sampleExpiriesJson, sampleStockJson, setExpiry } from "./numbers";
import { rupees } from "./numbers-words";

const NOW = Date.parse("2026-12-16T06:00:00Z");
const keep = { ...process.env };
beforeEach(() => {
  process.env.STAFF_CONSOLE = "mock";
});
afterEach(() => {
  process.env = { ...keep };
});

describe("the telephony answers (C1's admin-numbers-channels.md)", () => {
  it("reads the stock, with every live figure null when VoiceLink is not set up", () => {
    const s = parseStock(sampleStockJson(NOW));
    expect(s).toMatchObject({ freeChannels: 2, walletInr: 812.5, walletProvider: "plivo", lowLimitInr: 300, voicelinkWalletInr: 4000, voicelinkFreeChannels: 5, voicelinkReason: null });
    expect(s.forSale).toMatchObject({ mobile: 7, landline: 100, atLeast: true });
    expect(s.ourNumbers[0]).toMatchObject({ display: "+91 94294 92464", type: "Mobile", daysLeft: 15, expired: false, inUse: true });
    const empty = parseStock({ free_channels: null, channels_seen_at: null, wallet_inr: null, wallet_seen_at: null, wallet_provider: null, low_limit_inr: 300, numbers_for_sale: null, voicelink_wallet_inr: null, voicelink_free_channels: null, our_numbers: [], voicelink_reason: "not_set_up" });
    expect(empty).toMatchObject({ freeChannels: null, walletInr: null, forSale: null, voicelinkReason: "not_set_up", ourNumbers: [] });
  });
  it("refuses any other shape", () => {
    const good = sampleStockJson(NOW);
    for (const broken of [{ ...good, wallet_inr: "812" }, { ...good, voicelink_reason: "down" }, { ...good, low_limit_inr: null }, { ...good, our_numbers: null }, { ...good, our_numbers: [{ ...good.our_numbers[0], expires_on: "31/12/2026" }] }, { ...good, numbers_for_sale: { mobile: 1, landline: 2 } }]) {
      expect(() => parseStock(broken), JSON.stringify(broken).slice(0, 80)).toThrow(ApiContractError);
    }
  });
  it("reads the expiry dates and refuses an unknown provider, kind or state", () => {
    const items = parseExpiries(sampleExpiriesJson(NOW));
    expect(items[0]).toMatchObject({ provider: "voicelink", kind: "did", label: "+919429492464", daysLeft: 6, state: "soon" });
    const one = sampleExpiriesJson(NOW).items[0];
    for (const broken of [{ ...one, provider: "airtel" }, { ...one, kind: "sim" }, { ...one, state: "late" }, { ...one, expires_on: "2026-12-31T00:00:00Z" }]) expect(() => parseExpiry(broken)).toThrow(ApiContractError);
  });
  it("the owner's form is checked as the API checks it", () => {
    const ok = { provider: "voicelink", kind: "did", label: " +919429492464 ", expiresOn: "2026-12-31", reason: "Renewed for a month" };
    expect(checkExpiry(ok)).toEqual({ provider: "voicelink", kind: "did", label: "+919429492464", expiresOn: "2026-12-31", reason: "Renewed for a month" });
    for (const bad of [{ ...ok, provider: "airtel" }, { ...ok, kind: "sim" }, { ...ok, label: "" }, { ...ok, label: "<b>x</b>" }, { ...ok, label: "x".repeat(81) }, { ...ok, expiresOn: "31-12-2026" }, { ...ok, reason: "ok" }, null, "x"]) expect(checkExpiry(bad)).toBeNull();
  });
  it("rupees", () => {
    expect([rupees(4000), rupees(812.5), rupees(100000)]).toEqual(["₹4,000", "₹812.50", "₹1,00,000"]);
  });
});

describe("who may (the sample refuses what the API refuses)", () => {
  it("owner, support and finance read; a viewer is refused", async () => {
    for (const role of ["owner", "support", "finance"] as const) {
      expect((await readStock(role)).ok).toBe(true);
      expect((await readExpiries(role)).ok).toBe(true);
    }
    const viewer = await readStock("viewer");
    expect(viewer.ok ? null : viewer.failure).toBe("no_access");
  });
  it("only the owner sets or removes a date", async () => {
    const input = { provider: "voicelink" as const, kind: "did" as const, label: "+919429492464", expiresOn: "2027-01-31", reason: "Renewed" };
    for (const role of ["support", "finance"] as const) {
      const got = await setExpiry(role, input);
      expect(got.ok ? null : got.failure).toBe("no_access");
    }
    expect((await setExpiry("owner", input)).ok).toBe(true);
    expect((await removeExpiry("owner", sampleExpiriesJson().items[0].id, "Number given back")).ok).toBe(true);
    const gone = await removeExpiry("owner", "5e0c1a2b-0000-4000-8000-000000000077", "Number given back");
    expect(gone.ok ? null : gone.failure).toBe("not_found");
  });
});
