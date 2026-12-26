import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ request: vi.fn() }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => h.request(...a) }));

import { changeReturnCall, readReturnCall } from "./source";

const ctx = { token: "tok", tenantId: "66666666-6666-4666-8666-666666666666" };
beforeEach(() => {
  h.request.mockReset().mockResolvedValue({ available: true, enabled: false, updated_at: null });
  vi.stubEnv("HUNG_UP_AUTO_CALL", "1");
});

describe("the switch for the assistant's own call back", () => {
  it("is not there, and nothing is asked, while the web's own switch is off", async () => {
    vi.stubEnv("HUNG_UP_AUTO_CALL", "");
    expect(await readReturnCall(ctx)).toBeNull();
    expect(await changeReturnCall(ctx, true)).toEqual({ ok: false, error: "not_available" });
    expect(h.request).not.toHaveBeenCalled();
  });
  it("is not there when this deployment cannot place such calls, or the answer is odd", async () => {
    h.request.mockResolvedValueOnce({ available: false, enabled: false });
    expect(await readReturnCall(ctx)).toBeNull();
    h.request.mockResolvedValueOnce({ enabled: true });
    expect(await readReturnCall(ctx)).toBeNull();
    expect(await readReturnCall(ctx)).toEqual({ available: true, enabled: false });
  });
  it("sends only yes or no", async () => {
    expect(await changeReturnCall(ctx, "yes")).toEqual({ ok: false, error: "down" });
    expect(h.request).not.toHaveBeenCalled();
    h.request.mockResolvedValueOnce({ available: true, enabled: true });
    expect(await changeReturnCall(ctx, true)).toEqual({ ok: true, data: { available: true, enabled: true } });
    expect(h.request).toHaveBeenCalledWith(`/v1/tenants/${ctx.tenantId}/calls/return-call`, "tok", { method: "PUT", body: JSON.stringify({ enabled: true }) });
  });
});
