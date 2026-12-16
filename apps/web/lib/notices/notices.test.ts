import { afterEach, describe, expect, it, vi } from "vitest";

const apiRequest = vi.fn();
const apiPublicRequest = vi.fn();
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a), apiPublicRequest: (...a: unknown[]) => apiPublicRequest(...a) }));

import { canHide, noticeText, parseNotices, readPublicNotices, readTenantNotices } from "./notices";

const NOW = Date.parse("2026-12-15T12:00:00Z");
const LATER = "2026-12-15T13:00:00Z";
const T = "22222222-2222-4222-8222-222222222222";
const item = (o: Record<string, unknown>) => ({ id: "n1", kind: "info", text: { en: "Hello" }, ends_at: LATER, ...o });

describe("the notice board (C1's contract, Release C)", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    apiRequest.mockReset();
    apiPublicRequest.mockReset();
  });
  it("reads the API's shape, drops odd or ended rows, and puts incident, then maintenance, then info first", () => {
    const got = parseNotices({ items: [item({ id: "a" }), item({ id: "b", kind: "incident" }), item({ id: "c", kind: "maintenance", text: { en: "Tonight", te: "ఈ రాత్రి" } }), item({ id: "d", kind: "party" }), item({ id: "e", ends_at: "2026-12-15T11:00:00Z" }), item({ id: "f", text: { en: "" } }), item({ id: "g", text: { en: "x".repeat(301) } }), null] }, NOW);
    expect(got.map((n) => n.id)).toEqual(["b", "c", "a"]);
    expect(got[1].text).toEqual({ en: "Tonight", te: "ఈ రాత్రి" });
    expect(parseNotices(null, NOW)).toEqual([]);
    expect(parseNotices({ items: "x" }, NOW)).toEqual([]);
  });
  it("says it in the person's language, else English; an incident cannot be hidden, the others can", () => {
    const [n] = parseNotices({ items: [item({ text: { en: "Hello", te: "నమస్కారం" } })] }, NOW);
    expect(noticeText(n, "te")).toBe("నమస్కారం");
    expect(noticeText(n, "kn")).toBe("Hello");
    expect(canHide("incident")).toBe(false);
    expect(canHide("maintenance")).toBe(true);
    expect(canHide("info")).toBe(true);
  });
  it("off: nothing is asked; mock: the sample; 1: the API (public without a token, the workspace with it); a failure is no notice", async () => {
    expect(await readPublicNotices(NOW)).toEqual([]);
    expect(await readTenantNotices("tok", T, NOW)).toEqual([]);
    expect(apiPublicRequest).not.toHaveBeenCalled();
    vi.stubEnv("NOTICES_SCREENS", "mock");
    expect((await readTenantNotices("tok", T, NOW))[0].kind).toBe("maintenance");
    vi.stubEnv("NOTICES_SCREENS", "1");
    apiRequest.mockResolvedValueOnce({ items: [item({ kind: "incident" })] });
    expect((await readTenantNotices("tok", T, NOW)).map((n) => n.kind)).toEqual(["incident"]);
    expect(apiRequest).toHaveBeenCalledWith(`/v1/tenants/${T}/notices`, "tok");
    apiRequest.mockRejectedValueOnce(new Error("down"));
    expect(await readTenantNotices("tok", T, NOW)).toEqual([]);
    expect(await readTenantNotices("tok", "not-a-uuid", NOW)).toEqual([]);
    apiPublicRequest.mockResolvedValueOnce({ items: [item({})] });
    expect((await readPublicNotices(NOW)).map((n) => n.id)).toEqual(["n1"]);
    expect(apiPublicRequest).toHaveBeenCalledWith("/v1/public/notices");
    expect((await readPublicNotices(NOW + 5_000)).map((n) => n.id)).toEqual(["n1"]); // kept 15 seconds
    expect(apiPublicRequest).toHaveBeenCalledTimes(1);
  });
});
