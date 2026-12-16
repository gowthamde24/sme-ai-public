import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const jar = new Map<string, string>();
vi.mock("next/headers", () => ({ cookies: async () => ({ get: (k: string) => (jar.has(k) ? { value: jar.get(k) } : undefined), set: (k: string, v: string) => void jar.set(k, v) }), headers: async () => new Headers({ "x-forwarded-for": "1.1.1.1" }) }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));
const resend = vi.fn();
vi.mock("@/lib/supabase/server", () => ({ createSupabaseServerClient: async () => ({ auth: { resend } }) }));
const apiPublic = vi.fn();
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), apiPublicRequest: (...a: unknown[]) => apiPublic(...a) }));

import { ApiRequestError } from "@/lib/api/client";
import { parseDelivery } from "@/lib/api/signup-delivery";
import { maskedAddress, openSignupMail, readSignupMail, sealSignupMail, SIGNUP_MAIL_COOKIE, SIGNUP_MAIL_MAX_AGE_S, signupMailKey } from "@/lib/auth/signup-mail";

import { resendConfirmationAction } from "./actions";
import CheckEmailPage from "./page";
import { ResendButton } from "./resend";

beforeEach(() => {
  jar.clear();
  resend.mockReset();
  apiPublic.mockReset();
  vi.stubEnv("SIGNUP_BOUNCES_SCREENS", "1");
});
afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});
const page = async () => renderToStaticMarkup(await CheckEmailPage());

describe("the address and the delivery word", () => {
  it("a cookie is a plain address or nothing; shown only as its first letter and domain", () => {
    expect(readSignupMail(" Ravi@Example.COM ")).toBe("ravi@example.com");
    for (const bad of ["", "ravi", "a@b", "ravi@@x.com", "<x>@y.com", "ravi@exa mple.com", "r".repeat(300) + "@x.com", undefined, null]) expect(readSignupMail(bad as string), String(bad)).toBeNull();
    expect(maskedAddress("ravi@example.com")).toBe("r••••@example.com");
  });
  it("only the five words count; anything else is unknown", () => {
    for (const w of ["unknown", "delivered", "delayed", "bounced", "blocked"]) expect(parseDelivery({ email_delivery: w })).toBe(w);
    for (const bad of [null, {}, { email_delivery: "exploded" }, { email_delivery: 1 }, [], "bounced"]) expect(parseDelivery(bad)).toBe("unknown");
  });
});

describe("the check-your-e-mail page", () => {
  it("off (the default): exactly what it always said, no address, no buttons, no call to the API", async () => {
    vi.stubEnv("SIGNUP_BOUNCES_SCREENS", "");
    jar.set(SIGNUP_MAIL_COOKIE, sealSignupMail("ravi@example.com") as string);
    const html = await page();
    expect(html).not.toContain("ravi");
    expect(html).not.toContain('data-part="different"');
    expect(apiPublic).not.toHaveBeenCalled();
  });
  it("on, with the browser's own cookie: the masked address, Send it again, a different e-mail; the delivery is read once and the address is only in the request body", async () => {
    jar.set(SIGNUP_MAIL_COOKIE, sealSignupMail("ravi@example.com") as string);
    apiPublic.mockResolvedValue({ email_delivery: "delivered" });
    const html = await page();
    expect(html).toContain("We sent it to r••••@example.com.");
    expect(html).not.toContain("ravi@example.com");
    expect(html).toContain("Send it again");
    expect(html).toContain('data-part="different"');
    expect(apiPublic).toHaveBeenCalledWith("/v1/signup/email-delivery", { method: "POST", body: { email: "ravi@example.com" } });
  });
  it("bounced or blocked: says so in plain words, offers a different address, and no longer offers to send it again; delayed: says it is late and keeps the button", async () => {
    jar.set(SIGNUP_MAIL_COOKIE, sealSignupMail("ravi@example.com") as string);
    apiPublic.mockResolvedValue({ email_delivery: "bounced" });
    const bounced = await page();
    expect(bounced).toContain("We could not deliver the email to that address. Check that it is spelt right, or use a different address.");
    expect(bounced).toContain("Use a different email");
    expect(bounced).not.toContain("Send it again");
    apiPublic.mockResolvedValue({ email_delivery: "delayed" });
    const delayed = await page();
    expect(delayed).toContain("The email is taking longer than usual. You can ask for it again.");
    expect(delayed).toContain("Send it again");
  });
  it("a delivery route that is off or fails reads as unknown: the usual page, still with its buttons", async () => {
    jar.set(SIGNUP_MAIL_COOKIE, sealSignupMail("ravi@example.com") as string);
    apiPublic.mockRejectedValue(new Error("404"));
    const html = await page();
    expect(html).toContain("Nothing arrived?");
    expect(html).toContain("Send it again");
  });
  it("too many asks (429, 20 an hour for one caller address), a bad address (422) or a route that is off (404) all read as unknown: the usual page, never an error shown", async () => {
    jar.set(SIGNUP_MAIL_COOKIE, sealSignupMail("ravi@example.com") as string);
    for (const status of [429, 422, 404]) {
      apiPublic.mockRejectedValue(new ApiRequestError(status, status === 429 ? "rate_limited" : "x", "x"));
      const html = await page();
      expect(html, String(status)).toContain("Nothing arrived?");
      expect(html, String(status)).not.toContain('data-part="bounced"');
    }
  });
  it("the lead line says 'We tried to send you a link' only after a bounce or a block; every other state keeps 'We sent you a link'", async () => {
    jar.set(SIGNUP_MAIL_COOKIE, sealSignupMail("ravi@example.com") as string);
    for (const w of ["bounced", "blocked"]) {
      apiPublic.mockResolvedValue({ email_delivery: w });
      const html = await page();
      expect(html, w).toContain("We tried to send you a link to finish creating your account.");
      expect(html, w).not.toContain("We sent you a link.");
    }
    for (const w of ["unknown", "delivered", "delayed"]) {
      apiPublic.mockResolvedValue({ email_delivery: w });
      const html = await page();
      expect(html, w).toContain("We sent you a link. Open it to finish creating your account.");
      expect(html, w).not.toContain("We tried to send");
    }
  });
  it("'blocked' (the address is on the sending block list) is shown as a bounce, in the same plain words", async () => {
    jar.set(SIGNUP_MAIL_COOKIE, sealSignupMail("ravi@example.com") as string);
    apiPublic.mockResolvedValue({ email_delivery: "blocked" });
    expect(await page()).toContain('data-part="bounced"');
  });
  it("no cookie (another browser, an hour later): nothing about any address", async () => {
    const html = await page();
    expect(html).not.toContain("We sent it to");
    expect(html).not.toContain('data-part="different"');
    expect(apiPublic).not.toHaveBeenCalled();
  });
});

describe("the sealed cookie (planner, 15 Dec 2026): neither readable nor editable", () => {
  const key = signupMailKey("k".repeat(40), true) as Buffer;
  it("opens to the address it was sealed with, and does not show it", () => {
    const v = sealSignupMail("Ravi@Example.com", 1_000_000_000_000, key) as string;
    expect(v).toMatch(/^v1\.[A-Za-z0-9_-]+$/);
    expect(v).not.toContain("ravi");
    expect(openSignupMail(v, 1_000_000_000_000, key)).toBe("ravi@example.com");
  });
  it("a plain address, a changed byte, another key, or an expired cookie opens to nothing", () => {
    const now = 1_000_000_000_000;
    const v = sealSignupMail("ravi@example.com", now, key) as string;
    expect(openSignupMail("ravi@example.com", now, key)).toBeNull();
    const flip = v.slice(0, -3) + (v.at(-3) === "A" ? "B" : "A") + v.slice(-2);
    expect(openSignupMail(flip, now, key)).toBeNull();
    expect(openSignupMail(v, now, signupMailKey("z".repeat(40), true))).toBeNull();
    expect(openSignupMail(v, now + SIGNUP_MAIL_MAX_AGE_S * 1000 + 1000, key)).toBeNull();
    expect(openSignupMail(v, now + (SIGNUP_MAIL_MAX_AGE_S - 5) * 1000, key)).toBe("ravi@example.com");
  });
  it("production with no key (or a short one): nothing is sealed or opened, never a plain cookie", () => {
    expect(signupMailKey(undefined, true)).toBeNull();
    expect(signupMailKey("short", true)).toBeNull();
    expect(sealSignupMail("ravi@example.com", Date.now(), null)).toBeNull();
    expect(openSignupMail("v1.AAAA", Date.now(), null)).toBeNull();
  });
  it("a hand-made cookie with a plain address gets no page line and sends nothing", async () => {
    jar.set(SIGNUP_MAIL_COOKIE, "someone-else@example.com");
    expect(await page()).not.toContain("We sent it to");
    expect(await resendConfirmationAction()).toEqual({ ok: false, error: "fail" });
    expect(resend).not.toHaveBeenCalled();
  });
});

describe("Send it again", () => {
  it("asks the Auth server to resend the sign-up mail to the cookie's address; says nothing about whether an account exists", async () => {
    jar.set(SIGNUP_MAIL_COOKIE, sealSignupMail("again@example.com") as string);
    resend.mockResolvedValue({ error: null });
    expect(await resendConfirmationAction()).toEqual({ ok: true });
    expect(resend).toHaveBeenCalledWith({ type: "signup", email: "again@example.com" });
  });
  it("no cookie, a failure, or the switch off: a refusal that names no address, and nothing is sent", async () => {
    expect(await resendConfirmationAction()).toEqual({ ok: false, error: "fail" });
    jar.set(SIGNUP_MAIL_COOKIE, sealSignupMail("fail@example.com") as string);
    resend.mockResolvedValue({ error: { message: "x" } });
    expect(await resendConfirmationAction()).toEqual({ ok: false, error: "fail" });
    vi.stubEnv("SIGNUP_BOUNCES_SCREENS", "");
    resend.mockClear();
    expect(await resendConfirmationAction()).toEqual({ ok: false, error: "fail" });
    expect(resend).not.toHaveBeenCalled();
  });
  it("the Auth server's one-a-minute limit asks the person to wait (not \"could not send\")", async () => {
    jar.set(SIGNUP_MAIL_COOKIE, sealSignupMail("minute@example.com") as string);
    resend.mockResolvedValue({ error: { message: "For security purposes, you can only request this after 57 seconds.", status: 429, code: "over_email_send_rate_limit" } });
    expect(await resendConfirmationAction()).toEqual({ ok: false, error: "wait" });
  });
  it("at most three an hour for one address: then the person is asked to wait", async () => {
    jar.set(SIGNUP_MAIL_COOKIE, sealSignupMail("limit@example.com") as string);
    resend.mockResolvedValue({ error: null });
    for (let i = 0; i < 3; i++) expect(await resendConfirmationAction()).toEqual({ ok: true });
    expect(await resendConfirmationAction()).toEqual({ ok: false, error: "wait" });
  });
  it("the button shows one line for each answer", async () => {
    const words = { again: "Send it again", sent: "Sent again.", wait: "Please wait.", fail: "Could not." };
    const resendFn = vi.fn().mockResolvedValueOnce({ ok: true }).mockResolvedValueOnce({ ok: false, error: "wait" });
    render(<ResendButton words={words} resend={resendFn} />);
    fireEvent.click(screen.getByRole("button", { name: "Send it again" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Sent again."));
    // the button stays disabled for a tick after the answer shows (the transition ends a moment later): a click on it meanwhile is lost (flaked under load)
    await waitFor(() => expect(screen.getByRole("button", { name: "Send it again" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Send it again" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Please wait."));
  });
});
