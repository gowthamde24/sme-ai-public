import { beforeEach, describe, expect, it, vi } from "vitest";

const list = vi.fn();
vi.mock("@/lib/api/education", () => ({ listStudents: (...a: unknown[]) => list(...a) }));

import { mentionsChildName } from "@/components/v2/app/campaigns/info-rules";

import { STUDENT_MAX, STUDENT_PAGE, studentFirstNames } from "./child-names";

/** The API allows at most 100 students a page (education/routes.py): a bigger limit is a 422. This fake refuses it the same way. */
const students = (n: number, name = (i: number) => `Child${i} Kumar`) => Array.from({ length: n }, (_, i) => ({ display_name: name(i), contact_name: name(i) }));
function pages(total: number, name?: (i: number) => string) {
  const all = students(total, name);
  list.mockImplementation(async (...args: unknown[]) => {
    const o = (args[2] ?? {}) as { limit?: number; after?: string | null };
    if ((o.limit ?? 50) > 100) throw new Error("422 limit");
    const from = o.after ? Number(o.after) : 0;
    const items = all.slice(from, from + (o.limit ?? 50));
    return { items, next_cursor: from + items.length < all.length ? String(from + items.length) : null };
  });
}
beforeEach(() => list.mockReset());

describe("the first names of the students a message goes to, page by page", () => {
  it("asks for pages of 100 (the API's own limit) and follows the cursor to the last page, also for the whole school", async () => {
    pages(250, (i) => (i === 249 ? "Meena Rao" : `Child${i} Kumar`));
    const out = await studentFirstNames("tok", "t", {});
    expect(out.complete).toBe(true);
    expect(out.names).toHaveLength(250);
    expect(list.mock.calls.map((c) => (c[2] as { limit: number }).limit)).toEqual([100, 100, 100]);
    expect(mentionsChildName("Ask Meena please", out.names)).toBe(true); // (a name on the LAST page is found)
    expect(STUDENT_PAGE).toBe(100);
  });
  it("a class or section is asked by its id; only active students", async () => {
    pages(3);
    await studentFirstNames("tok", "t", { programmeId: "p1", groupId: "g1" });
    expect(list).toHaveBeenCalledWith("tok", "t", expect.objectContaining({ programmeId: "p1", groupId: "g1", status: "active", limit: 100 }));
  });
  it("a school bigger than the upper limit says the check was not complete; so does a page that cannot be read", async () => {
    pages(STUDENT_MAX + 500);
    const big = await studentFirstNames("tok", "t", {});
    expect(big.complete).toBe(false);
    expect(big.names).toHaveLength(STUDENT_MAX);
    list.mockReset();
    list.mockResolvedValueOnce({ items: students(100), next_cursor: "100" }).mockRejectedValueOnce(new Error("down"));
    const cut = await studentFirstNames("tok", "t", {});
    expect(cut).toMatchObject({ complete: false });
    expect(cut.names).toHaveLength(100);
  });
});

describe("a child's name is a whole word, in any script", () => {
  it("రవి is not రవివారం (every Sunday would warn); a name with a possessive or in a sentence is found; very short names are ignored", () => {
    expect(mentionsChildName("ఈ రోజు రవివారం సెలవు", ["రవి"])).toBe(false);
    expect(mentionsChildName("రవి ని పంపండి", ["రవి"])).toBe(true);
    expect(mentionsChildName("Ask Meena's mother", ["Meena"])).toBe(true);
    expect(mentionsChildName("Meenakshi hall", ["Meena"])).toBe(false);
    expect(mentionsChildName("Bring a colour pencil box", ["Ai"])).toBe(false);
    expect(mentionsChildName("राम आज नहीं आया", ["राम"])).toBe(true);
    expect(mentionsChildName("रामनवमी की छुट्टी", ["राम"])).toBe(false);
  });
});
