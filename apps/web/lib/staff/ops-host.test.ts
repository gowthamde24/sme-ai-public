import { describe, expect, it } from "vitest";

import { opsHost, opsVerdict } from "./ops-host";

describe("ops.stack19.com serves only the staff console (reports/ops-console-golive-11dec.md)", () => {
  it("reads OPS_HOST as a host name, or nothing", () => {
    expect(opsHost("ops.stack19.com")).toBe("ops.stack19.com");
    expect(opsHost(" OPS.Stack19.com ")).toBe("ops.stack19.com");
    expect(opsHost(undefined)).toBeNull();
    expect(opsHost("")).toBeNull();
    expect(opsHost("https://ops.stack19.com/")).toBeNull();
  });
  it("unset: nothing changes anywhere", () => {
    for (const p of ["/", "/staff", "/app/tenants/x", "/pricing"]) expect(opsVerdict("app.stack19.com", p, null)).toBe("pass");
  });
  it("on the ops host: the console, sign-in, its steps, two-step security and the session check; the bare address goes to the console; the rest is a 404", () => {
    const ops = "ops.stack19.com";
    expect(opsVerdict("ops.stack19.com", "/", ops)).toBe("to-console");
    for (const p of ["/staff", "/staff/tickets/abc", "/login", "/auth/callback", "/auth/mfa", "/app/security", "/app/security/mfa", "/app/session", "/robots.txt", "/sw.js"]) expect(opsVerdict("ops.stack19.com", p, ops), p).toBe("pass");
    for (const p of ["/app", "/app/tenants/x", "/app/tenants/x/billing", "/pricing", "/te", "/signup", "/app/sessions"]) expect(opsVerdict("ops.stack19.com", p, ops), p).toBe("missing");
    expect(opsVerdict("OPS.stack19.com:443", "/staff", ops)).toBe("pass");
  });
  it("on every other host /staff is a 404 and everything else is as before", () => {
    const ops = "ops.stack19.com";
    expect(opsVerdict("app.stack19.com", "/staff", ops)).toBe("missing");
    expect(opsVerdict("app.stack19.com", "/staff/tickets/abc", ops)).toBe("missing");
    expect(opsVerdict("app.stack19.com", "/staffing", ops)).toBe("pass");
    for (const p of ["/", "/app/tenants/x", "/login"]) expect(opsVerdict("app.stack19.com", p, ops)).toBe("pass");
    expect(opsVerdict(null, "/staff", ops)).toBe("missing");
  });
});
