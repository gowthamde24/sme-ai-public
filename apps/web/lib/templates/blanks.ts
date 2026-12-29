/** The three blanks of a message, and a stored message cut at them: all that a list of messages needs (what the text box needs is in message-blanks.ts, loaded with the form). */
export const BLANKS = [1, 2, 3] as const;
export type Blank = (typeof BLANKS)[number];
/** What each blank is called, in the language of the screen. */
export type BlankWords = Readonly<Record<Blank, string>>;
export type Piece = { text: string; blank: Blank | null };

/** A stored message cut into its words and its blanks, in order. */
export const piecesOf = (body: string): Piece[] =>
  body
    .split(/(\{\{[123]\}\})/)
    .map((text, i): Piece => ({ text, blank: i % 2 ? (Number(text[2]) as Blank) : null }))
    .filter((p) => p.text !== "");
