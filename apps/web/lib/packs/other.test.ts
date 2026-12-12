import { describe, expect, it } from "vitest";

import { OTHER_TYPE, typeGroups } from "./other";
import type { SignupCard } from "./signup";

const words = { deep: "Built for", leads: "Lead Desk", all: "All", other: "Other", otherTagline: "Something else" };
const card = (id: string, category: SignupCard["category"]): SignupCard => ({ id, name: id, tagline: id, category, accent: "call", validated: true }) as unknown as SignupCard;

describe("the list of business types", () => {
  it("never has two groups with one key: 'Other' joins the group of the types the API sends without one", () => {
    const groups = typeGroups([card("a", { id: "retail", name: "Retail", colour: "call", order: 1 }), card("b", null), card(OTHER_TYPE, null)], new Set(), words);
    expect(groups.map((g) => g.key)).toEqual(["retail", "other"]);
    expect(groups[1].options.map((o) => o.id)).toEqual(["b", OTHER_TYPE]);
  });
});
