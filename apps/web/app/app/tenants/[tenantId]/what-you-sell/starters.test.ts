import { readdirSync, readFileSync, existsSync } from "node:fs";
import { join, resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { STARTER_PACKS } from "@/lib/lists/starter-packs";

const ROOT = resolve(__dirname, "../../../../../../..");
const packs = readdirSync(join(ROOT, "packages/packs"), { withFileTypes: true }).filter((e) => e.isDirectory() && existsSync(join(ROOT, "packages/packs", e.name, "pack.json"))).map((e) => e.name);
const migrations = readdirSync(join(ROOT, "supabase/migrations")).map((f) => readFileSync(join(ROOT, "supabase/migrations", f), "utf8")).join("\n");

describe("who is offered the starter lists", () => {
  it("exactly the business types the database has starter lists for (lib/lists/starter-packs.ts)", () => {
    const seeded = [...new Set([...migrations.matchAll(/insert into public\.sell_list_starters[\s\S]*?;/g)].flatMap((m) => [...m[0].matchAll(/\(\s*'([a-z0-9_]+)'\s*,/g)].map((r) => r[1])))].sort();
    expect(seeded.length).toBeGreaterThan(0);
    expect([...STARTER_PACKS].sort()).toEqual(seeded);
  });
  it("every business type offered the button is a real pack", () => {
    for (const id of STARTER_PACKS) expect(packs, id).toContain(id);
  });
});
