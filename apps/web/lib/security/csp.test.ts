import { describe, expect, it } from "vitest";

import { RAZORPAY_CONNECT, RAZORPAY_FRAME, buildCsp, voiceSocketOrigin, newNonce, storageOrigin } from "./csp";
import { securityHeaders } from "./headers";

const directive = (csp: string, name: string) =>
  csp.split("; ").find((d) => d === name || d.startsWith(name + " ")) ?? "";

describe("buildCsp", () => {
  const prod = buildCsp("NONCE123", false);
  const dev = buildCsp("NONCE123", true);

  it("Meta's pixel hosts only when asked (the public pages with META_PIXEL_ID set): the script host, and the beacon as an image and a request", () => {
    const off = buildCsp("n", false);
    expect(off).not.toMatch(/facebook/);
    const on = buildCsp("n", false, null, false, null, false, false, false, true);
    expect(directive(on, "script-src")).toContain("https://connect.facebook.net");
    expect(directive(on, "img-src")).toContain("https://www.facebook.com");
    expect(directive(on, "connect-src")).toContain("https://www.facebook.com");
    expect(on).not.toMatch(/frame-src[^;]*facebook/); // no Meta frames for the pixel
  });
  it("allows scripts only by nonce (and what a nonced script loads), never inline", () => {
    for (const csp of [prod, dev]) {
      const script = directive(csp, "script-src");
      expect(script).toContain("'nonce-NONCE123'");
      expect(script).toContain("'strict-dynamic'");
      expect(script).not.toContain("'unsafe-inline'");
      expect(script).not.toMatch(/https?:|\*/);
    }
  });

  it("allows eval only in development", () => {
    expect(directive(prod, "script-src")).not.toContain("unsafe-eval");
    expect(directive(dev, "script-src")).toContain("'unsafe-eval'");
  });

  it("allows inline style ATTRIBUTES only, style elements need the nonce", () => {
    expect(directive(prod, "style-src")).toBe("style-src 'self' 'nonce-NONCE123'");
    expect(directive(prod, "style-src")).not.toContain("unsafe-inline");
    expect(directive(dev, "style-src")).toContain("'unsafe-inline'"); // hot reload only
    expect(directive(prod, "style-src-attr")).toBe("style-src-attr 'unsafe-inline'");
  });

  it("forbids framing, plugins, base-tag tricks and foreign form targets", () => {
    for (const d of ["frame-ancestors 'none'", "object-src 'none'", "base-uri 'self'", "form-action 'self'", "default-src 'self'"])
      expect(directive(prod, d.split(" ")[0])).toBe(d);
  });

  it("lets the browser talk to this app only (the API and Supabase are called from the server)", () => {
    expect(directive(prod, "connect-src")).toBe("connect-src 'self'");
    expect(directive(prod, "connect-src")).not.toMatch(/https?:\/\//);
    expect(directive(prod, "script-src")).not.toMatch(/https?:\/\//);
  });

  it("upgrades insecure requests in production only", () => {
    expect(prod).toContain("upgrade-insecure-requests");
    expect(dev).not.toContain("upgrade-insecure-requests");
  });

  it("allows the authenticator QR code (a data URI image) and nothing remote", () => {
    expect(directive(prod, "img-src")).toBe("img-src 'self' blob: data: https://lh3.googleusercontent.com"); // + the one Google address of profile photos
    expect(directive(prod, "media-src")).toBe("media-src 'self' blob:"); // the spoken answer, played from a blob: only (job BF)
  });

  it("opens connect-src to the API's socket only where Talk to your assistant is on (job DV), and only to that address", () => {
    expect(directive(prod, "connect-src")).toBe("connect-src 'self'");
    const on = buildCsp("n", false, null, false, voiceSocketOrigin("https://sme-api-1.asia-south1.run.app/"));
    expect(directive(on, "connect-src")).toBe("connect-src 'self' wss://sme-api-1.asia-south1.run.app");
    expect(voiceSocketOrigin("http://localhost:8000")).toBe("ws://localhost:8000");
    for (const bad of [undefined, "", "ftp://x.example", "not a url", "javascript:alert(1)"]) expect(voiceSocketOrigin(bad)).toBeNull();
  });

  it("lets the offline worker come from this site only (job BL)", () => {
    expect(directive(prod, "worker-src")).toBe("worker-src 'self'");
  });
});

describe("the catalogue's photos (job BC)", () => {
  it("allows ONE more origin for images, the Supabase project's, and nothing else changes", () => {
    const withStorage = buildCsp("NONCE123", false, "https://abc.supabase.co");
    expect(directive(withStorage, "img-src")).toBe("img-src 'self' blob: data: https://abc.supabase.co https://lh3.googleusercontent.com");
    expect(directive(withStorage, "connect-src")).toBe("connect-src 'self'");
    expect(directive(withStorage, "script-src")).not.toContain("supabase");
    expect(directive(withStorage, "style-src")).not.toContain("supabase");
    expect(withStorage.replace(" https://abc.supabase.co", "")).toBe(buildCsp("NONCE123", false));
  });

  it("takes only the origin of the public URL: no path, no wildcard, no other scheme", () => {
    expect(storageOrigin("https://abc.supabase.co/storage/v1/x?token=1")).toBe("https://abc.supabase.co");
    expect(storageOrigin("http://127.0.0.1:54321")).toBe("http://127.0.0.1:54321");
    expect(storageOrigin("javascript:alert(1)")).toBeNull();
    expect(storageOrigin("data:text/html,x")).toBeNull();
    expect(storageOrigin("not a url")).toBeNull();
    expect(storageOrigin(undefined)).toBeNull();
    expect(storageOrigin("")).toBeNull();
  });
});

describe("newNonce", () => {
  it("is unpredictable: 128 bits, different every time, base64", () => {
    const seen = new Set(Array.from({ length: 200 }, () => newNonce()));
    expect(seen.size).toBe(200);
    for (const n of seen) expect(n).toMatch(/^[A-Za-z0-9+/]{22}==$/);
  });
});

describe("securityHeaders", () => {
  const names = (production: boolean) => Object.fromEntries(securityHeaders(production).map((h) => [h.key, h.value]));

  it("always sets the basic set", () => {
    const h = names(false);
    expect(h["X-Content-Type-Options"]).toBe("nosniff");
    expect(h["Referrer-Policy"]).toBe("strict-origin-when-cross-origin");
    expect(h["X-Frame-Options"]).toBe("DENY");
    expect(h["Cross-Origin-Opener-Policy"]).toBe("same-origin");
    expect(h["Permissions-Policy"]).toMatch(/camera=\(\).*microphone=\(self\).*geolocation=\(\)/);
    expect(h["Permissions-Policy"]).not.toMatch(/microphone=(\(\)|\*)/); // not shut off (the Ask box records) and not open to every origin
  });

  it("sends HSTS in production only, for two years including subdomains", () => {
    expect(names(false)["Strict-Transport-Security"]).toBeUndefined();
    expect(names(true)["Strict-Transport-Security"]).toBe("max-age=63072000; includeSubDomains");
  });

  it("leaves the Content-Security-Policy to the proxy (it carries a nonce)", () => {
    expect(names(true)["Content-Security-Policy"]).toBeUndefined();
  });
});

describe("Razorpay's Checkout (owner's C9): its addresses only while RAZORPAY_CHECKOUT is on", () => {
  it("off: no Razorpay address anywhere", () => {
    expect(buildCsp("N", false)).not.toMatch(/razorpay/i);
  });
  it("on: its frame and its two connect addresses, nothing else widened (no wildcard, no script host)", () => {
    const csp = buildCsp("N", false, null, false, null, true);
    expect(csp).toContain(`frame-src ${RAZORPAY_FRAME}`);
    expect(csp).toContain(`connect-src 'self' ${RAZORPAY_CONNECT}`);
    expect(csp).toContain("script-src 'self' 'nonce-N' 'strict-dynamic'");
    expect(csp).not.toMatch(/\*|checkout\.razorpay\.com/);
  });
  it("with Turnstile as well: one frame-src with both", () => {
    expect(buildCsp("N", false, null, true, null, true)).toContain(`frame-src https://challenges.cloudflare.com ${RAZORPAY_FRAME}`);
  });
});

describe("Meta's Embedded Signup (the WhatsApp page only)", () => {
  it("adds the frames and connections of the SDK only when asked; never a script host, never a wildcard", () => {
    const off = buildCsp("n", false);
    expect(off).not.toContain("facebook.com");
    const on = buildCsp("n", false, null, false, null, false, true);
    expect(on).toContain("frame-src https://www.facebook.com https://web.facebook.com");
    expect(on).toContain("connect-src 'self' https://graph.facebook.com https://www.facebook.com https://web.facebook.com");
    expect(on).toMatch(/script-src 'self' 'nonce-n' 'strict-dynamic'(;|$)/);
    expect(on).not.toContain("*");
  });
  it("sits next to the others in one frame-src", () => {
    expect(buildCsp("n", false, null, true, null, true, true)).toMatch(/frame-src https:\/\/challenges\.cloudflare\.com https:\/\/api\.razorpay\.com https:\/\/www\.facebook\.com https:\/\/web\.facebook\.com/);
  });
});

