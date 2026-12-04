/**
 * Where the searched words are inside a line, so the screen can mark them (plain <mark>, no colour-only meaning). The API matches whole words and the START of a word, so a typed word is marked where it starts a word. Pure text work: the
 * result is split pieces the screen draws as text, never HTML.
 */
export type Piece = { text: string; hit: boolean };

const escape = (w: string): string => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

export function markWords(line: string, q: string): Piece[] {
  const words = [...new Set(q.trim().split(/\s+/).filter((w) => w.length > 0))].sort((a, b) => b.length - a.length);
  if (words.length === 0 || line === "") return [{ text: line, hit: false }];
  let rx: RegExp;
  try {
    // the start of a word: not after a letter, a mark or a digit (Telugu, Hindi and Kannada vowel signs are marks)
    rx = new RegExp(`(?<![\\p{L}\\p{M}\\p{N}])(?:${words.map(escape).join("|")})`, "giu");
  } catch {
    return [{ text: line, hit: false }];
  }
  const out: Piece[] = [];
  let last = 0;
  for (const m of line.matchAll(rx)) {
    if (m[0] === "") continue;
    if (m.index > last) out.push({ text: line.slice(last, m.index), hit: false });
    out.push({ text: m[0], hit: true });
    last = m.index + m[0].length;
  }
  if (last < line.length) out.push({ text: line.slice(last), hit: false });
  return out.length > 0 ? out : [{ text: line, hit: false }];
}
