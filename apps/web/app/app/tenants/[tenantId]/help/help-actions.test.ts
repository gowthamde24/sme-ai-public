import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/lib/api/client";

vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok" }) }));
const createHelp = vi.fn();
const writeHelp = vi.fn();
vi.mock("@/lib/api/help-tickets", async (orig) => ({ ...(await orig<typeof import("@/lib/api/help-tickets")>()), createHelp: (...a: unknown[]) => createHelp(...a), writeHelp: (...a: unknown[]) => writeHelp(...a) }));

import { newHelpAction, writeHelpAction } from "./help-actions";

const TEN = "22222222-2222-4222-8222-222222222222";
const TIX = "33333333-3333-4333-8333-333333333333";
afterEach(() => {
  vi.unstubAllEnvs();
  vi.clearAllMocks();
});

describe("Get help actions (docs/contracts/help-tickets.md)", () => {
  it("off unless HELP_SCREENS=1; checks the topic and the words before calling the API", async () => {
    expect(await newHelpAction(TEN, "calls", "Hello")).toEqual({ ok: false, error: "unavailable" });
    vi.stubEnv("HELP_SCREENS", "1");
    expect(await newHelpAction(TEN, "sales", "Hello")).toEqual({ ok: false, error: "invalid" });
    expect(await newHelpAction(TEN, "calls", "   ")).toEqual({ ok: false, error: "invalid" });
    expect(await newHelpAction(TEN, "calls", "x".repeat(1001))).toEqual({ ok: false, error: "invalid" });
    expect(createHelp).not.toHaveBeenCalled();
    createHelp.mockResolvedValue({ id: TIX });
    expect(await newHelpAction(TEN, "calls", "  Calls are not coming\r\nsince morning  ")).toEqual({ ok: true, id: TIX });
    expect(createHelp).toHaveBeenCalledWith("tok", TEN, "calls", "Calls are not coming\nsince morning");
  });
  it("turns the API's answers into one plain word each", async () => {
    vi.stubEnv("HELP_SCREENS", "1");
    const cases: [ApiRequestError, string][] = [
      [new ApiRequestError(403, "forbidden", "x"), "forbidden"],
      [new ApiRequestError(404, "not_found", "x"), "unavailable"],
      [new ApiRequestError(503, "support_requests_unavailable", "x"), "unavailable"],
      [new ApiRequestError(409, "help_closed", "x"), "closed"],
      [new ApiRequestError(409, "too_many_open", "x"), "too_many"],
      [new ApiRequestError(422, "sensitive_field_refused", "x"), "sensitive"],
      [new ApiRequestError(429, "rate_limited", "x"), "rate_limited"],
    ];
    for (const [err, word] of cases) {
      writeHelp.mockRejectedValueOnce(err);
      expect(await writeHelpAction(TEN, TIX, "Again"), word).toEqual({ ok: false, error: word });
    }
    expect(await writeHelpAction(TEN, "not-a-uuid", "Again")).toEqual({ ok: false, error: "invalid" });
  });
});
