/**
 * A sample message of a job template whose `{item}` was filled with nothing (the API fills `{item}` with an empty text when the business has no sample item yet: "You asked about  at Lakshmi Silks").
 * RENDERING ONLY (app audit 22 Dec, item 3): the part that was about the item is dropped, so the sentence still reads ("You asked at Lakshmi Silks"). An empty fill leaves two spaces in a row (or a space before a full stop), and only a text that has them is touched;
 * any other text comes back as it is. C1 fixes the source sentences; this keeps the screen honest meanwhile.
 */
const EN_MID = /\b(?:about|for|of|to see|see)\s{2,}(?=(?:at|with|from|to|in)\b)/gi;
const EN_END = /\s+\b(?:about|for|of|to see|see)\s+(?=[.?!,:;])/gi;
const TE = /\s{2,}(?:గురించి|కోసం)(?=\s)/g;

export function dropEmptyItem(text: string): string {
  if (!/ {2,}| [.?!,:;]/.test(text)) return text;
  return text
    .replace(EN_MID, "")
    .replace(EN_END, "")
    .replace(TE, "")
    .replace(/ {2,}/g, " ")
    .replace(/ ([.?!,:;])/g, "$1");
}
