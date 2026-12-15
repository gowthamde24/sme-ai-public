import { describe, expect, it } from "vitest";

import { DOOR_VERSION, answerOfRefusal, doorAnswer, doorView, parseDoor } from "./door";

const base = { open: false, available: true, statements_version: DOOR_VERSION, accepted_version: null, accepted_at: null, needs_special_review: false, can_accept: true };

describe("the real-data door (owner, 14 Dec 2026; C1's docs/contracts/real-data-door.md)", () => {
  it("reads the API's answer strictly", () => {
    expect(parseDoor(base)).toEqual({ open: false, available: true, statementsVersion: DOOR_VERSION, acceptedVersion: null, acceptedAt: null, needsSpecialReview: false, canAccept: true });
    for (const broken of [null, "open", { ...base, open: "true" }, { ...base, statements_version: 3 }, { ...base, can_accept: undefined }]) expect(parseDoor(broken)).toBeNull();
  });
  it("shows the ticks only to the Owner, only for the words this build carries; review, ask-the-Owner, or nothing otherwise", () => {
    const d = (x: object) => parseDoor({ ...base, ...x });
    expect(doorView(d({}), "owner")).toBe("ticks");
    expect(doorView(d({}), "admin")).toBe("ask_owner");
    expect(doorView(d({}), "sales")).toBe("ask_owner");
    expect(doorView(d({ needs_special_review: true }), "owner")).toBe("review");
    expect(doorView(d({ statements_version: "2027-01-01" }), "owner")).toBe("words_new");
    expect(doorView(d({ open: true }), "owner")).toBe("hidden");
    expect(doorView(d({ available: false }), "owner")).toBe("hidden");
    expect(doorView(null, "owner")).toBe("hidden");
  });
  it("turns refusals into our closed answers", () => {
    expect(answerOfRefusal(409, "door_words_changed")).toBe("words_changed");
    expect(answerOfRefusal(409, "door_review_required")).toBe("review");
    expect(answerOfRefusal(409, "door_unavailable")).toBe("unavailable");
    expect(answerOfRefusal(422, "validation_error")).toBe("need_all");
    expect(answerOfRefusal(403, "forbidden")).toBe("owner_only");
    expect(answerOfRefusal(500, undefined)).toBe("failed");
    expect(doorAnswer("done")).toBe("done");
    expect(doorAnswer("<x>")).toBeNull();
  });
});
