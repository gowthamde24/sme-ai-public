import { describe, expect, it } from "vitest";

import { MAPS_URL_MAX, isGoogleMapsUrl } from "./maps-url";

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
