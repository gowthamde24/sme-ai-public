import { describe, expect, it } from "vitest";

import { DISTRICTS, cityChoices, voicelinkCity } from "./cities";

describe("the city list of the verification form (owner, 25 Dec 2026)", () => {
  it("the three launch states have today's districts (28, 33, 31), each name once", () => {
    expect(DISTRICTS["Andhra Pradesh"]).toHaveLength(28);
    expect(DISTRICTS["Telangana"]).toHaveLength(33);
    expect(DISTRICTS["Karnataka"]).toHaveLength(31);
    for (const list of Object.values(DISTRICTS)) expect(new Set(list.map((d) => d.name)).size).toBe(list.length);
  });
  it("PIN 515671 (Dharmavaram): Ananthapuramu chosen first, then the PIN's names, Sri Sathya Sai on the list, old names after", () => {
    const { options, first } = cityChoices("Andhra Pradesh", { district: "Ananthapur", names: ["Dharmavaram", "Dharmavaram Bazar"] });
    expect(first).toBe("Ananthapuramu");
    expect(options.slice(0, 3)).toEqual(["Ananthapuramu", "Dharmavaram", "Dharmavaram Bazar"]);
    expect(options).toContain("Sri Sathya Sai");
    expect(options).not.toContain("Ananthapur");
    expect(options.indexOf("YSR Kadapa")).toBeLessThan(options.indexOf("Nellore"));
    expect(new Set(options.map((o) => o.toLowerCase())).size).toBe(options.length);
  });
  it("the spellings VoiceLink is known to want", () => {
    for (const s of ["Anantapur", "ananthapur", "Anantapuramu", " Anantapur "]) expect(voicelinkCity(s)).toBe("Ananthapuramu");
    expect(voicelinkCity("Hyderabad")).toBe("Hyderabad");
  });
  it("another state: only the PIN's names (then the free field); no PIN names = no list", () => {
    expect(cityChoices("Tamil Nadu", { district: "Chennai", names: ["Egmore"] }).options).toEqual(["Chennai", "Egmore"]);
    expect(cityChoices("Tamil Nadu", null).options).toEqual([]);
  });
});

describe("review of the batch", () => {
  it("Cuddapah and Kadapa are YSR Kadapa", () => {
    for (const s of ["Cuddapah", "kadapa", "YSR"]) expect(voicelinkCity(s)).toBe("YSR Kadapa");
  });
});
