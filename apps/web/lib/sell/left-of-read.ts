import { asciiDigits } from "./digits";
import { formOf } from "./forms";
import type { SellEntry } from "./types";

/** (Its own small file: the page loads it, the word lists of ./say.ts stay on the server.) What of the owner's words the assistant's reading left out (services, courses ...): a part with a number that is in no draft, and with no word of any draft ("beard trim 100"). `named` = the parts the reading itself says it left out: they always count, a range beside a read item too ("Cement 380 to 400"). Each line is a part of its own. */
export const leftOfRead = (raw: string, entries: readonly SellEntry[], named: readonly string[] = []): string => leftParts(raw, entries, named).join(", ");

/** The same, part by part: one a line, they go back into the box for the owner to correct. */
export function leftParts(typed: string, entries: readonly SellEntry[], named: readonly string[] = []): string[] {
  // as the reading does: one spelling of every letter (ड़), and the number of a line in a list ("1. Haircut 200") is nothing that was left out
  const plain = (x: string) => x.normalize("NFC").replace(/^[^\S\n]*\(?\d{1,2}(?:[.)]\s*(?=\p{L})|(?:\.[^\S\n]+|\)[^\S\n]*)(?=\d))/gmu, ""); // "1. 2 BHK flat" too, not "1.5 kg"
  const raw = plain(typed);
  // (the reading may have opened a space at a comma: "Cement,OPC 380 to 400" is named "Cement, OPC 380 to 400")
  const as = (part: string) => new RegExp(part.split(/[\s,]+/).filter(Boolean).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("[\\s,]+"));
  const said = named.reduce((rest, part) => rest.replace(as(plain(part)), "\n"), raw);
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
  const others = said
    .split(/[;|।\n]|,(?!\d)|(?<!\d),|\.(?!\d)|\s(?:and|और|మరియు|ಮತ್ತು)\s/i)
    .map((x) => x.replace(/\s+/g, " ").trim())
    .filter((x) => {
      const n = asciiDigits(x).match(/\d[\d,]*(?:\.\d+)?/g) ?? [];
      return n.length > 0 && /\p{L}/u.test(x) && !n.some((k) => numbers.has(Number(k.replace(/,/g, "")))) && !wordsIn(x).some((w) => words.has(w));
    });
  return [...named, ...others];
}
