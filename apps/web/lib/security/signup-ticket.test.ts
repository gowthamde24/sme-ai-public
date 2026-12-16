import { afterEach, describe, expect, it, vi } from "vitest";

const publicRequest = vi.fn();
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), apiPublicRequest: (...a: unknown[]) => publicRequest(...a) }));

import { ApiRequestError } from "@/lib/api/client";

import { isTicketRefusal, issueSignupTicket } from "./signup-ticket";

afterEach(() => publicRequest.mockReset());

describe("the one-time sign-up ticket (C1's contract)", () => {
  it("asks the API with the token, the lower-cased address and the visitor's address; the API checks the token itself", async () => {
    publicRequest.mockResolvedValueOnce({ ticket: "tkt_0123456789abcdef", expires_at: "2026-12-15T18:10:00Z" });
    expect(await issueSignupTicket("0.a-good-token-123", "  Asha@Example.TEST ", "1.2.3.4")).toEqual({ check: "ok", ticket: "tkt_0123456789abcdef" });
    expect(publicRequest).toHaveBeenCalledWith("/v1/public/signup-ticket", { method: "POST", body: { token: "0.a-good-token-123", email: "asha@example.test", ip: "1.2.3.4" } });
  });
  it("no token (blocked widget), a bad, used or wrong-host token, and a 4xx are refused; Cloudflare unreachable, a 5xx or our 429 are 'unreachable' (sign-up stays closed either way)", async () => {
    expect(await issueSignupTicket(undefined, "a@example.test", null)).toEqual({ check: "refused" });
    expect(publicRequest).not.toHaveBeenCalled();
    publicRequest.mockResolvedValueOnce({ ok: false });
    expect(await issueSignupTicket("0.a-good-token-123", "a@example.test", null)).toEqual({ check: "refused" });
    publicRequest.mockResolvedValueOnce({ ok: false, unreachable: true });
    expect(await issueSignupTicket("0.a-good-token-123", "a@example.test", null)).toEqual({ check: "unreachable" });
    publicRequest.mockRejectedValueOnce(new ApiRequestError(429, "rate_limited", "x"));
    expect(await issueSignupTicket("0.a-good-token-123", "a@example.test", null)).toEqual({ check: "unreachable" });
    publicRequest.mockRejectedValueOnce(new ApiRequestError(422, "validation_error", "x"));
    expect(await issueSignupTicket("0.a-good-token-123", "a@example.test", null)).toEqual({ check: "refused" });
  });
  it("knows the hook's three refusals and nothing else", () => {
    for (const m of ["signup_ticket_required", "signup_ticket_invalid", "signup_ticket_expired", "Hook error: signup_ticket_invalid"]) expect(isTicketRefusal({ message: m }), m).toBe(true);
    expect(isTicketRefusal({ message: "User already registered" })).toBe(false);
    expect(isTicketRefusal(null)).toBe(false);
  });
});
