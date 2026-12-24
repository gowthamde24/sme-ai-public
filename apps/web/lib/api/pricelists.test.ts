import { afterEach, describe, expect, it, vi } from "vitest";

import { SALE_UNITS } from "../sale-units";
import { ApiContractError } from "./client";
import { API_CODES, FILE_TOO_BIG, MAX_FILE_BYTES, COLUMNS, COLUMN_LABELS, ISSUE_CODES, ISSUE_TEXT, PARSER_CODES, commitPriceList, issueText, parseCommitted, parsePreview, previewPriceList } from "./pricelists";
import { BAD_JSON, COMMITTED_JSON, ITEM_JSON, PREVIEW_JSON, TENANT, VERSION } from "./pricelists-fixtures";

const apiRequest = vi.fn();
vi.mock("./client", async (importOriginal) => ({ ...(await importOriginal<typeof import("./client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

afterEach(() => vi.clearAllMocks());

describe("the file limit", () => {
  it("is 900,000 bytes and the sentence says so", () => {
    expect(MAX_FILE_BYTES).toBe(900_000);
    expect(FILE_TOO_BIG).toBe("The file is too big: at most 900,000 bytes (about 900 KB).");
  });
});

describe("the words", () => {
  it("every closed code has a plain sentence and every column a name", () => {
    expect(ISSUE_CODES).toHaveLength(PARSER_CODES.length + API_CODES.length);
    expect(PARSER_CODES).toHaveLength(19);
    for (const code of ISSUE_CODES) expect(ISSUE_TEXT[code].endsWith(".")).toBe(true);
    for (const column of COLUMNS) expect(COLUMN_LABELS[column]).toBeTruthy();
  });
  it("an issue says where and then what; row 0 is the file", () => {
    expect(issueText({ row: 3, column: "unit_price", code: "INVALID_MONEY" })).toBe("Row 3, unit price: This is not an amount in rupees (for example 4200 or 1,200.50).");
    expect(issueText({ row: 2, column: null, code: "ROW_WIDTH" })).toBe("Row 2: The row has a different number of cells than the header.");
    expect(issueText({ row: 0, column: null, code: "FILE_LIMIT" })).toMatch(/^The file: /);
  });
});

describe("parsing is strict", () => {
  it("accepts the API's bodies", () => {
    expect(parsePreview(PREVIEW_JSON).items).toHaveLength(2);
    expect(parsePreview(BAD_JSON).issues).toHaveLength(3);
    expect(parseCommitted(COMMITTED_JSON).version_no).toBe(2);
  });
  it.each([
    ["a code we do not know", { ...BAD_JSON, issues: [{ row: 1, column: "sku", code: "SOMETHING_NEW" }] }],
    ["a column we do not know", { ...BAD_JSON, issues: [{ row: 1, column: "secret", code: "INVALID_SKU" }] }],
    ["a negative row", { ...BAD_JSON, issues: [{ row: -1, column: null, code: "FILE_LIMIT" }] }],
    ["an item price that is a string", { ...PREVIEW_JSON, items: [{ ...ITEM_JSON, unit_price_paise: "420000" }] }],
    ["a fractional price", { ...PREVIEW_JSON, items: [{ ...ITEM_JSON, unit_price_paise: 1.5 }] }],
    ["a unit we do not know", { ...PREVIEW_JSON, items: [{ ...ITEM_JSON, sale_unit: "dozen" }] }],
    ["ok that is not a boolean", { ...PREVIEW_JSON, ok: "yes" }],
    ["a break without a quantity", { ...PREVIEW_JSON, items: [{ ...ITEM_JSON, breaks: [{ unit_price_paise: 1 }] }] }],
  ])("refuses %s", (_what, body) => expect(() => parsePreview(body)).toThrow(ApiContractError));
  it.each(SALE_UNITS)("reads a product sold by the %s with that unit", (unit) => expect(parsePreview({ ...PREVIEW_JSON, items: [{ ...ITEM_JSON, sale_unit: unit }] }).items[0].sale_unit).toBe(unit));
  it("says in words that a price list cannot hold a product's unit", () => {
    const read = parsePreview({ ...BAD_JSON, issues: [{ row: 2, column: null, code: "UNIT_NOT_SUPPORTED" }] });
    expect(issueText(read.issues[0])).toMatch(/^Row 2: A price list cannot hold the unit/);
    expect(issueText(read.issues[0])).toMatch(/Take this row out of the file and load the rest, and write to us/); // no screen changes a product's unit
  });
  it("refuses a malformed commit answer", () => {
    expect(() => parseCommitted({ ...COMMITTED_JSON, replayed: "no" })).toThrow(ApiContractError);
    expect(() => parseCommitted(null)).toThrow(ApiContractError);
  });
});

describe("requests", () => {
  it("a check sends the text and the date to the tenant's own path with the caller's token", async () => {
    apiRequest.mockResolvedValue(PREVIEW_JSON);
    await previewPriceList("tok", TENANT, { csv: "sku,name\n", effectiveFrom: "2026-10-06" });
    const [path, token, init] = apiRequest.mock.calls[0] as [string, string, RequestInit];
    expect(path).toBe(`/v1/tenants/${TENANT}/price-lists/import/preview`);
    expect(token).toBe("tok");
    expect(JSON.parse(String(init.body))).toEqual({ csv: "sku,name\n", effective_from: "2026-10-06" });
  });
  it("a save carries the version id, the text and the date, and nothing else", async () => {
    apiRequest.mockResolvedValue(COMMITTED_JSON);
    await commitPriceList("tok", TENANT, { id: VERSION, csv: "x", effectiveFrom: "2026-10-06" });
    const [path, , init] = apiRequest.mock.calls[0] as [string, string, RequestInit];
    expect(path).toBe(`/v1/tenants/${TENANT}/price-lists/import`);
    expect(JSON.parse(String(init.body))).toEqual({ id: VERSION, csv: "x", effective_from: "2026-10-06" });
  });
  it("a malformed id never reaches a path", async () => {
    await expect(previewPriceList("tok", "../x", { csv: "x", effectiveFrom: "2026-10-06" })).rejects.toThrow(ApiContractError);
    await expect(commitPriceList("tok", TENANT, { id: "nope", csv: "x", effectiveFrom: "2026-10-06" })).rejects.toThrow(ApiContractError);
    expect(apiRequest).not.toHaveBeenCalled();
  });
});

describe("what is loaded now (GET /price-lists/current)", () => {
  const ROW = { sku: "SAREE-001", name: "Maroon Kanchi pattu", sale_unit: "piece", unit_price_paise: 3850000, minimum_order_quantity: 1, tax_bps: 500 };
  const VERSION = { version_id: "11111111-1111-4111-8111-111111111111", version_no: 2, effective_from: "2026-11-13", item_count: 7, created_at: "2026-11-12T10:00:00Z" };
  it("reads the version in force with its sample, and a later one", async () => {
    const { parseLoadedPriceList } = await import("./pricelists");
    expect(parseLoadedPriceList({ current: { ...VERSION, sample: [ROW] }, upcoming: { ...VERSION, version_no: 3, effective_from: "2026-12-01" } })).toEqual({
      current: { version_no: 2, effective_from: "2026-11-13", item_count: 7, sample: [ROW] },
      upcoming: { version_no: 3, effective_from: "2026-12-01", item_count: 7 },
    });
    expect(parseLoadedPriceList({ current: null, upcoming: null })).toEqual({ current: null, upcoming: null });
  });
  it("keeps at most 5 sample rows, and refuses a body that is not the contract", async () => {
    const { parseLoadedPriceList } = await import("./pricelists");
    expect(parseLoadedPriceList({ current: { ...VERSION, sample: Array.from({ length: 9 }, () => ROW) }, upcoming: null }).current?.sample).toHaveLength(5);
    expect(() => parseLoadedPriceList({ current: { ...VERSION, effective_from: "13/11/2026", sample: [] }, upcoming: null })).toThrow(ApiContractError);
    expect(() => parseLoadedPriceList({ current: { ...VERSION, sample: [{ ...ROW, unit_price_paise: "38500" }] }, upcoming: null })).toThrow(ApiContractError);
    expect(() => parseLoadedPriceList({ current: undefined, upcoming: null })).toThrow(ApiContractError);
    expect(() => parseLoadedPriceList("nope")).toThrow(ApiContractError);
  });
});
