import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Knows, KnowsKey } from "@/lib/api/assistant-knows";

import { setupCtaOf } from "./setup-cta";

const base = "/app/tenants/T";
const newShop = { shop: false, catalogue: false };
const draw = (node: React.ReactNode) => render(<>{node}</>);

describe("Today's 'Set up your assistant' link (guided setup v1)", () => {
  it("a new shop's Owner who has not started: one big link to /setup with the honest minutes (7, or 8 with the saree photo step)", () => {
    draw(setupCtaOf({ owner: true, done: newShop, progress: "none", catalogue: false, lang: "en", base }));
    expect(screen.getByRole("link", { name: "Set up your assistant, about 7 minutes" })).toHaveAttribute("href", `${base}/setup`);
    expect(screen.getByText("One question at a time. You can skip any of them.")).toBeInTheDocument();
    expect(document.querySelector('[data-part="setup-cta"]')).not.toBeNull();
  });
  it("a textile shop (the catalogue) says about 8 minutes", () => {
    draw(setupCtaOf({ owner: true, done: { shop: true, catalogue: false }, progress: "none", catalogue: true, lang: "en", base }));
    expect(screen.getByRole("link", { name: "Set up your assistant, about 8 minutes" })).toBeInTheDocument();
  });
  it("started but not finished: 'Continue setup'", () => {
    draw(setupCtaOf({ owner: true, done: newShop, progress: "started", catalogue: false, lang: "en", base }));
    expect(screen.getByRole("link", { name: "Continue setup" })).toHaveAttribute("href", `${base}/setup`);
  });
  it("nothing after finishing or skipping, for a shop that has its details, for anyone but the Owner, or when the facts could not be read", () => {
    expect(setupCtaOf({ owner: true, done: newShop, progress: "done", catalogue: false, lang: "en", base })).toBeNull();
    expect(setupCtaOf({ owner: true, done: newShop, progress: "skipped", catalogue: false, lang: "en", base })).toBeNull();
    expect(setupCtaOf({ owner: true, done: { shop: true, catalogue: true }, progress: "none", catalogue: false, lang: "en", base })).toBeNull();
    expect(setupCtaOf({ owner: false, done: newShop, progress: "none", catalogue: false, lang: "en", base })).toBeNull();
    expect(setupCtaOf({ owner: true, done: null, progress: "none", catalogue: false, lang: "en", base })).toBeNull();
  });
  it("is said in the person's language", () => {
    draw(setupCtaOf({ owner: true, done: newShop, progress: "none", catalogue: false, lang: "te", base }));
    expect(screen.getByRole("link")).toHaveTextContent("సుమారు 7 నిమిషాలు");
  });

  describe("safe saves (23 Dec): the assistant's knows answer decides when it is there", () => {
    const ALL: KnowsKey[] = ["name_town", "address_map", "hours", "sells", "prices", "never_promise", "call_back"];
    const knowsOf = (known: KnowsKey[]): Knows => ({ available: true, notesFit: true, items: ALL.map((key) => ({ key, known: known.includes(key), summary: null, fact: null })) });
    const filled = knowsOf(["name_town", "hours", "sells", "prices"]);
    it("name, what it sells (a price list, no catalogue items) and hours known: no button, even though the day-one facts say no catalogue", () => {
      expect(setupCtaOf({ owner: true, done: { shop: true, catalogue: false }, progress: "none", catalogue: false, lang: "en", base, knows: filled })).toBeNull();
      expect(setupCtaOf({ owner: true, done: null, progress: "started", catalogue: false, lang: "en", base, knows: filled })).toBeNull();
    });
    it("a new empty shop whose assistant is live (no day-one facts read): the button", () => {
      draw(setupCtaOf({ owner: true, done: null, progress: "none", catalogue: false, lang: "en", base, knows: knowsOf([]) }));
      expect(screen.getByRole("link", { name: "Set up your assistant, about 7 minutes" })).toBeInTheDocument();
    });
    it("half filled (name and items, no hours): the button, though the day-one facts would hide it", () => {
      draw(setupCtaOf({ owner: true, done: { shop: true, catalogue: true }, progress: "started", catalogue: true, lang: "en", base, knows: knowsOf(["name_town", "sells"]) }));
      expect(screen.getByRole("link", { name: "Continue setup" })).toBeInTheDocument();
    });
    it("knows unreadable (null, or the API cannot tell): the day-one rule as before", () => {
      const unknown: Knows = { available: false };
      expect(setupCtaOf({ owner: true, done: { shop: true, catalogue: true }, progress: "none", catalogue: false, lang: "en", base, knows: unknown })).toBeNull();
      expect(setupCtaOf({ owner: true, done: null, progress: "none", catalogue: false, lang: "en", base, knows: null })).toBeNull();
      draw(setupCtaOf({ owner: true, done: newShop, progress: "none", catalogue: false, lang: "en", base, knows: unknown }));
      expect(screen.getByRole("link", { name: "Set up your assistant, about 7 minutes" })).toBeInTheDocument();
    });
    it("finished or skipped, or not the Owner: nothing, whatever knows says", () => {
      for (const progress of ["done", "skipped"] as const) expect(setupCtaOf({ owner: true, done: newShop, progress, catalogue: false, lang: "en", base, knows: knowsOf([]) })).toBeNull();
      expect(setupCtaOf({ owner: false, done: newShop, progress: "none", catalogue: false, lang: "en", base, knows: knowsOf([]) })).toBeNull();
    });
  });
});
