import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.fn();
vi.mock("@/lib/api/client", async (original) => ({ ...(await original<typeof import("@/lib/api/client")>()), apiRequest: (path: string, _token: string, init?: { body?: string }) => api(path, init?.body ? JSON.parse(init.body) : undefined) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", accessToken: "tok" }) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));
vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));

import { SignupSteps } from "@/components/v2/auth/SignupSteps";
import { signupT } from "@/i18n/signup";

import { acceptConsentAction } from "./signup-actions";

const STATUS = { open: true, terms_version: "2026-11-30", privacy_version: "2026-11-30", aup_version: "2026-11-30.1", email_confirmed: true, email_blocked: false, consent_done: false, phone_verified: false, trial_claimed: false };
/** The API's own rule (migration 991500): the step is done only when all three kinds are recorded at the versions in force. */
const recorded = new Map<string, string>();
beforeEach(() => {
  recorded.clear();
  api.mockReset().mockImplementation(async (path: string, body?: { kind: string; version: string }) => {
    if (path === "/v1/signup/status") return { ...STATUS, consent_done: recorded.get("terms") === STATUS.terms_version && recorded.get("privacy") === STATUS.privacy_version && recorded.get("aup") === STATUS.aup_version };
    if (path === "/v1/signup/consent" && body) recorded.set(body.kind, body.version);
    return { ok: true };
  });
});
afterEach(cleanup);

const SHOWN = { terms: STATUS.terms_version, privacy: STATUS.privacy_version, aup: STATUS.aup_version };

describe("the consent step of opening sign-up", () => {
  it("records all three consents at the versions shown, so the API counts the step as done (1 Dec 2026: with two it came back forever)", async () => {
    expect(await acceptConsentAction({ terms: true, privacy: true, aup: true }, SHOWN)).toEqual({ ok: true });
    expect(Object.fromEntries(recorded)).toEqual({ terms: "2026-11-30", privacy: "2026-11-30", aup: "2026-11-30.1" });
    const { getSignupStatus } = await import("@/lib/api/signup-open");
    expect((await getSignupStatus("tok"))?.consentDone).toBe(true);
  });

  it("records nothing unless all three were really ticked", async () => {
    for (const ticks of [{ terms: true, privacy: true, aup: false }, { terms: true, privacy: true, aup: undefined }, { terms: "true", privacy: true, aup: true }, { terms: false, privacy: true, aup: true }]) {
      expect(await acceptConsentAction(ticks, SHOWN)).toEqual({ ok: false, reason: "validation_error" });
    }
    expect(api).not.toHaveBeenCalled();
  });

  it("a refused record stops there and says why", async () => {
    api.mockImplementation(async (path: string, body?: { kind: string }) => {
      if (path === "/v1/signup/status") return STATUS;
      if (body?.kind === "privacy") throw new (await import("@/lib/api/client")).ApiRequestError(422, "validation_error", "x");
      return { ok: true };
    });
    expect(await acceptConsentAction({ terms: true, privacy: true, aup: true }, SHOWN)).toEqual({ ok: false, reason: "validation_error" });
    expect(api.mock.calls.filter((c) => c[1]?.kind === "aup")).toHaveLength(0);
  });

  it("records exactly the versions the person was shown, never whatever is in force when they press (1 Dec 2026): an old one is the API's to refuse", async () => {
    const { ApiRequestError } = await import("@/lib/api/client");
    const sent: { kind: string; version: string }[] = [];
    api.mockImplementation(async (path: string, body?: { kind: string; version: string }) => {
      if (path === "/v1/signup/status") return { ...STATUS, terms_version: "2027-01-01" }; // newer than what the page showed
      if (body) sent.push(body);
      if (body?.version !== "2027-01-01" && body?.kind === "terms") throw new ApiRequestError(422, "policy_version_outdated", "x");
      return { ok: true };
    });
    expect(await acceptConsentAction({ terms: true, privacy: true, aup: true }, SHOWN)).toEqual({ ok: false, reason: "version_outdated" });
    expect(sent).toEqual([{ kind: "terms", version: "2026-11-30" }]);
    expect(api.mock.calls.filter((c) => c[0] === "/v1/signup/status")).toHaveLength(0); // the action does not look up other versions
  });

  it("a version that is not a version word records nothing", async () => {
    for (const shown of [{ ...SHOWN, aup: "" }, { ...SHOWN, terms: 7 }, { ...SHOWN, privacy: "../x" }, undefined as never]) expect(await acceptConsentAction({ terms: true, privacy: true, aup: true }, shown)).toEqual({ ok: false, reason: "validation_error" });
    expect(api).not.toHaveBeenCalled();
  });

  it("shows three boxes, none ticked beforehand, each with its link; the button waits for all three", async () => {
    const t = signupT("en");
    const words = Object.fromEntries((["su.terms", "su.privacy", "su.aup", "su.read.terms", "su.read.privacy", "su.read.aup", "su.agree"] as const).map((k) => [k, t(k)]));
    const consent = vi.fn(async () => ({ ok: true as const }));
    render(<SignupSteps words={words} step="consent" versions={{ terms: "1", privacy: "2", aup: "3" }} links={{ terms: "/terms", privacy: "/privacy", aup: "/acceptable-use/policy" }} actions={{ consent, start: vi.fn(), verify: vi.fn() }} />);
    const boxes = screen.getAllByRole("checkbox");
    expect(boxes).toHaveLength(3);
    for (const b of boxes) expect(b).not.toBeChecked();
    expect(screen.getByRole("link", { name: "Read the policy (in English)" })).toHaveAttribute("href", "/acceptable-use/policy");
    expect(screen.getByText(/I agree to the Acceptable Use Policy \(version 3\)\./)).toBeInTheDocument();
    const go = screen.getByRole("button", { name: t("su.agree") });
    fireEvent.click(boxes[0]);
    fireEvent.click(boxes[1]);
    expect(go).toBeDisabled();
    fireEvent.click(boxes[2]);
    fireEvent.click(go);
    await waitFor(() => expect(consent).toHaveBeenCalledWith({ terms: true, privacy: true, aup: true }, { terms: "1", privacy: "2", aup: "3" }));
  });
});
