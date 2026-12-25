import { beforeEach, describe, expect, it, vi } from "vitest";

const request = vi.hoisted(() => vi.fn());
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: (...a: unknown[]) => request(...a) }));

import { putColumns } from "./lists";

const LIST = { id: "11111111-1111-4111-8111-111111111111", name: "Flats", kind: "products", is_main: false, row_count: 0, columns: [{ key: "notes", label: "Notes", type: "text" }] };
beforeEach(() => request.mockReset());

describe("saving the columns sends assistant_may_tell only for a switch the owner touched", () => {
  it("true or false when touched; absent when not (the stored value is kept)", async () => {
    request.mockResolvedValue(LIST);
    await putColumns("tok", "55555555-5555-4555-8555-555555555555", LIST.id, [{ key: "notes", label: "Notes", type: "text", assistantMayTell: true }, { key: "bhk", label: "BHK", type: "number" }, { key: "area", label: "Area", type: "number", assistantMayTell: false }], false);
    const body = JSON.parse(String((request.mock.calls[0][2] as { body: string }).body)) as { columns: Record<string, unknown>[] };
    expect(body.columns[0]).toMatchObject({ key: "notes", assistant_may_tell: true });
    expect(body.columns[1]).not.toHaveProperty("assistant_may_tell");
    expect(body.columns[2]).toMatchObject({ key: "area", assistant_may_tell: false });
  });
});
