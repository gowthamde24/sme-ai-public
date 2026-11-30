import { describe, expect, it } from "vitest";

import { contactBody, readTalk } from "./demo";

const versions = { terms: "2026-11-30", privacy: "2026-11-30" };
const raw = (over: Record<string, unknown>) => ({ name: "Asha", contact: "98480 12345", consent: true, type: "other", time: "morning", what: "", lang: "en", ...over });
const body = (over: Record<string, unknown>) => {
  const read = readTalk(raw(over));
  if (!read.ok) throw new Error(read.error);
  return contactBody(read.value, versions);
};

describe("Talk to us: the agreement to a phone call (C1's contact-form contract, `call_ok`)", () => {
  it("is sent only when the box was ticked AND there is a phone number; otherwise the field is left out (false is the API's default)", () => {
    expect(body({ callOk: true })).toMatchObject({ call_ok: true, consent: true });
    for (const over of [{}, { callOk: false }, { callOk: "yes" }, { callOk: true, contact: "asha@example.test" }]) expect(body(over)).not.toHaveProperty("call_ok");
  });
});
