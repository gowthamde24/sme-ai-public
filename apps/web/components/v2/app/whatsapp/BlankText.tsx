import { piecesOf, type BlankWords } from "@/lib/templates/message-blanks";

import type { Say } from "../words";

/** What the three blanks are called on the screen. */
export const blankWords = (t: Say): BlankWords => ({ 1: t("wa.tpl.nf.blank.1"), 2: t("wa.tpl.nf.blank.2"), 3: t("wa.tpl.nf.blank.3") });

/** A stored message with its blanks as coloured words ("Customer's name"): nobody ever reads {{1}}. */
export function BlankText({ body, t }: { body: string; t: Say }) {
  const names = blankWords(t);
  return piecesOf(body).map((p, i) =>
    p.blank ? (
      <span key={i} data-blank={p.blank} className="mx-0.5 box-decoration-clone rounded-md bg-[color-mix(in_srgb,var(--v2-brand)_18%,transparent)] px-1.5 font-semibold text-ink">
        {names[p.blank]}
      </span>
    ) : (
      p.text
    ),
  );
}
