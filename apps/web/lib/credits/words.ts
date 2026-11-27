/**
 * An amount in words, Indian style ("Rupees Five Hundred Ninety only", "Rupees One Lakh Twenty Thousand and Fifty Paise Two only"), for the tax invoice. Invoices stay in English (they are a legal document). Whole paise in, text out. Pure.
 */
const ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"];
const TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"];
const below100 = (n: number): string => (n < 20 ? ONES[n] : `${TENS[Math.floor(n / 10)]}${n % 10 ? ` ${ONES[n % 10]}` : ""}`);
const below1000 = (n: number): string => [n >= 100 ? `${ONES[Math.floor(n / 100)]} Hundred` : "", n % 100 ? below100(n % 100) : ""].filter(Boolean).join(" ");
export function wholeInWords(n: number): string {
  if (n === 0) return "Zero";
  const crore = Math.floor(n / 10_000_000);
  const lakh = Math.floor((n % 10_000_000) / 100_000);
  const thousand = Math.floor((n % 100_000) / 1000);
  const rest = n % 1000;
  return [crore ? `${below1000(crore)} Crore` : "", lakh ? `${below100(lakh)} Lakh` : "", thousand ? `${below100(thousand)} Thousand` : "", rest ? below1000(rest) : ""].filter(Boolean).join(" ");
}
export function rupeesInWords(paise: number): string {
  if (!Number.isSafeInteger(paise) || paise < 0) return "";
  const rupees = Math.floor(paise / 100);
  const p = paise % 100;
  return `Rupees ${wholeInWords(rupees)}${p ? ` and ${wholeInWords(p)} Paise` : ""} only`;
}
