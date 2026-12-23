import { mutedText } from "./ui";

/** "2 could not be shown here": a list left out rows it could not read (lib/api/shape.ts `readRows`, `skippedRows`). Nothing at all when every row was read. `text` is the word `rows.left_out`, already filled. */
export function RowsLeftOut({ n, text }: { n: number; text: string }) {
  return n > 0 ? (
    <p role="note" data-part="rows-left-out" className={mutedText}>
      {text}
    </p>
  ) : null;
}
