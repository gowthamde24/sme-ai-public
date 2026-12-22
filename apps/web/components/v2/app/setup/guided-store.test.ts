import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { NEW_GUIDED } from "./guided-steps";
import { readGuided, resetGuidedStore, subscribeGuided, writeGuided } from "./guided-store";

const A = "11111111-1111-4111-8111-111111111111";
const names = [{ name: "Facial", id: "33333333-3333-4333-8333-333333333333", saved: true }];

beforeEach(() => {
  window.localStorage.clear();
  resetGuidedStore();
});
afterEach(() => vi.restoreAllMocks());

describe("this device's memory of the guided questions (guided setup v1)", () => {
  it("keeps the step's id, the questions saved and the typed names across a reload, under its own key (never the first-run setup's)", () => {
    expect(readGuided(A)).toEqual(NEW_GUIDED);
    writeGuided(A, { at: "prices", saved: ["name", "sell"], names });
    resetGuidedStore();
    expect(readGuided(A)).toEqual({ at: "prices", saved: ["name", "sell"], names });
    expect(window.localStorage.getItem(`sme.setup.v1.${A}`)).toBeNull();
  });
  it("drops what is not ours", () => {
    window.localStorage.setItem(`sme.setup.gs.v1.${A}`, JSON.stringify({ at: "hack", saved: ["name", "x"], names: [{ name: "A", id: "not-an-id" }, { name: "", id: names[0].id }, "x"] }));
    expect(readGuided(A)).toEqual({ at: null, saved: ["name"], names: [] });
    resetGuidedStore();
    window.localStorage.setItem(`sme.setup.gs.v1.${A}`, "{not json");
    expect(readGuided(A)).toEqual(NEW_GUIDED);
  });
  it("tells subscribers, and works when the browser will not store anything", () => {
    const seen = vi.fn();
    const off = subscribeGuided(seen);
    writeGuided(A, { at: "name" });
    expect(seen).toHaveBeenCalledTimes(1);
    off();
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    writeGuided(A, { at: "hours" });
    expect(readGuided(A).at).toBe("hours");
  });
});
