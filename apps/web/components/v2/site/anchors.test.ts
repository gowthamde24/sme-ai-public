import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

/** The header and footer link to parts of the home page by "#id" (site audit 7 Dec 2026: #how-it-works and #lead-finder named nothing). Every such id must exist on the home page. */
describe("home page anchors", () => {
  const home = ["components/v2/site/v9/generated.tsx", "components/v2/site/v9/home.tsx", "components/v2/site/v9/islands.tsx", "components/v2/site/v9/samples.tsx"]
    .map((f) => {
      try {
        return readFileSync(f, "utf8");
      } catch {
        return "";
      }
    })
    .join("\n");
  it.each(["components/v2/site/SiteHeader.tsx", "components/v2/site/home2/HomeFooter.tsx"])("%s links only to sections that are there", (file) => {
    const wanted = [...readFileSync(file, "utf8").matchAll(/(?:`\$\{base\}|href=")#([a-z-]+)[`"]/g)].map((m) => m[1]).filter((id) => ["how", "finder", "how-it-works", "lead-finder"].includes(id));
    expect(wanted.length).toBeGreaterThan(0);
    for (const id of wanted) expect(home, `#${id}`).toContain(`id="${id}"`);
  });
});
