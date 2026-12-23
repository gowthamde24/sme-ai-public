/** The nine selling units of a price list and a quote: the API's list (services/ai-api/app/units.py) and the database's (packs.units). `sale-units.test.ts` keeps the two sides equal. No imports. */
export const SALE_UNITS = ["piece", "set", "sq_ft", "sq_m", "box", "bag", "tonne", "cft", "truckload"] as const;
export type SaleUnit = (typeof SALE_UNITS)[number];

const PLURAL: Partial<Record<string, string>> = { sq_ft: "sq ft", sq_m: "sq m", cft: "cft", box: "boxes" };
/** "sq ft", "bag": the unit as a person reads it, for "per bag". */
export const unitText = (unit: string): string => unit.replaceAll("_", " ");
/** "3 bags", "1 box", "250 sq ft". */
export const countText = (qty: number, unit: string): string => `${qty} ${qty === 1 ? unitText(unit) : (PLURAL[unit] ?? `${unitText(unit)}s`)}`;
