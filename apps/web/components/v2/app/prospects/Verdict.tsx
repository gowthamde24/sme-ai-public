import { TriangleAlert } from "lucide-react";

import type { ProspectLabel, Verdict } from "@/lib/lead-finder/types";

import { pill, pillAmber, pillBrand, pillGreen, pillNeutral } from "../ui";
import type { Say } from "../words";

const TONE: Record<ProspectLabel, string> = { strong_match: pillGreen, possible_match: pillBrand, check_first: pillAmber, not_a_match: pillNeutral };

/** The label in words, with a warning sign on "Check first" (the colour is never the only sign). */
export function VerdictChip({ label, t }: { label: ProspectLabel; t: Say }) {
  return (
    <span className={`${TONE[label] ?? pill} shrink-0 gap-1 whitespace-nowrap`} data-label={label}>
      {label === "check_first" ? <TriangleAlert aria-hidden="true" className="size-3.5" /> : null}
      {t(`lf.label.${label}`)}
    </span>
  );
}

/** Why (the API's reasons, the owner's own words for the buyer and the stock), what to check first, and what stands in the way of contacting them. Nothing here is Google's text. */
export function VerdictNotes({ verdict, t }: { verdict: Verdict; t: Say }) {
  return (
    <>
      {verdict.warnings.length ? (
        <ul className="m-0 flex list-none flex-col gap-1 rounded-lg border border-amber-text bg-amber-bg p-3 text-[15px] font-semibold text-amber-text" data-part="match-warnings">
          {verdict.warnings.map((w) => (
            <li key={w}>{t(`lf.warn.${w}`)}</li>
          ))}
        </ul>
      ) : null}
      {verdict.reasons.length ? (
        <ul className="m-0 flex list-none flex-col gap-1 p-0 text-[15px] leading-snug" data-part="match-reasons">
          {verdict.reasons.map((r) => (
            <li key={r.code} className="break-words">
              {r.code === "buyer_type" ? t("lf.why.buyer", { kind: r.buyer }) : r.code === "may_need" ? t("lf.why.need", { items: r.items.join(", ") }) : t("lf.why.distance", { km: r.km })}
            </li>
          ))}
        </ul>
      ) : null}
      {verdict.blocks.length ? (
        <ul className="m-0 flex list-none flex-col gap-1 p-0 text-sm font-semibold text-ink" data-part="match-blocks">
          {verdict.blocks.map((b) => (
            <li key={b}>{t(`lf.block.${b}`)}</li>
          ))}
        </ul>
      ) : null}
    </>
  );
}
