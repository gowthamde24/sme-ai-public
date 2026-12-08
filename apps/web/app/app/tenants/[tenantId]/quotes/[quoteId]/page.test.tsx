import { beforeEach, describe, expect, it, vi } from "vitest";

import { redirectMock, notFoundMock } from "@/test/helpers";

const TENANT = "11111111-1111-4111-8111-111111111111";
const QUOTE = "22222222-2222-4222-8222-222222222222";
const ENQUIRY = "33333333-3333-4333-8333-333333333333";

const fetchQuotes = vi.fn();
const fetchQuote = vi.fn();
const readPack = vi.fn();
vi.mock("next/navigation", () => ({ redirect: (to: string) => redirectMock(to), notFound: () => notFoundMock() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", accessToken: "t" }) }));
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ id: TENANT, name: "Shop", role: "owner" }) }));
vi.mock("@/lib/api/quotes", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/quotes")>()), fetchQuotes: (...a: unknown[]) => fetchQuotes(...a), fetchQuote: (...a: unknown[]) => fetchQuote(...a) }));
vi.mock("@/lib/api/today-summary", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/today-summary")>()), summaryEnquiry: async () => undefined }));
vi.mock("@/lib/packs/read", () => ({ readPackCached: () => readPack() }));

const open = async () => (await import("./page")).default({ params: Promise.resolve({ tenantId: TENANT, quoteId: QUOTE }), searchParams: Promise.resolve({}) });

describe("a quote's address for a business that sells no building materials", () => {
  beforeEach(() => {
    redirectMock.mockClear();
    notFoundMock.mockClear();
    fetchQuotes.mockReset();
    fetchQuote.mockReset();
    readPack.mockResolvedValue({ packId: "textiles", modules: ["leads", "quotes"] });
  });

  it("leads to the enquiry where that quote is decided, not to 'Not found'", async () => {
    fetchQuotes.mockResolvedValue([{ id: QUOTE, enquiry_id: ENQUIRY }]);
    await expect(open()).rejects.toThrow();
    expect(redirectMock).toHaveBeenCalledWith(`/app/tenants/${TENANT}/enquiries/${ENQUIRY}?quote=${QUOTE}`);
    expect(notFoundMock).not.toHaveBeenCalled();
  });

  it("finds an older quote by itself", async () => {
    fetchQuotes.mockResolvedValue([]);
    fetchQuote.mockResolvedValue({ id: QUOTE, enquiry_id: ENQUIRY });
    await expect(open()).rejects.toThrow();
    expect(redirectMock).toHaveBeenCalledWith(`/app/tenants/${TENANT}/enquiries/${ENQUIRY}?quote=${QUOTE}`);
  });

  it("opens the list of quotes when the quote cannot be placed", async () => {
    fetchQuotes.mockResolvedValue([]);
    fetchQuote.mockRejectedValue(new Error("gone"));
    await expect(open()).rejects.toThrow();
    expect(redirectMock).toHaveBeenCalledWith(`/app/tenants/${TENANT}/quotes`);
  });
});
