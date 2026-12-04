import { describe, expect, it } from "vitest";

import nextConfig from "../../next.config";

describe("public sample files are cacheable (site audit 5 Dec 2026, A7); pages are not", async () => {
  const rules = (await nextConfig.headers?.()) ?? [];
  const cache = (source: string) => rules.find((r) => r.source === source)?.headers.find((h) => h.key === "Cache-Control")?.value;
  it("the sample list is fresh for five minutes, the audio for a day (a week while checked)", () => {
    expect(cache("/samples/manifest.json")).toMatch(/max-age=300/);
    expect(cache("/samples/:path*.mp3")).toMatch(/max-age=86400, stale-while-revalidate=604800/);
  });
  it("no rule makes a page public-cacheable (pages depend on the language/consent cookies and carry a per-request nonce)", () => {
    for (const r of rules) {
      if (["/:path*", "/sw.js"].includes(r.source)) expect(r.headers.find((h) => h.key === "Cache-Control")?.value ?? "").not.toMatch(/public/);
    }
  });
});
