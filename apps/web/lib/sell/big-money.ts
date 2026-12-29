import { GROUPED } from "@/lib/grouped-commas";

/** The most the API keeps for a property or a rate: ₹100 crore. */
export const MAX_BIG_PAISE = 100 * 1_000_000_000;
/** "₹68 lakh", "1.2 crore", "6800000", "₹ 24,000" to paise, or null. At most ₹100 crore. */
export function parseBigMoney(text: string): number | null {
  const m = /^\s*(?:₹|rs\.?)?\s*([\d,]+(?:\.\d{1,2})?)\s*(lakhs?|lacs?|l|crores?|cr)?\s*(?:\/-)?\s*$/i.exec(text);
  if (!m || !GROUPED.test(m[1])) return null; // a comma only in a grouping place
  const n = Number(m[1].replace(/,/g, ""));
  if (!Number.isFinite(n) || n <= 0) return null;
  const unit = (m[2] ?? "").toLowerCase();
  const paise = Math.round(n * 100 * (unit.startsWith("cr") ? 10_000_000 : unit === "" ? 1 : 100_000));
  return paise >= 100 && paise <= MAX_BIG_PAISE ? paise : null;
}
