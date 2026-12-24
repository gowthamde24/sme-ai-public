import { beforeEach, describe, expect, it, vi } from "vitest";

import { appT } from "@/i18n/app";
import { ApiRequestError } from "@/lib/api/client";

const m = vi.hoisted(() => ({ preview: vi.fn(), role: "owner" }));
vi.mock("@/lib/screens/flag", async (orig) => ({ ...(await orig<typeof import("@/lib/screens/flag")>()), whatYouSellLists: () => true }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok" }) }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ role: m.role }) }));
vi.mock("@/lib/api/lists", async (orig) => ({ ...(await orig<typeof import("@/lib/api/lists")>()), previewListImport: m.preview }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));

import { previewListImportAction } from "./lists-actions";

const T = "22222222-2222-4222-8222-222222222222";
const LIST = "33333333-3333-4333-8333-333333333333";
const FILE = "5e110009-0000-4000-8000-0000000000aa";
const t = appT("en");

describe("a file for a list that cannot be read: the owner reads the real reason (services/ai-api/app/jobs/sell_read.py)", () => {
  beforeEach(() => {
    m.preview.mockReset();
    m.role = "owner";
  });
  it.each([
    ["a blurred photo or a broken file", 422, "file_unreadable", "unreadable", "jobs.sell.imp.err.unclear"],
    ["a Word file of the old kind", 422, "file_unreadable", "doc_format", "jobs.sell.imp.err.unclear"],
    ["a HEIC photo", 422, "file_unreadable", "heic", "jobs.sell.imp.err.heic"],
    ["a scanned school sheet", 422, "file_unreadable", "scanned_school", "jobs.sell.imp.err.scanned"],
    ["no reader for photos", 422, "file_unreadable", "no_reader", "jobs.sell.imp.err.no_read"],
    ["too big", 422, "file_unreadable", "too_big", "jobs.sell.file.size"],
    ["the day's reading limit", 429, "ai_limit", "run_limit_reached", "jobs.sell.imp.err.ai_limit"],
    ["the file is gone", 404, "file_gone", undefined, "jobs.sell.file.down"],
    ["reading files is off", 404, "not_found", undefined, "jobs.sell.imp.err.no_read"],
    ["a short pause (not the day's limit)", 429, "rate_limited", undefined, "wls.err.unavailable"],
    ["a refusal of the list itself", 409, "row_limit", "row_limit", "wls.err.row_limit"],
  ] as const)("%s", async (_what, status, code, reason, word) => {
    m.preview.mockRejectedValueOnce(new ApiRequestError(status, code, "the API's own English", reason));
    expect(await previewListImportAction(T, LIST, FILE)).toMatchObject({ ok: false, error: t(word) });
  });
  it("a good reading goes through; a Viewer is refused before anything is asked", async () => {
    m.preview.mockResolvedValue({ rows: [{ name: "Paint", cells: {} }], notes: [], unclear: false });
    expect(await previewListImportAction(T, LIST, FILE)).toEqual({ ok: true, data: { rows: [{ name: "Paint", cells: {} }], unclear: false } });
    m.role = "viewer";
    expect(await previewListImportAction(T, LIST, FILE)).toMatchObject({ ok: false, kind: "forbidden" });
    expect(m.preview).toHaveBeenCalledTimes(1);
  });
});
