import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

/**
 * The production web has TWO settings files: `deploy/settings/production/web.env` (the declared settings the drift guard compares the live service with) and `deploy/production-web-flags.env` (the flags the deploy script really puts on a new revision,
 * `--update-env-vars`). They were allowed to differ, and on 28 Dec 2026 AUTO_REPLY_SCREENS was declared but never deployed: the 0 % revision came up without it. They must now say the same, flag for flag and value for value, in both directions.
 * Not flags and so not compared: the scale annotations (`@minScale`, `@maxScale`) and the secret reference (SIGNUP_MAIL_KEY comes from Secret Manager, not from a flag).
 */
const ROOT = join(__dirname, "../../../..");
const NOT_FLAGS = (k: string) => k.startsWith("@") || k === "SIGNUP_MAIL_KEY";
const read = (file: string): Record<string, string> => {
  const out: Record<string, string> = {};
  for (const raw of readFileSync(join(ROOT, file), "utf8").split("\n")) {
    const l = raw.trim();
    if (!l || l.startsWith("#")) continue;
    const i = l.indexOf("=");
    out[l.slice(0, i)] = l.slice(i + 1);
  }
  return out;
};
const declared = read("deploy/settings/production/web.env");
const deployed = read("deploy/production-web-flags.env");

describe("the two production web settings files", () => {
  it("every declared flag is in the deploy file with the same value", () => {
    const wrong = Object.keys(declared).filter((k) => !NOT_FLAGS(k) && deployed[k] !== declared[k]);
    expect(wrong).toEqual([]);
  });
  it("every flag of the deploy file is declared with the same value", () => {
    const wrong = Object.keys(deployed).filter((k) => !NOT_FLAGS(k) && declared[k] !== deployed[k]);
    expect(wrong).toEqual([]);
  });
  it("PRICE_SAVE_SCREENS and CATEGORY_SCREENS (the price page and the categories) are in both: this branch is only ever merged with the owner's own typed line", () => {
    for (const k of ["PRICE_SAVE_SCREENS", "CATEGORY_SCREENS"]) {
      expect(declared[k], `${k} declared`).toBe("1");
      expect(deployed[k], `${k} deployed`).toBe("1");
    }
  });
  it("AUTO_REPLY_SCREENS is in both (the Automatic replies page is live)", () => {
    expect(declared.AUTO_REPLY_SCREENS).toBe("1");
    expect(deployed.AUTO_REPLY_SCREENS).toBe("1");
  });
});
