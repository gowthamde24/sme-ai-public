import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ tenant: vi.fn(), file: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok" }) }));
vi.mock("@/lib/screens/flag", () => ({ creditsScreens: () => true }));
vi.mock("@/lib/api/client", async (real) => ({ ...(await real<typeof import("@/lib/api/client")>()), fetchTenant: h.tenant, apiBinaryRequest: h.file }));

import { ApiRequestError } from "@/lib/api/client";

import { GET } from "./route";

const T = "11111111-1111-4111-8111-111111111111";
const ask = (number = "S19-000123", tenantId = T) => GET(new Request("https://x.test") as never, { params: Promise.resolve({ tenantId, number }) });

describe("the invoice PDF (C1's invoice-and-receipt contract)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    h.tenant.mockResolvedValue({ role: "owner" });
    h.file.mockResolvedValue({ bytes: new TextEncoder().encode("%PDF-1.7 sample").buffer, contentType: "application/pdf" });
  });
  it("is passed on as a private download named after the invoice, for the Owner and an Admin", async () => {
    for (const role of ["owner", "admin"]) {
      h.tenant.mockResolvedValue({ role });
      const out = await ask();
      expect(out.status).toBe(200);
      expect(out.headers.get("Content-Disposition")).toMatch(/^attachment; filename="[A-Za-z0-9]+-S19-000123\.pdf"$/);
      expect(out.headers.get("Cache-Control")).toBe("private, no-store");
    }
    expect(h.file).toHaveBeenCalledWith(`/v1/tenants/${T}/billing/gst-invoices/S19-000123/pdf`, "tok", 3_000_000);
  });
  it("is nothing for another member or a number that is not one, and the API is not asked", async () => {
    h.tenant.mockResolvedValue({ role: "sales" });
    expect((await ask()).status).toBe(404);
    expect((await ask("../secret")).status).toBe(404);
    expect(h.file).not.toHaveBeenCalled();
  });
  it("goes back to the invoice page, which says so, when the PDF cannot be had or is not a PDF", async () => {
    for (const fail of [() => h.file.mockRejectedValueOnce(new ApiRequestError(503, "pdf_unavailable", "no")), () => h.file.mockResolvedValueOnce({ bytes: new ArrayBuffer(3), contentType: "text/html" })]) {
      fail();
      const out = await ask();
      expect(out.status).toBe(303);
      expect(out.headers.get("Location")).toBe(`/app/tenants/${T}/billing/invoices/S19-000123?pdf=unavailable`);
    }
  });
});
