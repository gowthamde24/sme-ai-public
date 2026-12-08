import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { beforeEach, describe, expect, it, vi } from "vitest";

const apiRequest = vi.fn();
vi.mock("./client", async (importOriginal) => ({ ...(await importOriginal<typeof import("./client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { FACT_PAGE, listFacts } from "./knowledge";

const T = "11111111-1111-4111-8111-111111111111";
const ROUTES = readFileSync(resolve(__dirname, "../../../../services/ai-api/app/knowledge/routes.py"), "utf8");

describe("reading the saved facts", () => {
  beforeEach(() => apiRequest.mockReset());

  it("never asks for more than the API allows (it answers 422 and nothing is read)", () => {
    const most = Number(/def list_facts\([\s\S]*?limit: Annotated\[int, Query\(ge=1, le=(\d+)\)\]/.exec(ROUTES)?.[1]);
    expect(FACT_PAGE).toBeLessThanOrEqual(most);
  });

  it("reads one page when there is no more", async () => {
    apiRequest.mockResolvedValue({ facts: [], next_cursor: null });
    await listFacts("tok", T, "approved");
    expect(apiRequest).toHaveBeenCalledTimes(1);
    expect(apiRequest.mock.calls[0][0]).toBe(`/v1/tenants/${T}/knowledge/facts?limit=100&status=approved`);
  });

  it("follows the page marker once, and stops at two pages", async () => {
    apiRequest.mockResolvedValue({ facts: [], next_cursor: "a+b" });
    await listFacts("tok", T);
    expect(apiRequest).toHaveBeenCalledTimes(2);
    expect(apiRequest.mock.calls[1][0]).toBe(`/v1/tenants/${T}/knowledge/facts?limit=100&cursor=a%2Bb`);
  });
});
