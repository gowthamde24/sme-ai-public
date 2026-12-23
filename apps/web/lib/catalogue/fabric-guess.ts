import type { Fabric } from "@/lib/api/catalogue";

import hints from "./fabric-hints.json";

const DATA = hints as unknown as Record<string, readonly string[]>;
/** One phrase as whole words: "kanchi" is not in "kanchipuram", and "కంచి" is not in "కంచిపట్టు" (each spelling has its own line in the data). */
const whole = (phrase: string): RegExp => new RegExp(`(?<![\\p{L}\\p{M}\\p{N}])${phrase.replace(/ /g, "\\s+")}(?![\\p{L}\\p{M}\\p{N}])`, "gu");
/** Longer phrases first: "cotton silk" is read, and taken away, before "cotton" and "silk" are looked for. */
const PHRASES = Object.entries(DATA)
  .filter(([k]) => !k.startsWith("_"))
  .flatMap(([fabric, list]) => list.map((w) => ({ fabric: fabric as Fabric, size: w.length, re: whole(w) })))
  .sort((a, b) => b.size - a.size);
const ALIEN = DATA._not_these.map(whole);
const SILK = DATA._silk_words.map(whole);
const has = (re: RegExp, text: string): boolean => text.search(re) >= 0;

/**
 * The fabric a saree's name says ("TEST Mysore silk" -> Mysore silk), or null when it says none, or more than one ("Kanchi cotton", "Poly cotton"): the assistant tells the fabric to customers, so a doubtful name is not known. The words are data (fabric-hints.json).
 * The forms show it and use it only until the owner picks a fabric.
 */
export function guessFabric(name: string): Fabric | null {
  let rest = name.normalize("NFC").toLowerCase();
  const said = new Set<Fabric>();
  for (const p of PHRASES) {
    const next = rest.replace(p.re, " ");
    if (next !== rest) said.add(p.fabric);
    rest = next;
  }
  if (said.size !== 1 || ALIEN.some((re) => has(re, rest))) return null;
  const [fabric] = said;
  return fabric === "pure_cotton" && SILK.some((re) => has(re, rest)) ? null : fabric;
}
