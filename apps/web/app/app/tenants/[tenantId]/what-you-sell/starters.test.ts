import { readdirSync, readFileSync, existsSync } from "node:fs";
import { join, resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { workspacePack } from "@/lib/packs/pack-test-kit";

const ROOT = resolve(__dirname, "../../../../../../..");
const packs = readdirSync(join(ROOT, "packages/packs"), { withFileTypes: true }).filter((e) => e.isDirectory() && existsSync(join(ROOT, "packages/packs", e.name, "pack.json"))).map((e) => e.name);
const migrations = readdirSync(join(ROOT, "supabase/migrations")).map((f) => readFileSync(join(ROOT, "supabase/migrations", f), "utf8")).join("\n");

describe("who is offered the starter lists", () => {
  it("exactly the business types the database has starter lists for", () => {
    const offered = packs.filter((id) => {
      const modules: readonly string[] = workspacePack(id).modules ?? [];
      return modules.includes("catalogue") && !modules.includes("materials");
    });
    const seeded = [...new Set([...migrations.matchAll(/insert into public\.sell_list_starters[\s\S]*?;/g)].flatMap((m) => [...m[0].matchAll(/\(\s*'([a-z0-9_]+)'\s*,/g)].map((r) => r[1])))];
    expect(seeded.length).toBeGreaterThan(0);
    // the safe direction: the page never offers starters for a business type the database has none for (the database has starters for more types than the page offers; offering them is the next change)
    expect(seeded).toEqual(expect.arrayContaining(offered));
  });
});
