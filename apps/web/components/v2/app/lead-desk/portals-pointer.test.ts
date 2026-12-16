import { describe, expect, it } from "vitest";

import { MAIL_POINTER, messageFor } from "./PortalsList";

describe("the portal message's e-mail pointer (C1's #1538: 'Lead sources' became 'Connectors' in the API text)", () => {
  it("fills in the address for the new AND the old API wording, so the web and the API can be released in either order", () => {
    const addr = "leads-ab12@in.stack19.com";
    expect(messageFor(`Please send leads to ${MAIL_POINTER}.`, addr)).toBe(`Please send leads to ${addr}.`);
    expect(messageFor("Please send leads to (your lead e-mail address from the Lead sources page).", addr)).toBe(`Please send leads to ${addr}.`);
  });
  it("leaves the text alone when there is no address yet", () => {
    expect(messageFor(`Send to ${MAIL_POINTER}`, null)).toBe(`Send to ${MAIL_POINTER}`);
  });
});
