import { describe, expect, it } from "vitest";

import { isOpsHost, opsHost, opsOrigin, opsVerdict, plainPath } from "./ops-host";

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
    // every sign-in step that ends at the app's front door lands a staff member on the console, not on a 404 (review, 12 Dec 2026)
    expect(opsVerdict("ops.stack19.com", "/app", ops)).toBe("to-console");
    expect(opsVerdict("ops.stack19.com", "/app/", ops)).toBe("to-console");
    for (const p of ["/staff", "/staff/tickets/abc", "/login", "/auth/callback", "/auth/mfa", "/app/security", "/app/security/mfa", "/app/session", "/robots.txt", "/sw.js", "/offline/en.html", "/offline/offline.css", "/icons/icon-144.png", "/icons/mark.svg", "/privacy", "/terms"]) expect(opsVerdict("ops.stack19.com", p, ops), p).toBe("pass");
    for (const p of ["/app/tenants/x", "/app/tenants/x/billing", "/pricing", "/te", "/signup", "/app/sessions", "/offline", "/offline/x/y.html", "/icons/../app/tenants/x", "/privacy/x", "/terms-of-sale"]) expect(opsVerdict("ops.stack19.com", p, ops), p).toBe("missing");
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
  it("an encoded address is judged in its plain form; a broken escape as it came", () => {
    expect(plainPath("/%73taff")).toBe("/staff");
    expect(plainPath("/%E0%A4")).toBe("/%E0%A4");
    expect(opsVerdict("app.stack19.com", plainPath("/%73taff/tickets"), "ops.stack19.com")).toBe("missing");
  });
  it("knows its own host and address", () => {
    expect(isOpsHost("ops.stack19.com:443", "ops.stack19.com")).toBe(true);
    expect(isOpsHost("app.stack19.com", "ops.stack19.com")).toBe(false);
    expect(isOpsHost("ops.stack19.com", null)).toBe(false);
    expect(opsOrigin("ops.stack19.com")).toBe("https://ops.stack19.com");
    expect(opsOrigin(null)).toBeNull();
  });
});
