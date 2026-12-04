import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ list: vi.fn() }));
vi.mock("@/lib/api/employees", () => ({ getEmployees: (...a: unknown[]) => h.list(...a) }));

import { ApiAuthError } from "@/lib/api/client";

import { readAssignable } from "./assign";

const emp = (id: string, name: string, over: Record<string, unknown> = {}) => ({ id, name, roleTitle: null, status: "on", isDefault: false, ...over });
beforeEach(() => {
  vi.stubEnv("EMPLOYEES", "1");
  h.list.mockReset();
});

describe("Who does it: the AI employees that can be chosen", () => {
  it("only employees that are ON and are not the main assistant; the title comes along", async () => {
    h.list.mockResolvedValue({ employees: [emp("d", "Vijaya", { isDefault: true }), emp("a", "Anu", { roleTitle: "Collections" }), emp("b", "Bala", { status: "paused" }), emp("c", "Chitra", { status: "draft" })] });
    expect(await readAssignable("t", "w")).toEqual([{ id: "a", name: "Anu", roleTitle: "Collections" }]);
  });
  it("nothing to choose gives null (no picker): only the main assistant, or none that are on", async () => {
    h.list.mockResolvedValue({ employees: [emp("d", "Vijaya", { isDefault: true })] });
    expect(await readAssignable("t", "w")).toBeNull();
    h.list.mockResolvedValue({ employees: [emp("d", "Vijaya", { isDefault: true }), emp("b", "Bala", { status: "paused" })] });
    expect(await readAssignable("t", "w")).toBeNull();
  });
  it("the flag off never asks the API; a failed read or a lost session is no picker, never a failed page", async () => {
    vi.stubEnv("EMPLOYEES", "");
    expect(await readAssignable("t", "w")).toBeNull();
    expect(h.list).not.toHaveBeenCalled();
    vi.stubEnv("EMPLOYEES", "1");
    h.list.mockRejectedValueOnce(new Error("boom"));
    expect(await readAssignable("t", "w")).toBeNull();
    h.list.mockRejectedValueOnce(new ApiAuthError("x"));
    expect(await readAssignable("t", "w")).toBeNull();
  });
});
