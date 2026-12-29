import { beforeEach, describe, expect, it, vi } from "vitest";

const requireUser = vi.fn();
const gstShop = vi.fn();
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`redirect:${to}`); } }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => requireUser() }));
vi.mock("@/lib/api/prices", async (orig) => ({ ...(await orig<typeof import("@/lib/api/prices")>()), gstShop: (...a: unknown[]) => gstShop(...a) }));

import { gstQuestionAction } from "./gst-actions";

const T = "11111111-1111-4111-8111-111111111111";
beforeEach(() => {
  vi.clearAllMocks();
  requireUser.mockResolvedValue({ accessToken: "tok" });
  gstShop.mockResolvedValue({ preview: true, replaceAnswered: false, catalogue: 1, entries: 0, lists: 0, listPrices: 0, alreadyAnswered: 0, changed: null });
});

/** Review of 29 Dec 2026: "Yes, included" with the box 'also change the answered ones' wrote a rate of null over a saved 5 %: those items could no longer be quoted. */
describe("the GST question: the rate of 'Yes, included'", () => {
  it("keeps a typed rate with the answer", async () => {
    await gstQuestionAction(T, { preview: false, answer: "included", rate: "5", replaceAnswered: false });
    expect(gstShop).toHaveBeenCalledWith("tok", T, { preview: false, gst_included: true, gst_bps: 500, replace_answered: false });
  });
  it("with 'also change the answered ones' and no rate: refused, nothing is sent", async () => {
    const r = await gstQuestionAction(T, { preview: false, answer: "included", rate: "", replaceAnswered: true });
    expect(r).toEqual({ ok: false, error: "needs_rate" });
    expect(gstShop).not.toHaveBeenCalled();
  });
  it("without the box and without a rate: fills only the unanswered ones with 'included' (no rate to overwrite)", async () => {
    await gstQuestionAction(T, { preview: true, answer: "included", rate: "", replaceAnswered: false });
    expect(gstShop).toHaveBeenCalledWith("tok", T, { preview: true, gst_included: true, gst_bps: null, replace_answered: false });
  });
  it("a rate with two decimals is refused before the API is asked", async () => {
    expect(await gstQuestionAction(T, { preview: true, answer: "included", rate: "12.25", replaceAnswered: false })).toEqual({ ok: false, error: "rate" });
    expect(gstShop).not.toHaveBeenCalled();
  });
});
