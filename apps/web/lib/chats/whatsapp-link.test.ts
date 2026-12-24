import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiAuthError } from "@/lib/api/client";
import { parseAccount } from "@/lib/api/whatsapp";

const getWhatsappAccount = vi.fn();
const readChannels = vi.fn();
vi.mock("@/lib/api/whatsapp", async (orig) => ({ ...(await orig<typeof import("@/lib/api/whatsapp")>()), getWhatsappAccount: (...a: unknown[]) => getWhatsappAccount(...a) }));
vi.mock("@/lib/employees/channels", () => ({ readChannels: (...a: unknown[]) => readChannels(...a) }));

import { readWhatsappLink } from "./whatsapp-link";

const account = (over: Record<string, unknown> = {}) => parseAccount({ configured: true, status: "active", waba_id: "1", phone_number_id: "2", display_phone: null, coexistence: true, token_ref: "ref", token_available: true, updated_at: null, ...over });

describe("can this business send on WhatsApp now", () => {
  beforeEach(() => vi.clearAllMocks());
  it.each([
    [account(), { connected: true, phoneApp: true }],
    [account({ coexistence: false }), { connected: true, phoneApp: false }],
    [account({ status: "disabled" }), { connected: false, phoneApp: true }],
    [account({ status: "pending" }), { connected: false, phoneApp: true }],
    [account({ token_available: false }), { connected: false, phoneApp: true }],
    [account({ number_moved: true }), { connected: false, phoneApp: true }],
    [parseAccount({ configured: false }), { connected: false, phoneApp: false }],
  ])("Owner and Admin: the account decides (%#)", async (a, want) => {
    getWhatsappAccount.mockResolvedValue(a);
    expect(await readWhatsappLink("tok", "t", true)).toEqual(want);
    expect(readChannels).not.toHaveBeenCalled();
  });
  it("Sales: the channels any member may read, never the account", async () => {
    readChannels.mockResolvedValue({ whatsappConnection: { connected: false } });
    expect(await readWhatsappLink("tok", "t", false)).toEqual({ connected: false, phoneApp: false });
    expect(getWhatsappAccount).not.toHaveBeenCalled();
  });
  it("a read that fails claims nothing; a lost session goes on to sign-in", async () => {
    getWhatsappAccount.mockRejectedValue(new Error("down"));
    expect(await readWhatsappLink("tok", "t", true)).toEqual({ connected: null, phoneApp: false });
    readChannels.mockResolvedValue(null);
    expect(await readWhatsappLink("tok", "t", false)).toEqual({ connected: null, phoneApp: false });
    getWhatsappAccount.mockRejectedValue(new ApiAuthError("x"));
    await expect(readWhatsappLink("tok", "t", true)).rejects.toThrow();
  });
});
