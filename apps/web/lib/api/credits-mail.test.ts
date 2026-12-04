import { afterEach, describe, expect, it, vi } from "vitest";

import { checkPayments, emailInvoice } from "./credits";

const T = "11111111-1111-4111-8111-111111111111";
afterEach(() => vi.unstubAllGlobals());
const stub = (status: number, body: unknown) => {
  const f = vi.fn(async () => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } }));
  vi.stubGlobal("fetch", f);
  return f;
};

describe("e-mail an invoice, and check open payments", () => {
  it("posts to the invoice's own e-mail route and reads the resends left", async () => {
    const f = stub(200, { ok: true, resends_left: 2 });
    expect(await emailInvoice("tok", T, "INV-2026-0001")).toEqual({ ok: true, resendsLeft: 2 });
    expect(String((f.mock.calls[0] as unknown[])[0])).toContain(`/v1/tenants/${T}/billing/gst-invoices/INV-2026-0001/email`);
  });
  it("429 is the limit, 503 is mail not available, 404 is missing; a number that is not an invoice number is never asked for", async () => {
    stub(429, { error: { code: "invoice_mail_limit", message: "x" } });
    expect(await emailInvoice("tok", T, "INV-1")).toEqual({ ok: false, error: "limit" });
    stub(503, { error: { code: "mail_unavailable", message: "x" } });
    expect(await emailInvoice("tok", T, "INV-1")).toEqual({ ok: false, error: "unavailable" });
    stub(404, { error: { code: "not_found", message: "x" } });
    expect(await emailInvoice("tok", T, "INV-1")).toEqual({ ok: false, error: "missing" });
    expect(await emailInvoice("tok", T, "../x")).toEqual({ ok: false, error: "missing" });
  });
  it("check my payments reads the three counts", async () => {
    stub(200, { checked: 3, settled: 1, failed: 0 });
    expect(await checkPayments("tok", T)).toEqual({ checked: 3, settled: 1, failed: 0 });
  });
});
