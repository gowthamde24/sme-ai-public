import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";

const WEB = resolve(__dirname, "../../../..");
const VIEW = readFileSync(resolve(__dirname, "ProductsView.tsx"), "utf8");

describe("the catalogue's import button", () => {
  it("opens a page that exists: Settings > Data, where a product list is imported", () => {
    expect(VIEW).toContain("`${base}/settings/all?section=data`");
    expect(existsSync(resolve(WEB, "app/app/tenants/[tenantId]/settings/all/page.tsx"))).toBe(true);
    expect(VIEW).not.toContain("/data/import");
  });
  it("promises a product list, not prices: that import takes names and stock only", () => {
    expect((appDict("en") as Record<string, string>)["mat.products.import"]).toBe("Import a product list");
  });
});
