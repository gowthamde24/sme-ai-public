import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import app from "@/i18n/strings/app.json";

/** Erase wording (planner, 29 Dec 2026): before the button for one contact the person is told plainly what is deleted and that the business can no longer message them. No sentence points to a "Hide from the list" button: there is none. */
describe("erasing one contact or one child", () => {
  const note = app["prv.erase_contact_note"].en;
  it("says what is deleted, that it cannot come back, and that the business can no longer message them", () => {
    expect(note).toContain("name, e-mail and phone are deleted and cannot come back");
    expect(note).toContain("your business can no longer message them");
    expect(note).not.toMatch(/hide from the list/i);
  });
  it("is drawn before the erase button, for a contact only", () => {
    const page = readFileSync(join(__dirname, "page.tsx"), "utf8");
    const at = page.indexOf('request.scope === "contact" ? <p className={mutedText} data-part="erase-contact-note">');
    expect(at).toBeGreaterThan(0);
    expect(at).toBeLessThan(page.indexOf("<ExecuteForm words={words}"));
  });
  it("the education text says the business can no longer message the parents, in the help and in the confirmation", () => {
    for (const k of ["edu.sd.erase.help", "edu.sd.erase.body"] as const) expect(app[k].en).toContain("Your business can no longer message the parents about this child.");
  });
});
