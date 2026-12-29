/**
 * The blanks of a message as a person sees them. In the database a blank is {{1}}, {{2}} or {{3}}; on the screen it is a readable word in square brackets, [Customer's name], inside an ordinary text box. An ordinary box is what
 * undo, paste, screen readers and Telugu, Hindi and Kannada keyboards already work with (they compose a letter in several steps, and a box made of coloured pieces breaks that). The colour is drawn behind the words.
 * Pure text functions; nothing here touches the page.
 */
export const BLANKS = [1, 2, 3] as const;
export type Blank = (typeof BLANKS)[number];
/** What each blank is called, in the language of the screen. */
export type BlankWords = Readonly<Record<Blank, string>>;
export type Piece = { text: string; blank: Blank | null };

const shown = (words: BlankWords, b: Blank): string => `[${words[b]}]`;
const stored = (b: Blank): string => `{{${b}}}`;

/** The message as stored -> as shown. Also used on pasted text, so {{1}} is never seen. */
export const toShown = (body: string, words: BlankWords): string => BLANKS.reduce((s, b) => s.replaceAll(stored(b), shown(words, b)), body);
/** The message as shown -> as stored. */
export const toStored = (text: string, words: BlankWords): string => BLANKS.reduce((s, b) => s.replaceAll(shown(words, b), stored(b)), text);

/** A stored message cut into its words and its blanks, in order. */
export const piecesOf = (body: string): Piece[] =>
  body
    .split(/(\{\{[123]\}\})/)
    .map((text, i): Piece => ({ text, blank: i % 2 ? (Number(text[2]) as Blank) : null }))
    .filter((p) => p.text !== "");
/** A stored message with values in its blanks. */
export const fillBlanks = (body: string, values: BlankWords): string => piecesOf(body).map((p) => (p.blank ? values[p.blank] : p.text)).join("");

export type Span = { from: number; to: number };
/** Where the blanks stand in the text as shown. */
export function spansOf(text: string, words: BlankWords): Span[] {
  let at = 0;
  return piecesOf(toStored(text, words)).flatMap((p) => {
    const from = at;
    at += p.blank ? shown(words, p.blank).length : p.text.length;
    return p.blank ? [{ from, to: at }] : [];
  });
}

/** What Backspace (or Delete) takes when it meets a blank: the whole blank. Null = an ordinary letter. */
export const wholeBlank = (text: string, caret: number, key: "Backspace" | "Delete", words: BlankWords): Span | null =>
  spansOf(text, words).find((s) => (key === "Backspace" ? s.from < caret && caret <= s.to : s.from <= caret && caret < s.to)) ?? null;

/** The caret never rests inside a blank: it goes on to the far side, the way it was moving. */
export function outsideBlank(text: string, caret: number, last: number, words: BlankWords): number {
  const s = spansOf(text, words).find((x) => x.from < caret && caret < x.to);
  if (!s) return caret;
  if (last <= s.from) return s.to;
  if (last >= s.to) return s.from;
  return caret - s.from < s.to - caret ? s.from : s.to;
}

/**
 * After an edit (typing, a phone keyboard's own delete, a cut): when it broke a blank, the rest of that blank goes too, so "[Customer's na" is never left behind. `caret` is where the caret stands after the edit.
 */
export function keepWhole(before: string, after: string, caret: number, words: BlankWords): { text: string; caret: number } {
  const tail = after.slice(caret);
  const known = before.endsWith(tail);
  let end = before.length - (known ? tail.length : 0);
  let newEnd = known ? caret : after.length;
  let start = 0;
  while (start < Math.min(end, newEnd) && before[start] === after[start]) start += 1;
  while (!known && end > start && newEnd > start && before[end - 1] === after[newEnd - 1]) {
    end -= 1;
    newEnd -= 1;
  }
  const typed = after.slice(start, newEnd);
  const broken = spansOf(before, words).filter((s) => (start === end ? s.from < start && start < s.to : s.from < end && start < s.to));
  const from = Math.min(start, ...broken.map((s) => s.from));
  const to = Math.max(end, ...broken.map((s) => s.to));
  if (from === start && to === end) return { text: after, caret };
  return { text: before.slice(0, from) + typed + before.slice(to), caret: from + typed.length };
}

/** A blank put in at the caret, with a space on each side where a word would touch it. */
export function blankAt(text: string, from: number, to: number, b: Blank, words: BlankWords): string {
  const left = from > 0 && !/[\s([]/.test(text[from - 1]) ? " " : "";
  const right = /[\p{L}\p{N}[]/u.test(text[to] ?? "") ? " " : "";
  return `${left}${shown(words, b)}${right}`;
}
