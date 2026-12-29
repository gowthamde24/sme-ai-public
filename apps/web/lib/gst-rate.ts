/** The rate a person typed ("12.5", "18", "18 %") as basis points, or null when it is not a rate of 0 to 100 % with at most one decimal. Pure: used by the server and by the lazy price rows. */
export function rateToBps(text: string): number | null {
  const t = text.trim().replace(",", ".").replace(/%$/, "").trim();
  if (!/^\d{1,3}(\.\d)?$/.test(t)) return null;
  const n = Math.round(Number(t) * 100);
  return n >= 0 && n <= 10_000 && n % 10 === 0 ? n : null;
}
/** Basis points as the text of a rate ("1250" -> "12.5", "500" -> "5"). */
export function bpsToRate(bps: number): string {
  return String(bps / 100);
}
