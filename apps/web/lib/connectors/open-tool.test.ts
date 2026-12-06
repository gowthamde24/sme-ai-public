import { describe, expect, it } from "vitest";

import { SAMPLE_PAGE } from "@/lib/crm-push/sample";

import { cardToOpen } from "./open-tool";

describe("which card ?tool= opens", () => {
  it("the card of a tool the API gave, by its own type word", () => {
    expect(cardToOpen("hubspot", SAMPLE_PAGE)?.type).toBe("hubspot");
    expect(cardToOpen("leadsquared", SAMPLE_PAGE)?.type).toBe("leadsquared");
  });
  it("nothing for no word, a made-up word, a word of the wrong shape, a tool we have not registered with, or no connectors page", () => {
    expect(cardToOpen(undefined, SAMPLE_PAGE)).toBeNull();
    expect(cardToOpen("nothing_here", SAMPLE_PAGE)).toBeNull();
    for (const bad of ["../x", "HubSpot", "hub spot", "<script>", "a", "x".repeat(40)]) expect(cardToOpen(bad, SAMPLE_PAGE), bad).toBeNull();
    const needs = { ...SAMPLE_PAGE, items: SAMPLE_PAGE.items.map((c) => (c.type === "hubspot" ? { ...c, state: "needs_setup" as const } : c)) };
    expect(cardToOpen("hubspot", needs)).toBeNull();
    expect(cardToOpen("hubspot", null)).toBeNull();
  });
});
