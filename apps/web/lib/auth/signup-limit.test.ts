import { describe, expect, it } from "vitest";

import { fromCloudflare } from "./cloudflare-ranges";
import { clientIp, createSignupLimiter, DEFAULT_MAX_PER_HOUR, parseMaxPerHour } from "./signup-limit";

describe("parseMaxPerHour", () => {
  it("defaults to 5", () => {
    expect(DEFAULT_MAX_PER_HOUR).toBe(5);
    expect(parseMaxPerHour(undefined)).toBe(5);
  });
  it.each([["3", 3], [" 12 ", 12], ["1000", 1000], ["1", 1]])("reads %j as %i", (raw, want) => {
    expect(parseMaxPerHour(raw)).toBe(want);
  });
  it.each(["0", "-2", "1001", "abc", "", "5.5", "99999", "1e3"])("falls back to the default for %j", (raw) => {
    expect(parseMaxPerHour(raw)).toBe(5);
  });
});

describe("the per-address brake", () => {
  it("lets N through in an hour, refuses the next, and does not count a refusal", () => {
    let now = 1_000_000;
    const limiter = createSignupLimiter({ maxPerHour: 3, now: () => now });
    expect([1, 2, 3].map(() => limiter.allow("1.2.3.4"))).toEqual([true, true, true]);
    expect(limiter.allow("1.2.3.4")).toBe(false);
    expect(limiter.allow("1.2.3.4")).toBe(false);
    now += 59 * 60 * 1000;
    expect(limiter.allow("1.2.3.4")).toBe(false);
    now += 2 * 60 * 1000; // the first three are now older than an hour
    expect(limiter.allow("1.2.3.4")).toBe(true);
  });
  it("counts each address on its own", () => {
    const limiter = createSignupLimiter({ maxPerHour: 1, now: () => 5 });
    expect(limiter.allow("a")).toBe(true);
    expect(limiter.allow("a")).toBe(false);
    expect(limiter.allow("b")).toBe(true);
  });
  it("keeps its memory bounded when a flood of different addresses arrives", () => {
    let now = 0;
    const limiter = createSignupLimiter({ maxPerHour: 1, now: () => now });
    for (let i = 0; i < 12_000; i += 1) {
      now += 1;
      expect(limiter.allow(`10.0.${Math.floor(i / 250)}.${i % 250}`)).toBe(true);
    }
    // the oldest were dropped to make room; the newest are still remembered
    expect(limiter.allow(`10.0.${Math.floor(11_999 / 250)}.${11_999 % 250}`)).toBe(false);
  });
});

describe("clientIp: only what a trusted platform wrote", () => {
  const h = (map: Record<string, string>) => ({ get: (n: string) => map[n] ?? null });
  const CF = "172.64.0.5"; // an address in Cloudflare's published ranges

  it("straight to our host: the LAST entry (the host appends it); what the sender wrote in front of it is not the caller", () => {
    expect(clientIp(h({ "x-forwarded-for": "203.0.113.7" }))).toBe("203.0.113.7");
    for (const written of ["6.6.6.6", "6.6.6.6, 7.7.7.7", `${CF}`, "not an ip", "x".repeat(300)]) expect(clientIp(h({ "x-forwarded-for": `${written}, 203.0.113.7` })), written).toBe("203.0.113.7");
    expect(clientIp(h({ "x-forwarded-for": "2001:db8::1" }))).toBe("2001:db8::1");
    expect(clientIp(h({ "x-forwarded-for": "::ffff:203.0.113.7" }))).toBe("203.0.113.7");
  });

  it("straight to our host, an invented cf-connecting-ip (or x-real-ip) changes nothing", () => {
    for (const invented of ["6.6.6.6", "7.7.7.7"]) expect(clientIp(h({ "x-forwarded-for": "203.0.113.7", "cf-connecting-ip": invented, "x-real-ip": invented }))).toBe("203.0.113.7");
    expect(clientIp(h({ "x-real-ip": "198.51.100.2" }))).toBe("unknown");
    expect(clientIp(h({ "cf-connecting-ip": "198.51.100.2" }))).toBe("unknown");
  });

  it("through Cloudflare (the last entry is Cloudflare's): the visitor Cloudflare named, whatever else the sender wrote", () => {
    for (const forwarded of [CF, `198.51.100.9, ${CF}`, `6.6.6.6, 198.51.100.9, ${CF}`]) expect(clientIp(h({ "x-forwarded-for": forwarded, "cf-connecting-ip": "198.51.100.9" })), forwarded).toBe("198.51.100.9");
    expect(clientIp(h({ "x-forwarded-for": "2a06:98c0:3600::103", "cf-connecting-ip": "2001:db8::9" }))).toBe("2001:db8::9");
    expect(clientIp(h({ "x-forwarded-for": `::ffff:${CF}`, "cf-connecting-ip": "198.51.100.9" }))).toBe("198.51.100.9");
  });

  it("through Cloudflare without a good visitor header: Cloudflare's address (shared, so stricter), never an entry the sender could write", () => {
    for (const bad of [undefined, "", "not an ip", "198.51.100.9, 6.6.6.6"]) expect(clientIp(h({ "x-forwarded-for": `6.6.6.6, ${CF}`, ...(bad === undefined ? {} : { "cf-connecting-ip": bad }) })), String(bad)).toBe(CF);
  });

  it("is 'unknown' for nothing or for something that is not an address", () => {
    expect(clientIp(h({}))).toBe("unknown");
    expect(clientIp(h({ "x-forwarded-for": "not an ip; drop table" }))).toBe("unknown");
    expect(clientIp(h({ "x-forwarded-for": "x".repeat(300) }))).toBe("unknown");
    expect(clientIp(h({ "x-forwarded-for": "203.0.113.7, " }))).toBe("unknown");
  });

  it("knows Cloudflare's ranges at their edges", () => {
    for (const ip of ["104.16.0.0", "104.27.255.255", "162.159.255.255", "131.0.75.255", "2606:4700::1", "2a06:98c7:ffff::1"]) expect(fromCloudflare(ip), ip).toBe(true);
    for (const ip of ["104.15.255.255", "104.28.0.0", "162.160.0.0", "131.0.76.0", "2606:4701::1", "2a06:98c8::1", "203.0.113.7", "2001:db8::1", "not an ip", ""]) expect(fromCloudflare(ip), ip).toBe(false);
  });
});
