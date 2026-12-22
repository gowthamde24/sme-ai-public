import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";

const path = { value: "/staff/audit-csv" };
vi.mock("next/headers", () => ({ headers: async () => new Map([["x-sme-path", path.value]]) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok" }) }));
const apiBinaryRequest = vi.fn();
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiBinaryRequest: (...a: unknown[]) => apiBinaryRequest(...a) }));

import { GET } from "./route";

afterEach(() => {
  vi.unstubAllEnvs();
  apiBinaryRequest.mockReset();
});

describe("/staff/audit-csv (C1's PR-11 /audit.csv)", () => {
  it("passes the filters on in the API's own keys and sends the CSV as a download", async () => {
    vi.stubEnv("STAFF_CONSOLE", "1");
    apiBinaryRequest.mockResolvedValue({ bytes: new TextEncoder().encode("at,staff_name\n").buffer, contentType: "text/csv; charset=utf-8" });
    const res = await GET(new NextRequest("http://localhost/staff/audit-csv?action=refund&from=2026-12-01&to=2026-12-19&kind=invoice&tenant=00000000-0000-4000-8000-000000000001&staff=x"));
    expect(res.status).toBe(200);
    expect(res.headers.get("content-disposition")).toBe('attachment; filename="staff-log-2026-12-01-2026-12-19.csv"');
    expect(apiBinaryRequest.mock.calls[0]![0]).toBe("/v1/admin/audit.csv?tenant_id=00000000-0000-4000-8000-000000000001&action=refund&from=2026-12-01&to=2026-12-19&target_kind=invoice");
  });

  it("the sample: the owner gets a CSV, any other role nothing; off is 404", async () => {
    vi.stubEnv("STAFF_CONSOLE", "mock");
    path.value = "/staff/audit-csv?role=owner";
    const ok = await GET(new NextRequest("http://localhost/staff/audit-csv"));
    expect(ok.status).toBe(200);
    expect((await ok.text()).split("\n")[0]).toBe("at,staff_name,action,tenant_id,scope,reason_code,reason_text,customer_visible");
    path.value = "/staff/audit-csv?role=support";
    expect((await GET(new NextRequest("http://localhost/staff/audit-csv"))).status).toBe(404);
    vi.stubEnv("STAFF_CONSOLE", "off");
    expect((await GET(new NextRequest("http://localhost/staff/audit-csv"))).status).toBe(404);
  });
});
