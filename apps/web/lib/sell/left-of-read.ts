import { asciiDigits } from "./digits";
import { formOf } from "./forms";
import type { SellEntry } from "./types";

/** (Its own small file: the page loads it, the word lists of ./say.ts stay on the server.) What of the owner's words the assistant's reading left out (services, courses ...): a part with a number that is in no draft, and with no word of any draft ("beard trim 100"). */
export function leftOfRead(raw: string, entries: readonly SellEntry[]): string {
  const said = raw.replace(/\s+/g, " ").trim();
  const numbers = new Set<number>();
  const words = new Set<string>();
  const wordsIn = (x: string) => x.toLowerCase().match(/[\p{L}\p{M}]{3,}/gu) ?? [];
  const add = (x: string) => {
    for (const n of asciiDigits(x).match(/\d[\d,]*(?:\.\d+)?/g) ?? []) numbers.add(Number(n.replace(/,/g, "")));
    for (const w of wordsIn(x)) words.add(w);
  };
  for (const e of entries) {
    for (const v of Object.values(formOf(e))) for (const x of Array.isArray(v) ? v.flatMap((r) => (typeof r === "string" ? [r] : Object.values(r as object))) : [v]) if (typeof x === "string") add(x);
    const paise = e.style === "courses" ? [e.feePaise] : e.style === "pricelist" ? e.rates.map((r) => r.ratePaise) : [e.pricePaise];
    for (const p of paise) if (p !== null) for (const by of [100, 100_000, 10_000_000, 1_000_000_000]) numbers.add(p / by); // "2.5k", "68 lakh", "1.2 crore"
    if (e.style === "services" && e.minutes !== null) numbers.add(e.minutes / 60);
  }
  return said
    .split(/[;|।]|,(?!\d)|(?<!\d),|\.(?!\d)|\s(?:and|और|మరియు|ಮತ್ತು)\s/i)
    .map((x) => x.trim())
    .filter((x) => {
      const n = asciiDigits(x).match(/\d[\d,]*(?:\.\d+)?/g) ?? [];
      return n.length > 0 && !n.some((k) => numbers.has(Number(k.replace(/,/g, "")))) && !wordsIn(x).some((w) => words.has(w));
    })
    .join(", ");
}
