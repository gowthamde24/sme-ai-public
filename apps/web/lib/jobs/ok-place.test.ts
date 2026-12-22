import fs from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { okPlace } from "./ok-place";

const B = "/app/tenants/t";
const ID = "44444444-4444-4444-8444-444444444444";
describe("where the Owner's OK of a new team member is given (C1, 21 Dec 2026: a rule and a search are not in Needs you)", () => {
  const all = [
    okPlace(B, { id: ID, kind: "offer" }, null),
    okPlace(B, { id: ID, kind: "task" }, null),
    okPlace(B, { id: ID, kind: "batch" }, null),
    okPlace(B, { id: ID, kind: "search" }, "researcher"),
    okPlace(B, { id: ID, kind: "rule" }, "speed_to_lead"),
    okPlace(B, { id: ID, kind: "rule" }, "followups"),
    okPlace(B, { id: ID, kind: "rule" }, "store_visits"),
    okPlace(B, { id: ID, kind: "rule" }, null),
  ];
  it("each kind has its own place; a rule of an unknown kind opens the team member itself", () =>
    expect(all).toEqual([`${B}/campaigns/${ID}?tab=approve`, `${B}/tasks/${ID}`, `${B}/outreach/batches/${ID}`, `${B}/retailers?search=${ID}#finder-box`, `${B}/outreach/rules?all=1&add=1#new-rule`, `${B}/followups/policy?ok=1`, `${B}/visits?view=hours&ok=1`, `${B}/jobs/${ID}`]));
  it("every place is a page that exists", () => {
    const root = path.join(import.meta.dirname, "../../app/app/tenants/[tenantId]");
    const dirs: Record<string, string> = { campaigns: "campaigns/[campaignId]", tasks: "tasks/[taskId]", batches: "outreach/batches/[batchId]", jobs: "jobs/[jobId]" };
    for (const href of all) {
      const p = href.slice(B.length + 1).split(/[?#]/)[0];
      const parts = p.split("/");
      const dir = parts.at(-1) === ID ? dirs[parts.at(-2)!] : p;
      expect(fs.existsSync(path.join(root, dir, "page.tsx")), href).toBe(true);
    }
  });
});
