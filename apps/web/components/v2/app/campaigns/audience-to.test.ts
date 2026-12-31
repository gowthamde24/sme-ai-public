import { describe, expect, it } from "vitest";

import { audienceTo, type ClassList } from "./audience-to";

const C1 = "bb000000-0000-4000-8000-000000000001";
const C11 = "bb000000-0000-4000-8000-000000000011";
const S11A = "bb100000-0000-4000-8000-00000000011a";
const CLASSES: ClassList = [{ id: C1, name: "Class 1", groups: [{ id: "bb100000-0000-4000-8000-00000000001a", label: "A" }] }, { id: C11, name: "Class 11", groups: [{ id: S11A, label: "A" }] }];

describe("who a saved message goes to, from its saved audience", () => {
  it("the whole school, a class, a section with its class: by id (Class 1 is never Class 11)", () => {
    expect(audienceTo({ scope: "all", date: "2027-01-05" }, CLASSES)).toEqual({ kind: "all" });
    expect(audienceTo({ scope: "programme", programme_id: C1, date: "2027-01-05" }, CLASSES)).toEqual({ kind: "class", name: "Class 1", programmeId: C1 });
    expect(audienceTo({ scope: "programme", programme_id: C11, date: "2027-01-05" }, CLASSES)).toEqual({ kind: "class", name: "Class 11", programmeId: C11 });
    expect(audienceTo({ scope: "group", group_id: S11A, date: "2027-01-05" }, CLASSES)).toEqual({ kind: "class", name: "Class 11 A", programmeId: C11, groupId: S11A });
  });
  it("a renamed class shows its name NOW (the id is what was saved)", () => {
    expect(audienceTo({ scope: "programme", programme_id: C1 }, [{ id: C1, name: "Grade One", groups: [] }])).toEqual({ kind: "class", name: "Grade One", programmeId: C1 });
  });
  it("a deleted class or section, nothing saved, an unknown scope or odd values: unknown (never the whole school)", () => {
    expect(audienceTo({ scope: "programme", programme_id: C1 }, [])).toEqual({ kind: "unknown" });
    expect(audienceTo({ scope: "group", group_id: S11A }, [{ id: C11, name: "Class 11", groups: [] }])).toEqual({ kind: "unknown" });
    expect(audienceTo(null, CLASSES)).toEqual({ kind: "unknown" });
    expect(audienceTo(undefined, CLASSES)).toEqual({ kind: "unknown" });
    expect(audienceTo({}, CLASSES)).toEqual({ kind: "unknown" });
    expect(audienceTo({ scope: "everyone" }, CLASSES)).toEqual({ kind: "unknown" });
    expect(audienceTo({ scope: "programme" }, CLASSES)).toEqual({ kind: "unknown" });
    expect(audienceTo({ scope: "group", group_id: 7 }, CLASSES)).toEqual({ kind: "unknown" });
  });
  it("a fee reminder's ledger filter (other keys) is not a class: it reads as unknown here, the caller handles fees on their own", () => {
    expect(audienceTo({ due_from: "2027-01-01", due_to: "2028-01-01", party: "student" }, CLASSES)).toEqual({ kind: "unknown" });
  });
});
