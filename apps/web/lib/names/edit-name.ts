/** The rules of a person's name typed by the shop ("Edit name", owner, 27 Dec 2026): any script, spaces tidied, at least one letter. The box and the server action use the same ones. */
export const NAME_MAX = 80;
export type NameProblem = "empty" | "long" | "letters";
export type EditNameError = NameProblem | "forbidden" | "gone" | "down";
export type EditNameResult = { ok: true } | { ok: false; error: EditNameError };

/** One line, single spaces, no invisible marks (the two joiners that Indian scripts are written with stay). */
export const tidyName = (raw: string): string =>
  raw
    .replace(/[\p{Cc}\p{Zl}\p{Zp}]/gu, " ")
    .replace(/(?![\u200c\u200d])\p{Cf}/gu, "")
    .replace(/\s+/g, " ")
    .trim();

export function nameProblem(tidy: string): NameProblem | null {
  if (tidy === "") return "empty";
  if ([...tidy].length > NAME_MAX) return "long";
  return /\p{L}/u.test(tidy) ? null : "letters";
}

const MADE_UP = /^(?:(?:caller|customer|number) ending\s+\d{3,4}|whatsapp(?: customer)?\s+[0-9a-f]{3,8}|(?:new )?enquiry(?:\s+[0-9a-f]{4,8})?|\+?[\d\s()-]{7,})$/i;
/** What the box starts with: the present name; nothing where the screen shows words we made up ("Caller ending 998"), so nobody has to delete them first. */
export const nameToEdit = (shown: string | null | undefined): string => {
  const name = tidyName(shown ?? "");
  return MADE_UP.test(name) ? "" : name;
};
