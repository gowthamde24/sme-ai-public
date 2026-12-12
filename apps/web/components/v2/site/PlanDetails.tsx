import { ArrowLeftRight, Check, FlaskConical, Layers, PhoneMissed, Receipt, Timer } from "lucide-react";
import Link from "next/link";

import type { SiteLang } from "@/i18n/lang";
import type { SiteT } from "@/i18n/site";
import { sitePath } from "@/lib/site/paths";
import { planVars } from "@/lib/site/plans";

/**
 * What the plan includes (owner, 26 Nov 2026: "with extra minutes and all"; one plan since 11 Dec 2026, so one list and no comparison). EVERY number is a PLAN_FACTS number (lib/site/plans.ts), never typed into a
 * sentence. The two prices themselves are the card above (PricingPublic). Server markup only.
 */
export type CompareRow = { id: string; label: string; value: string };

export function compareRows(t: SiteT): CompareRow[] {
  const v = planVars();
  return [
    { id: "line", label: t("pp.d.row.line"), value: t("pp.d.val.line") },
    { id: "xnumber", label: t("pp.d.row.xnumber"), value: t("pp.d.val.xnumber", v) },
    { id: "xline", label: t("pp.d.row.xline"), value: t("pp.d.val.xline", v) },
    { id: "setup", label: t("pp.d.row.setup"), value: t("pp.setup.self") },
    { id: "langs", label: t("pp.d.row.langs"), value: t("pp.d.val.langs") },
    { id: "team", label: t("pp.d.row.team"), value: t("pp.d.val.yes") },
    { id: "sources", label: t("pp.d.row.sources"), value: t("pp.d.val.sources") },
  ];
}

export function PlanCompare({ t }: { t: SiteT }) {
  return (
    <section aria-labelledby="compare-h" data-part="plan-compare" className="mt-10 max-w-[760px]">
      <h2 id="compare-h" className="font-display text-2xl font-bold">
        {t("pp.d.col.feature")}
      </h2>
      <dl className="mt-3 border-t border-line">
        {compareRows(t).map((r) => (
          <div key={r.id} data-row={r.id} className="flex flex-wrap justify-between gap-x-4 gap-y-1 border-b border-line py-3">
            <dt className="font-semibold">{r.label}</dt>
            <dd className="m-0 text-muted">{r.value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

/** "How minutes are billed": only rules that are true today (docs/contracts/call-billing.md), each with its numbers from PLAN_FACTS. */
const MINUTE_ICONS = [Timer, PhoneMissed, ArrowLeftRight, FlaskConical, Layers, Receipt];

export function MinutesBilled({ t, lang }: { t: SiteT; lang: SiteLang }) {
  const v = planVars();
  return (
    <section aria-labelledby="minutes-h" data-part="minutes-billed" className="v9 mt-12">
      <h2 id="minutes-h" className="font-display text-2xl font-bold">
        {t("pp.min.t")}
      </h2>
      {/* each fact with its own icon in an orange circle, as on the home page (12 Dec 2026: no wall of boxes) */}
      <ul className="min9">
        {([1, 2, 3, 4, 5, 6] as const).map((n) => {
          const Icon = MINUTE_ICONS[n - 1] ?? Check;
          return (
            <li key={n}>
              <Icon width="22" height="22" aria-hidden="true" />
              <p>{t(`pp.min.${n}`, v)}</p>
            </li>
          );
        })}
      </ul>
      <p className="mt-3 text-sm text-muted">
        <Link href={sitePath(lang, { kind: "page", page: "refunds" })} className="font-semibold text-brand-text underline underline-offset-2">
          {t("pp.min.refund")}
        </Link>
      </p>
    </section>
  );
}
