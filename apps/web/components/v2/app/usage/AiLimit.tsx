import type { AiUsage } from "@/lib/api/ai-usage";

import { Card } from "../Card";
import { ProgressBar } from "../credits/Bars";
import { makeT, type Words } from "../words";
import { plainDay, plainWhen } from "./plain-when";

/** From this share on the limit is shown; below it a shop has nothing to do about it and sees nothing. */
export const AI_LIMIT_FROM = 80;

/**
 * The limit for the assistant's help INSIDE the app (chat, talking to it, drafts): shown only from 80%, or when the API already says the lighter mode or the pause. What happens is what the database does (ADR 0064): at 100% of the day or the
 * period the answers come from a simpler model and nothing stops; at three times the limit this help stops until the window starts again. Phone calls with customers are not counted in it.
 */
export function AiLimit({ ai, words, lang = "en" }: { ai: AiUsage | null; words?: Words; lang?: string }) {
  const t = makeT(words);
  if (!ai) return null;
  const all = [
    { key: "today", percent: ai.today_percent, label: t("us.pct.today", { n: ai.today_percent }), again: plainWhen(ai.resets_at_today, lang) },
    { key: "period", percent: ai.month_percent, label: t("us.pct.period", { n: ai.month_percent }), again: plainDay(ai.resets_at_month, lang) },
  ];
  const near = all.filter((w) => w.percent >= AI_LIMIT_FROM);
  if (near.length === 0 && ai.state !== "light" && ai.state !== "paused") return null;
  return (
    <Card aria-labelledby="us-lim" headingId="us-lim" title={t("us.lim.title")} data-part="ai-limit" data-state={ai.state}>
      <div className="flex flex-col gap-4">
        {near.map((w) => (
          <div key={w.key} data-window={w.key}>
            <p id={`us-lim-${w.key}`} className="m-0 mb-2 text-[15px] font-semibold text-ink">{w.label}</p>
            <ProgressBar labelledBy={`us-lim-${w.key}`} value={w.percent} max={100} text={`${w.percent}%`} />
            <p className="m-0 mt-1 text-sm text-muted">{t("us.resets", { when: w.again })}</p>
          </div>
        ))}
        {near.length === 0 ? <p className="m-0 text-sm text-muted">{t("us.resets", { when: all[0].again })}</p> : null}
        <p role="status" className="m-0 text-[15px] text-ink">{t(ai.state === "paused" ? "us.lim.paused" : ai.state === "light" ? "us.lim.light" : "us.lim.warn")}</p>
        <p className="m-0 text-sm text-muted">{t("us.lim.calls")}</p>
      </div>
    </Card>
  );
}
