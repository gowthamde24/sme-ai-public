import type { ExtraLines as ExtraOverview, LineActions } from "@/lib/extra-lines/types";
import type { Lines } from "@/lib/phone-lines/types";
import { ADDRESSES } from "@/lib/site/business";

import { btnMainLink } from "../../ui";
import { makeT, type Words } from "../../words";
import { ExtraLines } from "./ExtraLines";
import { cardBox } from "../../Card";
import { PLAN_FACTS, rupees } from "@/lib/site/plans";

/** EXTRA_LINES: what the Owner needs to add and cancel lines. Absent = the switch is off: "Add a line" is the mail to us, as it was. */
export type ExtraProps = { overview: ExtraOverview; actions: LineActions; creditsHref: string; locale: string; test: boolean };

/**
 * "Calls at once" on the Phone numbers page (owner, 27 Nov 2026; IA step 2, the clarity of Outpero's "Choose a number"): ONE collapsible Card. The summary line is always there: the heading and "0 of 8 calls at once" (the real numbers from `GET /phone-lines`; 8 is only an example).
 * Opened, it says the lines are shared by every number, draws one flat box per line ("Line 1", "Open" or "In use": open = dashed, in use = a solid edge), and, when no line is free, says so and offers "Add a line" (EXTRA_LINES: the Owner adds it for the price shown, paid from the credits; without the
 * switch it opens a mail to us). The card opens by itself when every line is in use. With no line at all (no number yet) the Owner gets "Buy a number" (`buyHref`). `lines` null = the route could not be read: one grey sentence, never a guess. Server markup (a native <details>); the
 * words come from the string store (`cpn.once.`).
 */
export function CallsAtOnce({ words, lines, owner, test = false, extra = null, buyHref = null }: { words: Words; lines: Lines | null; owner: boolean; test?: boolean; extra?: ExtraProps | null; buyHref?: string | null }) {
  const t = makeT(words);
  const subject = encodeURIComponent(t("cpn.once.add"));
  const full = lines !== null && lines.total > 0 && lines.inUse >= lines.total;
  const btn = btnMainLink;
  return (
    <section data-part="calls-at-once" aria-labelledby="cpn-once-h" className={`mt-4 ${cardBox}`}>
      <details open={full} data-open={full ? "true" : "false"} className="group">
        <summary className="flex min-h-11 cursor-pointer list-none flex-wrap items-center justify-between gap-x-4 gap-y-1 py-1 [&::-webkit-details-marker]:hidden">
          <h2 id="cpn-once-h" className="m-0 font-display text-[17px] font-extrabold text-ink">
            {t("cpn.once.title")}
          </h2>
          {lines && lines.total > 0 ? (
            <b data-part="once-count" className="text-base font-semibold text-ink">
              {t("cpn.once.count", { used: lines.inUse, total: lines.total })}
            </b>
          ) : null}
        </summary>
        {lines === null ? (
          <p role="status" data-part="once-unread" className="m-0 mt-2 text-[15px] text-muted">
            {t("cpn.once.unread")}
          </p>
        ) : lines.total === 0 ? (
          <>
            <p data-part="once-none" className="m-0 mt-2 text-[15px] text-muted">
              {t("cpn.once.none")}
            </p>
            {owner && buyHref ? (
              <p className="m-0 mt-3">
                <a data-part="buy-number" href={buyHref} className={btn}>
                  {t("cpn.once.buy")}
                </a>
              </p>
            ) : null}
          </>
        ) : (
          <>
            <p className="m-0 mt-1 text-[15px] text-muted">{t("cpn.once.shared", { total: lines.total })}</p>
            <ul role="list" data-part="once-lines" className="m-0 mt-3 grid list-none grid-cols-[repeat(auto-fill,minmax(130px,1fr))] gap-2.5 p-0">
              {lines.lines.map((l) => (
                <li key={l.n} data-line={l.n} data-state={l.state} className={`flex min-h-14 min-w-0 flex-col justify-center rounded-md border px-3.5 py-2 font-semibold text-ink ${l.state === "open" ? "border-dashed border-line bg-transparent" : "border-ink bg-surface"}`}>
                  {t("cpn.once.line", { n: l.n })}
                  <small className="block text-sm font-medium text-muted">{t(l.state === "open" ? "cpn.once.open" : "cpn.once.busy")}</small>
                </li>
              ))}
            </ul>
            {full ? (
              <p data-part="once-full" className="m-0 mt-3 text-[15px] font-semibold text-ink">
                {t("cpn.once.full")}
              </p>
            ) : (
              <p data-part="once-note" className="m-0 mt-3 flex items-start gap-2 text-[15px] text-muted">
                <span aria-hidden="true" className="mt-2 size-2 shrink-0 rounded-full bg-muted" />
                <span className="min-w-0">{t("cpn.once.note")}</span>
              </p>
            )}
          </>
        )}
        {test ? <p className="m-0 mt-2 text-sm text-muted">{t("cpn.once.test")}</p> : null}
        {extra !== null && owner && lines !== null && lines.total > 0 ? <ExtraLines words={words} overview={extra.overview} actions={extra.actions} creditsHref={extra.creditsHref} locale={extra.locale} test={extra.test} primary={full} /> : null}
        {extra === null && owner && lines !== null && lines.total > 0 ? (
          <a data-part="add-line" href={`mailto:${ADDRESSES.support}?subject=${subject}`} className={`mt-3 ${full ? btn : "inline-flex min-h-11 items-center text-base font-semibold text-ink underline underline-offset-4"}`}>
            {t("cpn.once.add.price", { price: rupees(PLAN_FACTS.extraLine) })}
          </a>
        ) : null}
      </details>
    </section>
  );
}
