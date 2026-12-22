import { describe, expect, it } from "vitest";

import { namesOf, neverSayProblem, phrasesOf, rangeBackwards, rowFilled, sellFormOf, setupMinutes, typicalMinutes, withIds } from "./guided-logic";
import { firstOpenStep, isFresh, itemsOf, NEW_LOCAL, stepIndex, stepsOf, STEPS, viewOf, type Local } from "./setup-logic";
import { defaultHours, fresh, guided } from "./setup-test-kit";

const L = (o: Partial<Local> = {}): Local => ({ ...NEW_LOCAL, ...o });
const saved = { settings: { ...defaultHours, is_default: false }, saved: true };

describe("setup logic (job BJ)", () => {
  it("the steps are shop, hours, saree, your assistant, ready (no invitation step: the API has none)", () => {
    expect(STEPS).toEqual(["shop", "hours", "saree", "agent", "ready"]);
  });
  it("a workspace is brand new only when the hours were never saved AND the catalogue is empty, both read", () => {
    expect(isFresh(fresh())).toBe(true);
    expect(isFresh(fresh({ hours: saved }))).toBe(false);
    expect(isFresh(fresh({ sarees: 1 }))).toBe(false);
    expect(isFresh(fresh({ hours: null }))).toBe(false); // a failed read is never "new"
    expect(isFresh(fresh({ sarees: null }))).toBe(false);
  });
  it("the items are read from the API's data, plus what this device saw; unknown is not done", () => {
    expect(itemsOf(fresh(), L()).map((i) => [i.id, i.done])).toEqual([["hours", false], ["saree", false], ["agent", false]]);
    expect(itemsOf(fresh({ hours: saved, sarees: 3 }), L({ agentSeen: true })).every((i) => i.done)).toBe(true);
    expect(itemsOf(fresh({ hours: null, sarees: null }), L({ hoursDone: true, sareeDone: true })).filter((i) => i.done).map((i) => i.id)).toEqual(["hours", "saree"]);
    expect(itemsOf(fresh(), L()).map((i) => i.step)).toEqual([1, 2, 3]);
  });
  it("a new workspace shows the wizard; skipped or finished shows the checklist; hidden or all done shows Today as it is", () => {
    expect(viewOf(fresh(), L())).toBe("wizard");
    expect(viewOf(fresh(), L({ state: "skipped" }))).toBe("checklist");
    expect(viewOf(fresh(), L({ state: "done" }))).toBe("checklist");
    expect(viewOf(fresh(), L({ state: "dismissed" }))).toBe("plain");
    expect(viewOf(fresh({ hours: saved, sarees: 2 }), L({ agentSeen: true }))).toBe("plain");
    expect(viewOf(fresh({ hours: saved, sarees: 2 }), L({ state: "skipped", agentSeen: true }))).toBe("plain");
  });
  it("an established workspace (hours saved or sarees there) gets the checklist, not the wizard", () => {
    expect(viewOf(fresh({ hours: saved }), L())).toBe("checklist");
    expect(viewOf(fresh({ sarees: 4 }), L())).toBe("checklist");
  });
  it("when the facts cannot be read there is no wizard (Today is never blocked on a failed read)", () => {
    expect(viewOf(fresh({ hours: null, sarees: null }), L())).toBe("checklist");
  });
  it("RESUME: a person who has gone past the first step stays in the wizard, even after what they saved makes the facts say 'not new', and even when the last step marks itself seen", () => {
    expect(viewOf(fresh({ hours: saved }), L({ step: 2 }))).toBe("wizard");
    expect(viewOf(fresh({ hours: saved, sarees: 1 }), L({ step: 4, agentSeen: true }))).toBe("wizard");
    expect(viewOf(fresh(), L({ step: 3, state: "skipped" }))).toBe("checklist"); // skipping leaves it
  });
  it("'Continue setup' opens the first thing left, or the first step when nothing is", () => {
    expect(firstOpenStep(itemsOf(fresh(), L()))).toBe(1);
    expect(firstOpenStep(itemsOf(fresh({ hours: saved }), L()))).toBe(2);
    expect(firstOpenStep(itemsOf(fresh({ hours: saved, sarees: 1 }), L()))).toBe(3);
    expect(firstOpenStep(itemsOf(fresh({ hours: saved, sarees: 1 }), L({ agentSeen: true })))).toBe(0);
  });
});

describe("guided setup v1: which questions a workspace gets", () => {
  it("without the guided facts it is exactly the four-step wizard of job BJ", () => {
    expect(stepsOf(fresh())).toEqual([...STEPS]);
  });
  it("the Owner of a services business: name, address, hours, what you sell, prices, never say, who gets back, try it, assistant, ready", () => {
    expect(stepsOf(guided())).toEqual(["shop", "name", "address", "hours", "sell", "prices", "promises", "callback", "ask", "agent", "ready"]);
  });
  it("an Admin gets no address question (the API takes it from the Owner only)", () => {
    expect(stepsOf(guided({ role: "admin" }))).not.toContain("address");
    expect(stepsOf(guided({ role: "admin" }))).toContain("name");
  });
  it("a textile shop whose list is the catalogue keeps the saree step (no names and prices questions)", () => {
    const s = stepsOf(guided({ sell: { style: "products", catalogue: true } }));
    expect(s).toContain("saree");
    expect(s).not.toContain("sell");
    expect(s).not.toContain("prices");
  });
  it("a products business without the catalogue gets neither (its list cannot be saved anywhere yet); a failed read leaves its question out", () => {
    const s = stepsOf(guided({ sell: { style: "products", catalogue: false } }));
    expect(s.some((x) => x === "saree" || x === "sell" || x === "prices")).toBe(false);
    expect(stepsOf(guided({ sell: null }))).not.toContain("sell");
    expect(stepsOf(guided({ profile: null }))).not.toContain("name");
    expect(stepsOf(guided({ profile: null }))).not.toContain("address");
    expect(stepsOf(guided({ talk: null }))).not.toContain("promises");
    expect(stepsOf(guided({ callback: null }))).not.toContain("callback");
    expect(stepsOf(guided({ canAsk: false }))).not.toContain("ask");
  });
  it("RESUME: the step is found by its id; an older memory with only a number is kept inside the list", () => {
    const s = stepsOf(guided());
    expect(stepIndex(s, { at: "prices", step: 1 })).toBe(s.indexOf("prices"));
    expect(stepIndex(s, { at: "saree", step: 3 })).toBe(3); // an id this workspace does not have: the number
    expect(stepIndex(s, { at: null, step: 99 })).toBe(s.length - 1);
    expect(viewOf(fresh(), L({ at: "hours" }))).toBe("wizard");
  });
  it("the checklist has no saree item where there is no saree step", () => {
    expect(itemsOf(guided(), L()).map((i) => i.id)).toEqual(["hours", "agent"]);
  });
});

describe("guided setup v1: the pure parts of the questions", () => {
  it("names: one per line, trimmed, no empty or repeated lines, at most 20", () => {
    expect(namesOf(" Haircut \n\nFacial\nhaircut\n  Bridal   makeup ")).toEqual(["Haircut", "Facial", "Bridal makeup"]);
    expect(namesOf(Array.from({ length: 30 }, (_, i) => `Item ${i}`).join("\n"))).toHaveLength(20);
  });
  it("a name keeps its id (a retry is the same entry); a new name gets a new one", () => {
    let n = 0;
    const mint = () => `id-${++n}`;
    const first = withIds(["A", "B"], [], mint);
    const again = withIds(["B", "C"], [{ ...first[1], saved: true }], mint);
    expect(again).toEqual([{ name: "B", id: "id-2", saved: true }, { name: "C", id: "id-3", saved: false }]);
  });
  it("a service: the lowest is the price; a highest above it marks it 'from'; no time is guessed", () => {
    expect(sellFormOf("services", "Facial", { low: "800", high: "1,500" })).toEqual({ name: "Facial", minutes: "", price: "800", priceFrom: true, booking: "any_day", place: "" });
    expect(sellFormOf("services", "Facial", { low: "800" })).toMatchObject({ price: "800", priceFrom: false });
    expect(sellFormOf("services", "Facial", { low: "800", high: "800" })).toMatchObject({ priceFrom: false });
  });
  it("a course, a property and a price-list line carry the other things their entry needs", () => {
    expect(sellFormOf("courses", "Spoken English", { low: "3000", batch: "Mornings" })).toMatchObject({ name: "Spoken English", batch: "Mornings", fee: "3000" });
    expect(sellFormOf("properties", "2 BHK", { low: "45 lakh", location: "Madhapur", size: "1200" })).toMatchObject({ location: "Madhapur", size: "1200", sizeUnit: "sq_ft", price: "45 lakh" });
    expect(sellFormOf("pricelist", "Cotton saree", { low: "450", moq: "10" })).toMatchObject({ moq: "10", unit: "piece", rates: [{ fromQty: "10", rate: "450" }] });
  });
  it("a row is filled without the highest price; a highest below the lowest is caught", () => {
    expect(rowFilled("services", { low: "100" })).toBe(true);
    expect(rowFilled("courses", { low: "100" })).toBe(false);
    expect(rangeBackwards({ low: "900", high: "500" })).toBe(true);
    expect(rangeBackwards({ low: "500", high: "900" })).toBe(false);
  });
  it("never say: phrases one per line; 2 to 80 letters, at most 20 with the kept ones, no phrase twice (case, spaces and punctuation do not count)", () => {
    expect(phrasesOf(" free delivery \n\n extra   discount")).toEqual(["free delivery", "extra discount"]);
    expect(neverSayProblem(["guaranteed delivery"], ["free delivery"])).toBeNull();
    expect(neverSayProblem([], ["x"])).toBe("invalid");
    expect(neverSayProblem([], ["x".repeat(81)])).toBe("invalid");
    expect(neverSayProblem(Array.from({ length: 19 }, (_, i) => `phrase ${i}`), ["one", "two"])).toBe("too_many_never_say");
    expect(neverSayProblem(["Free delivery"], ["free  delivery!"])).toBe("duplicate");
  });
  it("about N minutes: 45 s a question, 2 min for the saree photo, 15 s a screen that only tells; a typical shop is about 7, a textile shop about 8", () => {
    expect(setupMinutes(["shop", "agent", "ready"])).toBe(1);
    expect(typicalMinutes(false)).toBe(7);
    expect(typicalMinutes(true)).toBe(8);
    expect(setupMinutes(stepsOf(guided()))).toBe(7);
  });
});
