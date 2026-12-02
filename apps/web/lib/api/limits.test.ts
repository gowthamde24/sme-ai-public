import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ request: vi.fn() }));
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: (...a: unknown[]) => h.request(...a) }));

import { ApiContractError } from "./client";
import { parseLimits, putLimits } from "./limits";

const T = "66666666-6666-4666-8666-666666666666";
const BODY = {
  workspace: { on: true, field: "workspace_on", platform_on: true },
  assistant_saved: true,
  kinds: [
    { kind: "message_routine", field: "messages_alone", mode: "alone", locked: false, locked_reason: null, can_tighten: true, source: "outbox_settings" },
    { kind: "message_sensitive", field: null, mode: "needs_ok", locked: true, locked_reason: "always_asks", can_tighten: false, source: "policy" },
    { kind: "call_prices", field: "call_prices", mode: "needs_ok", locked: false, can_tighten: true, source: "assistant_settings" },
  ],
  caps: [
    { key: "messages_per_customer_per_day", field: "message_daily_limit", value: 3, unit: "messages", can_tighten: true },
    { key: "call_big_order_paise", field: "call_big_order_paise", value: null, unit: "paise", can_tighten: true },
  ],
  quiet_hours: { messages: { start_hour: 21, end_hour: 9, field: "message_quiet_hours" }, calls: { days: [1, 2, 3], from_minute: 600, to_minute: 1140, source: "assistant", field: "call_hours", can_tighten: true } },
};
beforeEach(() => h.request.mockReset());

describe("GET /limits keeps what the controls need (field, can_tighten)", () => {
  it("each kind has its PUT key and whether it can be tightened; a locked kind never can", () => {
    const l = parseLimits(BODY);
    expect(l.kinds).toEqual([
      { kind: "message_routine", mode: "alone", locked: false, field: "messages_alone", canTighten: true },
      { kind: "message_sensitive", mode: "needs_ok", locked: true, field: null, canTighten: false },
      { kind: "call_prices", mode: "needs_ok", locked: false, field: "call_prices", canTighten: true },
    ]);
    expect(parseLimits({ ...BODY, kinds: [{ ...BODY.kinds[1], can_tighten: true }] }).kinds[0].canTighten).toBe(false); // locked: never a control
  });
  it("caps carry their key and can_tighten; the call hours say whose they are and whether they can be tightened", () => {
    const l = parseLimits(BODY);
    expect(l.caps[0]).toMatchObject({ key: "messages_per_customer_per_day", value: 3, field: "message_daily_limit", canTighten: true });
    expect(l.caps[1]).toMatchObject({ value: null });
    expect(l.callHours).toMatchObject({ source: "assistant", canTighten: true, from: 600, to: 1140 });
    const elsewhere = parseLimits({ ...BODY, quiet_hours: { ...BODY.quiet_hours, calls: { ...BODY.quiet_hours.calls, source: "call_settings", can_tighten: false } } });
    expect(elsewhere.callHours).toMatchObject({ source: "call_settings", canTighten: false });
  });
  it("an older answer without the new fields still reads (no controls for it)", () => {
    const l = parseLimits({ workspace: { on: true }, kinds: [{ kind: "call_prices", mode: "alone", locked: false }], caps: [], quiet_hours: {} });
    expect(l.kinds[0]).toMatchObject({ field: null, canTighten: false });
  });
});

describe("PUT /limits", () => {
  it("sends the body as given and reads the new limits back", async () => {
    h.request.mockResolvedValue(BODY);
    const out = await putLimits("tok", T, { messages_alone: false });
    expect(out.kinds[0].field).toBe("messages_alone");
    const [path, token, init] = h.request.mock.calls[0];
    expect(path).toBe(`/v1/tenants/${T}/limits`);
    expect(token).toBe("tok");
    expect(init.method).toBe("PUT");
    expect(JSON.parse(init.body)).toEqual({ messages_alone: false });
  });
  it("a bad workspace id is refused before any request", async () => {
    await expect(putLimits("tok", "nope", { messages_alone: false })).rejects.toBeInstanceOf(ApiContractError);
    expect(h.request).not.toHaveBeenCalled();
  });
});
