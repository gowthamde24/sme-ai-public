import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ file: vi.fn(), mode: "on" as "on" | "off" }));
vi.mock("next/headers", () => ({ headers: async () => new Headers() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok" }) }));
vi.mock("@/lib/screens/flag", async (real) => ({ ...(await real<typeof import("@/lib/screens/flag")>()), staffConsole: () => h.mode }));
vi.mock("@/lib/api/client", async (real) => ({ ...(await real<typeof import("@/lib/api/client")>()), apiBinaryRequest: h.file }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

import { GET } from "./route";

const ask = (query: string) => GET(new Request(`https://x.test/staff/invoices/download?${query}`) as never);
const Q = "file=zip&period=fy&fy=2026";

describe("the register's downloads", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    h.mode = "on";
    h.file.mockResolvedValue({ bytes: new ArrayBuffer(4), contentType: "application/zip" });
  });
  it("passes the file on, private and not indexed, asking for the period only", async () => {
    const out = await ask(`${Q}&kind=topup&q=x`);
    expect(out.status).toBe(200);
    expect(out.headers.get("Content-Disposition")).toBe('attachment; filename="invoices-2026-04-01-2027-03-31.zip"');
    expect([out.headers.get("Cache-Control"), out.headers.get("X-Robots-Tag")]).toEqual(["private, no-store", "noindex"]);
    expect(h.file).toHaveBeenCalledWith("/v1/admin/money/invoices.zip?from=2026-04-01&to=2027-03-31", "tok", 30_000_000);
  });
  it("is 404 for someone who is not staff, with the console off, or for another file word", async () => {
    h.file.mockRejectedValue(new ApiRequestError(403, "not_staff", "no"));
    expect((await ask(Q)).status).toBe(404);
    expect((await ask("file=exe")).status).toBe(404);
    h.mode = "off";
    expect((await ask(Q)).status).toBe(404);
  });
  it("goes back to the page with the reason; an ended session goes to the signed-out page", async () => {
    for (const [error, why] of [[new ApiRequestError(422, "too_many_invoices", "x"), "too_many"], [new ApiRequestError(503, "pdf_unavailable", "x"), "pdf"], [new ApiRequestError(500, "boom", "x"), "failed"]] as const) {
      h.file.mockRejectedValueOnce(error);
      expect((await ask(Q)).headers.get("Location")).toBe(`/staff/invoices?period=fy&fy=2026&download=${why}`);
    }
    h.file.mockRejectedValueOnce(new ApiAuthError("gone"));
    expect((await ask(Q)).headers.get("Location")).toBe("/staff/signed-out");
  });
});
