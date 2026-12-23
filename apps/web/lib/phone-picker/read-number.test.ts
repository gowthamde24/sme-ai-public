import { beforeEach, describe, expect, it, vi } from "vitest";

const request = vi.fn();
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => request(...a) }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { readNumber } from "./source";

const T = "55555555-5555-4555-8555-555555555555";
// the answer of GET /numbers for the shop's own line (C1, 10 Dec: provider voicelink, inbound on, no label, no purchase row)
const SHOP = { numbers: [{ id: "66666666-6666-4666-8666-666666666666", number: "+919429492464", display: "+91 94294 92464", type: "mobile", state: "calls_on", label: null }] };
beforeEach(() => request.mockReset());

describe("The Phone numbers page without a picker: what it reads", () => {
  it("shows the shop's line exactly as C1 reads it", async () => {
    request.mockResolvedValue(SHOP);
    expect(await readNumber("tok", T)).toEqual({ mode: "ok", own: { number: "+919429492464", display: "+91 94294 92464", type: "mobile", state: "calls_on", label: null, id: "66666666-6666-4666-8666-666666666666" } }); // the line's id (Release this number needs it)
  });

  it("carries the API's rent warning from the top of the same answer (C1's #1709), and none without the fields", async () => {
    request.mockResolvedValue({ ...SHOP, next_rent_paise: 49900, next_rent_due_on: "2027-01-18", rent_shortfall_paise: 41100 });
    expect(await readNumber("tok", T)).toMatchObject({ mode: "ok", rent: { duePaise: 49900, dueOn: "2027-01-18", shortfallPaise: 41100 } });
    request.mockResolvedValue({ ...SHOP, next_rent_paise: 49900, next_rent_due_on: "2027-01-18", rent_shortfall_paise: 0 });
    expect(await readNumber("tok", T)).not.toHaveProperty("rent");
  });

  it("says there is no number only when the API answered with none", async () => {
    request.mockResolvedValue({ numbers: [] });
    expect(await readNumber("tok", T)).toEqual({ mode: "ok", own: null });
  });

  it("an API that cannot answer (503 numbers_unavailable: the buying side is not set up) is NOT 'no number': it is unread", async () => {
    request.mockRejectedValueOnce(new ApiRequestError(503, "numbers_unavailable", "This is not available right now."));
    expect(await readNumber("tok", T)).toEqual({ mode: "unread" });
  });

  it("a lost session is still passed on", async () => {
    request.mockRejectedValueOnce(new ApiAuthError());
    await expect(readNumber("tok", T)).rejects.toBeInstanceOf(ApiAuthError);
  });
});
