import { afterEach, describe, expect, it, vi } from "vitest";

import { runSignUp, type SignUpAuth } from "@/app/signup/signup-logic";
import { waitlistBody } from "@/lib/api/waitlist";
import { readWaitlist } from "@/lib/waitlist/types";

import { readUtm, sourceLine, utmQuery } from "./utm";

afterEach(() => vi.unstubAllEnvs());

describe("where a visitor came from: the utm_* tags (planner work order 14 Dec 2026, item 3)", () => {
  it("reads the five tags of an address, cleaned: labels only, at most 60 characters, nothing else", () => {
    expect(readUtm(new URLSearchParams("utm_source=IG&utm_medium=reel&utm_campaign=Diwali Sale&fbclid=x&utm_term=<script>&biz=clinic"))).toEqual({ utm_source: "ig", utm_medium: "reel", utm_campaign: "diwali_sale" });
    expect(readUtm(new URLSearchParams("biz=clinic"))).toBeNull();
    expect(readUtm({ utm_source: "a".repeat(80) })).toEqual({ utm_source: "a".repeat(60) });
    expect(readUtm({ utm_source: 42, utm_medium: ["x"] })).toBeNull();
    expect(readUtm(null)).toBeNull();
  });

  it("gives the console one line (source / medium / campaign) and a query to carry them on", () => {
    expect(sourceLine({ utm_source: "ig", utm_medium: "reel", utm_campaign: "diwali", utm_content: "v2" })).toBe("ig / reel / diwali");
    expect(sourceLine({ utm_content: "v2" })).toBeNull();
    expect(sourceLine(null)).toBeNull();
    expect(utmQuery({ utm_source: "ig", utm_campaign: "a+b" })).toBe("utm_source=ig&utm_campaign=a%2Bb");
    expect(utmQuery(null)).toBe("");
  });

  it("the waitlist entry carries them only while SIGNUP_SOURCE is on (the API takes the fields only after C1's change)", () => {
    const read = readWaitlist({ name: "Lakshmi", city: "Guntur", contact: "+919876543210", consent: true, utm: { utm_source: "fb", utm_medium: "reel", utm_campaign: "launch", junk: "x" } });
    expect(read.ok).toBe(true);
    if (!read.ok) return;
    expect(read.value.utm).toEqual({ utm_source: "fb", utm_medium: "reel", utm_campaign: "launch" });
    expect(waitlistBody(read.value, "v1")).not.toHaveProperty("source");
    expect(waitlistBody(read.value, "v1")).not.toHaveProperty("utm");
    vi.stubEnv("SIGNUP_SOURCE", "1");
    expect(waitlistBody(read.value, "v1")).toMatchObject({ source: "fb / reel / launch", utm: { utm_source: "fb", utm_medium: "reel", utm_campaign: "launch" } });
    const plain = readWaitlist({ name: "Lakshmi", city: "Guntur", contact: "+919876543210", consent: true });
    expect(plain.ok && plain.value.utm).toBeFalsy();
    expect(plain.ok && waitlistBody(plain.value, "v1")).not.toHaveProperty("source");
  });

  it("an e-mail sign-up keeps them with the account (signup_source and the tags), checked again; none, nothing added", async () => {
    const signUp = vi.fn(async () => ({ data: { user: { identities: [{}] } }, error: null }));
    const deps = { auth: { signUp } as unknown as SignUpAuth, limiter: { allow: () => true }, ip: "203.0.113.7", minMilliseconds: 0 };
    const good = { email: "asha@example.test", password: "a long enough passphrase", acceptTerms: true, name: "Asha", businessName: "Shop" };
    await runSignUp({ ...good, utm: { utm_source: "ig", utm_medium: "reel", bad: "x" } }, deps);
    expect((signUp.mock.calls[0] as unknown as [{ options: { data: Record<string, string> } }])[0].options.data).toMatchObject({ signup_source: "ig / reel", utm_source: "ig", utm_medium: "reel" });
    expect((signUp.mock.calls[0] as unknown as [{ options: { data: Record<string, string> } }])[0].options.data).not.toHaveProperty("bad");
    await runSignUp(good, deps);
    expect((signUp.mock.calls[1] as unknown as [{ options: { data: Record<string, string> } }])[0].options.data).not.toHaveProperty("signup_source");
  });
});
