import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { MAPS_URL_MAX, isGoogleMapsUrl, normalizeMapsUrl } from "./maps-url";

describe("a Google Maps link (C1 #1693: the same rule as the API)", () => {
  it("takes the links Google Maps shares", () => {
    for (const u of ["https://maps.app.goo.gl/AbC123xyz", "https://goo.gl/maps/AbC123", "https://maps.google.com/?q=17.38,78.48", "https://www.google.com/maps/place/Sri+Silks/@17.3,78.4,17z", "https://google.com/maps?q=Guntur", "https://g.co/kgs/AbCd12", "  https://maps.app.goo.gl/AbC  "])
      expect(isGoogleMapsUrl(u), u).toBe(true);
  });
  it("refuses anything else: http, other sites, look-alikes, spaces, a user name, a port, too long, empty", () => {
    for (const u of ["http://maps.app.goo.gl/AbC", "https://example.com/maps", "https://maps.app.goo.gl.evil.com/x", "https://google.com.evil.com/maps", "https://goo.gl/AbC", "https://www.google.com/search?q=shop", "https://g.co/other", "https://maps.app.goo.gl/a b", "https://user:pw@maps.app.goo.gl/x", "https://maps.google.com:8443/x", `https://maps.app.goo.gl/${"a".repeat(MAPS_URL_MAX)}`, "", "maps.app.goo.gl/AbC", "javascript:alert(1)"])
      expect(isGoogleMapsUrl(u), u).toBe(false);
  });
});

describe("the shared list with the API and the database (packages/contracts/maps_url_examples.json, C1 #1693)", () => {
  const examples = JSON.parse(readFileSync(join(__dirname, "../../../../packages/contracts/maps_url_examples.json"), "utf8")) as { accepted: { why: string; url: string }[]; refused: { why: string; url: string }[] };
  it.each(examples.accepted.map((e) => [e.why, e.url]))("accepts %s", (_why, url) => expect(isGoogleMapsUrl(url)).toBe(true));
  it.each(examples.refused.map((e) => [e.why, e.url]))("refuses %s", (_why, url) => expect(isGoogleMapsUrl(url)).toBe(false));
});

describe("normalizeMapsUrl: the one spelling the API stores", () => {
  it("lowercases only the scheme and the host, so a pasted uppercase host passes the check; the place name keeps its case", () => {
    expect(normalizeMapsUrl("  HTTPS://Maps.Google.com/maps/place/Sri+Silks/@17.6,83.2,17z ")).toBe("https://maps.google.com/maps/place/Sri+Silks/@17.6,83.2,17z");
    expect(isGoogleMapsUrl("https://Maps.Google.com/?q=x")).toBe(false); // raw: refused, as the API does
    expect(isGoogleMapsUrl(normalizeMapsUrl("https://Maps.Google.com/?q=x"))).toBe(true);
    expect(normalizeMapsUrl("https://maps.app.goo.gl/AbCdEf")).toBe("https://maps.app.goo.gl/AbCdEf"); // short codes keep their case
    expect(isGoogleMapsUrl(normalizeMapsUrl("https://maps.app.goo.gl/%E2%80%8BAbC"))).toBe(false); // an encoded invisible character
  });
});
