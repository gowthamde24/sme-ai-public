import { describe, expect, it } from "vitest";

import { guessFabric } from "./fabric-guess";

describe("the fabric a name points to", () => {
  it.each([
    ["TEST Mysore silk", "mysore_silk"],
    ["Banarasi brocade", "banarasi"],
    ["Cotton silk festival", "cotton_silk"],
    ["Cotton handloom", "pure_cotton"],
    ["Maroon Kanchipuram with temple border", "kanchi_pattu"],
    ["ధర్మవరం పట్టు చీర", "dharmavaram_silk"],
  ])("%s -> %s", (name, fabric) => expect(guessFabric(name)).toBe(fabric));
  it.each(["Kanchi cotton", "Poly cotton", "Mysore crepe", "Banarasi georgette", "Cotton silk georgette", "Art silk kanchi", "Handloom silk", "Handloom saree", "Chanderi plain", "కంచి కాటన్ చీర", "Kanchi style saree", "Cottonwood print", "Mysore cotton"])("%s: not sure, so not known", (name) => expect(guessFabric(name)).toBeNull());
  it.each([["Cotton silk saree", "cotton_silk"], ["Silk cotton saree", "cotton_silk"], ["కంచిపట్టు చీర", "kanchi_pattu"], ["बनारसी साड़ी", "banarasi"], ["ಮೈಸೂರು ಸಿಲ್ಕ್ ಸೀರೆ", "mysore_silk"], ["Soft silk, blue", "soft_silk"], ["Kanchi pattu bridal red", "kanchi_pattu"]])("%s -> %s", (name, fabric) => expect(guessFabric(name)).toBe(fabric));
  it("says nothing when the name says nothing", () => {
    expect(guessFabric("")).toBeNull();
    expect(guessFabric("Red wedding saree")).toBeNull();
  });
});
