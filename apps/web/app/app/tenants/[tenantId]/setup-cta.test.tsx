import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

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
});
