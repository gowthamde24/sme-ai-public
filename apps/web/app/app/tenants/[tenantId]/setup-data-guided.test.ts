import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

const h = vi.hoisted(() => ({ profile: vi.fn(), pack: vi.fn(), employees: vi.fn(), employeesMode: { v: "on" }, jobsMode: { v: "on" }, ctxMode: { v: "on" } }));
vi.mock("@/lib/api/visits", () => ({ getVisitSettings: async () => ({ weekly_hours: {}, closed_dates: [], slot_minutes: 30, max_parallel: 2, is_default: true }) }));
vi.mock("@/lib/api/catalogue", () => ({ listCatalogueItems: async () => ({ items: [], next_cursor: null }) }));
vi.mock("@/lib/api/outbox", () => ({ getOutboxSettings: async () => ({ platform_switch_on: true, auto_send_enabled: false, quiet_hours_start: 21, quiet_hours_end: 9 }) }));
vi.mock("@/lib/api/orders", () => ({ fetchMembers: async () => [] }));
vi.mock("@/lib/api/workspace", () => ({ getWorkspaceProfile: (...a: unknown[]) => h.profile(...a) }));
vi.mock("@/lib/api/employees", () => ({ getEmployees: (...a: unknown[]) => h.employees(...a) }));
vi.mock("@/lib/packs/read", () => ({ readPackCached: (...a: unknown[]) => h.pack(...a) }));
vi.mock("@/lib/context/server", () => ({ contextMode: () => h.ctxMode.v }));
vi.mock("@/lib/screens/flag", () => ({ employeeScreens: () => h.employeesMode.v, jobsScreens: () => h.jobsMode.v }));

import { readSetupFacts } from "./setup-data";

const T = "11111111-1111-4111-8111-111111111111";
const profile = { name: "Asha Salon", type: "salon_beauty", typeName: null, typeLabel: null, city: "Vijayawada", phone: null, addressLine: "12-4 Main Road", area: null, pincode: "520010", languages: ["te", "en"], logoUrl: null, nameUsedIn: [] };
const helper = { id: "22222222-2222-4222-8222-222222222222", isDefault: true, status: "on", neverSay: ["Talk about politics"] };

beforeEach(() => {
  h.profile.mockReset().mockResolvedValue(profile);
  h.pack.mockReset().mockResolvedValue({ packId: "salon_beauty", sellStyle: undefined, modules: [], source: "signup" });
  h.employees.mockReset().mockResolvedValue({ employees: [{ ...helper, id: "33333333-3333-4333-8333-333333333333", isDefault: false }, helper], limit: 3, channels: null });
  h.employeesMode.v = "on";
  h.jobsMode.v = "on";
  h.ctxMode.v = "on";
});

describe("readSetupFacts with the guided questions (guided setup v1)", () => {
  it("reads the profile, the style of the list, the assistant's never-say list and whether the notes test is on", async () => {
    const f = await readSetupFacts("tok", T, "Asha", { role: "owner", lang: "te" });
    expect(f.role).toBe("owner");
    expect(f.profile).toEqual({ name: "Asha Salon", town: "Vijayawada", languages: ["te", "en"], address: { line: "12-4 Main Road", area: "", pincode: "520010" } });
    expect(f.sell).toEqual({ style: "services", catalogue: false });
    expect(f.assistant).toEqual({ id: helper.id, neverSay: ["Talk about politics"] });
    expect(f.canAsk).toBe(true);
    expect(h.profile).toHaveBeenCalledWith("tok", T);
  });
  it("without the option nothing more is read (Today's four-step wizard)", async () => {
    const f = await readSetupFacts("tok", T, "Asha");
    expect("profile" in f).toBe(false);
    expect(h.profile).not.toHaveBeenCalled();
    expect(h.employees).not.toHaveBeenCalled();
  });
  it("a textile shop's catalogue is the saree step; a pack that cannot be read leaves the old saree step (sell undefined)", async () => {
    h.pack.mockResolvedValue({ packId: "textiles", modules: ["catalogue"], source: "legacy" });
    expect((await readSetupFacts("tok", T, "A", { role: "owner", lang: "en" })).sell).toEqual({ style: "products", catalogue: true });
    h.pack.mockResolvedValue(null);
    expect("sell" in (await readSetupFacts("tok", T, "A", { role: "owner", lang: "en" }))).toBe(false);
  });
  it("a read that fails leaves its question out; EMPLOYEES off reads no assistant; JOBS off leaves the services list out", async () => {
    h.profile.mockRejectedValue(new ApiRequestError(500, "x", "x"));
    h.employeesMode.v = "off";
    h.jobsMode.v = "off";
    h.ctxMode.v = "off";
    const f = await readSetupFacts("tok", T, "A", { role: "admin", lang: "en" });
    expect(f.profile).toBeNull();
    expect(f.assistant).toBeNull();
    expect(f.sell).toBeNull();
    expect(f.canAsk).toBe(false);
    expect(h.employees).not.toHaveBeenCalled();
  });
  it("a profile without languages sends the screen's language (the save needs one)", async () => {
    h.profile.mockResolvedValue({ ...profile, languages: [] });
    expect((await readSetupFacts("tok", T, "A", { role: "owner", lang: "kn" })).profile?.languages).toEqual(["kn"]);
  });
  it("a rejected session is passed on", async () => {
    h.profile.mockRejectedValue(new ApiAuthError("no"));
    await expect(readSetupFacts("tok", T, "A", { role: "owner", lang: "en" })).rejects.toBeInstanceOf(ApiAuthError);
  });
});
