import type { ExtraLines as ExtraOverview, LineActions } from "@/lib/extra-lines/types";
import type { Lines } from "@/lib/phone-lines/types";

import { btnMainLink } from "../../ui";
import { makeT, type Words } from "../../words";
import { ExtraLines } from "./ExtraLines";
import { cardBox } from "../../Card";

/** EXTRA_LINES: what the Owner needs to add and cancel lines. Absent = the switch is off: nothing is offered and no price is said. */
export type ExtraProps = { overview: ExtraOverview; actions: LineActions; creditsHref: string; locale: string; test: boolean };
/** More lines than this are only counted, not drawn as dots. */
const MAX_DOTS = 20;

/**
 * "Calls at the same time" on the Phone numbers page (owner, 27 Nov 2026; simpler 27 Dec 2026): ONE card. One sentence (how many callers at a time, and that one more does not get through; while all are talking the sentence says
 * that instead, never both), how many are talking now (the real numbers from `GET /phone-lines`) with one small dot per line, and ONE button to add a line (EXTRA_LINES: for the price in it, paid from the credits after a confirm).
 * With no line at all (no number yet) the Owner gets "Buy a number" (`buyHref`). `lines` null = the route could not be read: one grey sentence, never a guess. `known` = the count is known and nothing is read (the part of
 * the API is off): the sentence alone. The words come from the string store (`cpn.once.`).
 */
export function CallsAtOnce({ words, lines, known = null, owner, test = false, extra = null, buyHref = null }: { words: Words; lines: Lines | null; known?: number | null; owner: boolean; test?: boolean; extra?: ExtraProps | null; buyHref?: string | null }) {
  const t = makeT(words);
  const total = lines?.total ?? known;
  const full = lines !== null && lines.total > 0 && lines.inUse >= lines.total;
  return (
    <section data-part="calls-at-once" aria-labelledby="cpn-once-h" className={cardBox}>
      <h2 id="cpn-once-h" className="m-0 scroll-mt-24 font-display text-[17px] font-extrabold text-ink">
        {t("cpn.once.title")}
      </h2>
      {total === null ? (
        <p role="status" data-part="once-unread" className="m-0 mt-2 text-[15px] text-muted">
          {t("cpn.once.unread")}
        </p>
      ) : total === 0 ? (
        <>
          <p data-part="once-none" className="m-0 mt-2 text-[15px] text-muted">
            {t("cpn.once.none")}
          </p>
          {owner && buyHref ? (
            <p className="m-0 mt-3">
              <a data-part="buy-number" href={buyHref} className={btnMainLink}>
                {t("cpn.once.buy")}
              </a>
            </p>
          ) : null}
        </>
      ) : (
        <p data-part={full ? "once-full" : "once-note"} className="m-0 mt-2 text-[15px] text-ink">
          {t(`cpn.once.${full ? "full" : "note"}${total === 1 ? ".one" : ""}`, { total })}
        </p>
      )}
      {lines && lines.total > 0 ? (
        <p className="m-0 mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[15px] text-muted">
          {lines.total <= MAX_DOTS ? (
            <span aria-hidden="true" data-part="once-dots" className="flex shrink-0 flex-wrap gap-1.5">
              {lines.lines.map((l) => (
                <span key={l.n} data-line={l.n} data-state={l.state} className={`size-3 shrink-0 rounded-full border ${l.state === "open" ? "border-edge bg-transparent" : "border-green-text bg-green-text"}`} />
              ))}
            </span>
          ) : null}
          <span data-part="once-count">{t("cpn.once.count", { used: lines.inUse, total: lines.total })}</span>
        </p>
      ) : null}
      {test ? <p className="m-0 mt-2 text-sm text-muted">{t("cpn.once.test")}</p> : null}
      {extra !== null && owner && lines !== null && lines.total > 0 ? <ExtraLines words={words} overview={extra.overview} actions={extra.actions} creditsHref={extra.creditsHref} locale={extra.locale} test={extra.test} /> : null}
    </section>
  );
}
