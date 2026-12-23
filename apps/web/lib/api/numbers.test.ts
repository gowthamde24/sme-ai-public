import { beforeEach, describe, expect, it, vi } from "vitest";

const request = vi.fn();
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => request(...a) }));

import { USAGE_VERSION, acceptUsage, claimNumber, listOwn, parseOwnList } from "./numbers";

const T = "55555555-5555-4555-8555-555555555555";
beforeEach(() => request.mockReset());

describe("How you will use this number: the acceptance is stored before the purchase (call-compliance.md)", () => {
  it("posts the version label to /numbers/usage-ack", async () => {
    request.mockResolvedValue({ accepted: true });
    await acceptUsage("tok", T);
    expect(request).toHaveBeenCalledWith(`/v1/tenants/${T}/numbers/usage-ack`, "tok", { method: "POST", body: JSON.stringify({ version: "2026-11-30" }) });
    expect(USAGE_VERSION).toBe("2026-11-30");
  });
});

describe("The workspace's own lines: a line the API lists is a line the page shows (10 Dec: a shop had a line and the page said none)", () => {
  const row = (number: string) => ({ id: "66666666-6666-4666-8666-666666666666", number, display: number, type: "mobile", state: "calls_on", label: "Lakshmi Narasimha Silks" });

  it("shows a +91 line as +91 XXXXX XXXXX", () => {
    expect(parseOwnList({ numbers: [row("+919876543210")] })[0]).toMatchObject({ display: "+91 98765 43210", state: "calls_on", label: "Lakshmi Narasimha Silks" });
  });

  it("keeps a line whose number is not +91 and ten digits (a test line or an eight-digit local number): shown as the API sent it, never dropped", () => {
    expect(parseOwnList({ numbers: [row("+15550001234"), row("+9122334455")] }).map((n) => n.display)).toEqual(["+15550001234", "+9122334455"]);
  });

  it("leaves out a value that is not a telephone number at all", () => {
    expect(parseOwnList({ numbers: [row("not a number"), row("+12"), row("+919876543210")] }).map((n) => n.display)).toEqual(["+91 98765 43210"]);
  });

  it("listOwn returns the line for the page", async () => {
    request.mockResolvedValue({ numbers: [row("+15550001234")] });
    expect((await listOwn("tok", T)).map((n) => n.number)).toEqual(["+15550001234"]);
  });
});

describe("Numbers that finish by themselves (C1, 18 Dec 2026): a new word never hides a number, and never reads as ready", () => {
  const row = (number: string, state: unknown, ready_hint?: unknown) => ({ id: "66666666-6666-4666-8666-666666666666", number, display: number, type: "mobile", state, label: null, ...(ready_hint === undefined ? {} : { ready_hint }) });

  it("an unknown state reads as getting ready, and the other numbers stay on the page", () => {
    const list = parseOwnList({ numbers: [row("+919876543210", "needs_help"), row("+919876543211", "calls_on"), row("+919876543212", "something_new")] });
    expect(list.map((n) => [n.display, n.state])).toEqual([
      ["+91 98765 43210", "getting_ready"],
      ["+91 98765 43211", "calls_on"],
      ["+91 98765 43212", "getting_ready"],
    ]);
  });

  it("a missing state is getting ready too, never ready", () => {
    expect(parseOwnList({ numbers: [row("+919876543210", undefined)] })[0].state).toBe("getting_ready");
  });

  it("reads why a number is getting ready; an unknown hint is no hint", () => {
    const list = parseOwnList({ numbers: [row("+919876543210", "getting_ready", "activation_pending"), row("+919876543211", "getting_ready", "we_are_on_it"), row("+919876543212", "getting_ready", "teleport")] });
    expect(list.map((n) => n.readyHint)).toEqual(["activation_pending", "we_are_on_it", null]);
  });

  it("a number that is on carries no getting-ready hint", () => {
    expect(parseOwnList({ numbers: [row("+919876543210", "calls_on", "activation_pending")] })[0]).not.toHaveProperty("readyHint");
  });
});

describe("Each number's rent and paid-until day (C1's PR 1b)", () => {
  const row = (over: Record<string, unknown>) => ({ id: null, number: "+919876543210", display: "x", type: "mobile", state: "calls_on", label: null, ...over });

  it("reads the monthly price in paise and the paid-until time", () => {
    expect(parseOwnList({ numbers: [row({ monthly_price_paise: 49900, paid_until: "2027-01-18T00:00:00+05:30" })] })[0]).toMatchObject({ monthlyPricePaise: 49900, paidUntil: "2027-01-18T00:00:00+05:30" });
  });

  it("a missing or odd price or date is 'not known', and the number stays on the page", () => {
    const n = parseOwnList({ numbers: [row({ monthly_price_paise: "499", paid_until: "soon" })] })[0];
    expect(n.display).toBe("+91 98765 43210");
    expect(n).not.toHaveProperty("monthlyPricePaise");
    expect(n).not.toHaveProperty("paidUntil");
  });
});

describe("A number our support stopped renewing (C1's PR-3, 18 Dec 2026)", () => {
  const row = (over: Record<string, unknown>) => ({ id: null, number: "+919876543210", display: "x", type: "mobile", state: "calls_on", label: null, paid_until: "2027-01-18T00:00:00+05:30", ...over });

  it("renews: false, or the hint renewal_stopped, reads as stopped; the number stays on the page with its state", () => {
    expect(parseOwnList({ numbers: [row({ renews: false })] })[0]).toMatchObject({ renews: false, state: "calls_on", paidUntil: "2027-01-18T00:00:00+05:30" });
    expect(parseOwnList({ numbers: [row({ ready_hint: "renewal_stopped" })] })[0]).toMatchObject({ renews: false, state: "calls_on" });
    // a getting-ready number with the new hint: still getting ready (no hint words we do not know), and stopped
    expect(parseOwnList({ numbers: [row({ state: "getting_ready", ready_hint: "renewal_stopped" })] })[0]).toMatchObject({ state: "getting_ready", readyHint: null, renews: false });
  });

  it("only an explicit stop counts: true, absent or an odd value renews as before (no renews key)", () => {
    for (const over of [{ renews: true }, {}, { renews: "no" }, { renews: null }]) expect(parseOwnList({ numbers: [row(over)] })[0]).not.toHaveProperty("renews");
  });
});

describe("Buying a number: the type goes with it (23 Dec 2026: a landline was looked for among the mobile numbers and was always \"just taken\")", () => {
  it.each([["landline", "+914012492465"], ["mobile", "+919876543210"]] as const)("a %s is claimed as a %s", async (type, number) => {
    request.mockResolvedValue({ number, display: number, type, state: "getting_ready" });
    await claimNumber("tok", T, number, type).catch(() => undefined);
    expect(request.mock.calls[0][0]).toBe(`/v1/tenants/${T}/numbers/claim`);
    expect(JSON.parse(request.mock.calls[0][2].body)).toEqual({ number, type });
  });
});
