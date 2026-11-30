import { beforeEach, describe, expect, it, vi } from "vitest";

const apiRequest = vi.fn();
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", accessToken: "tok" }), hasAuthenticator: async () => false }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { ApiRequestError } from "@/lib/api/client";
import { TENANT } from "@/lib/api/orders-fixtures";

import { createTemplateAction } from "./actions";

const ID = "99999999-9999-4999-8999-999999999999";
const INPUT = { id: ID, name: "order_ready", language: "en" as const, category: "utility" as const, body: "  Hello, {{1}}. Thank you for your order.  " };

beforeEach(() => vi.clearAllMocks());

describe("saving a new template", () => {
  it("is ONE PUT of the template as a draft: the five fields the API takes, nothing else", async () => {
    apiRequest.mockResolvedValue({ template: { id: ID, name: "order_ready", language: "en", purpose: "info", status: "draft", body: INPUT.body.trim() } });
    const out = await createTemplateAction(TENANT, INPUT);
    expect(out.ok).toBe(true);
    expect(apiRequest).toHaveBeenCalledTimes(1);
    const [path, token, init] = apiRequest.mock.calls[0] as [string, string, { method: string; body: string }];
    expect([path, token, init.method]).toEqual([`/v1/tenants/${TENANT}/whatsapp/templates/${ID}`, "tok", "PUT"]);
    expect(JSON.parse(init.body)).toEqual({ name: "order_ready", language: "en", category: "utility", purpose: "info", body: "Hello, {{1}}. Thank you for your order." });
  });
  it("says a used name and a template already with WhatsApp in plain words", async () => {
    apiRequest.mockRejectedValueOnce(new ApiRequestError(409, "conflict", "The request conflicts with an existing record."));
    expect(await createTemplateAction(TENANT, INPUT)).toMatchObject({ ok: false, code: "name_used", error: expect.stringContaining("Choose another name") });
    apiRequest.mockRejectedValueOnce(new ApiRequestError(409, "whatsapp_template_state", "x"));
    expect(await createTemplateAction(TENANT, INPUT)).toMatchObject({ ok: false, code: "template_state", error: expect.stringContaining("already with WhatsApp") });
  });
  it("sends nothing that breaks the rules", async () => {
    for (const bad of [{ name: "Order Ready" }, { body: "{{1}} is ready for you today." }, { category: "authentication" }, { language: "fr" }, { id: "nope" }]) {
      expect((await createTemplateAction(TENANT, { ...INPUT, ...bad } as typeof INPUT)).ok, JSON.stringify(bad)).toBe(false);
    }
    expect(apiRequest).not.toHaveBeenCalled();
  });
});
