import type { CampaignDetailOut, RecipientOut, ResultsOut } from "@contracts";

import type { SimulationOut } from "@/lib/api/campaigns";

import { eduDay } from "../education/day";
import { Pill } from "../parts";
import { say, type TodayWords } from "../today/today-words";
import { ResultsView } from "./ResultsView";
import { StopMessage } from "./StopMessage";
import { bubble } from "./school-message";

const TONE: Record<string, "green" | "info" | "neutral" | "amber"> = { draft: "neutral", approved: "info", running: "green", paused: "amber", done: "neutral", cancelled: "neutral" };

/**
 * A message after it was sent (31 Dec 2026): ONE page, no tabs: what happened (a demo business says "Simulated, nothing was sent" and shows each message), the message as the parents read it, and who gets it. Words: message, parents, send.
 */
export function MessageResult({ base, words, campaign, results, simulations, who, school, past = 0, canStop = false, stop }: { base: string; words: TodayWords; campaign: CampaignDetailOut; results: ResultsOut; simulations: readonly SimulationOut[]; who: readonly RecipientOut[]; school: string; /** messages whose time had already gone by when it was approved (they are not sent) */ past?: number; canStop?: boolean; stop?: (campaignId: string) => Promise<{ ok: true } | { ok: false; error: string }> }) {
  const t = (k: string, v?: Record<string, string | number>) => say(words, k, v);
  return (
    <div data-screen="message-result" className="flex flex-col gap-5">
      <header className="flex flex-col gap-1">
        <h1 className="font-display text-[26px] font-semibold leading-[1.15] [overflow-wrap:anywhere] md:text-4xl md:leading-[1.1]">{campaign.name}</h1>
        <p className="flex flex-wrap items-center gap-2 text-base text-muted">
          <Pill tone={TONE[campaign.status] ?? "neutral"}>{t(`camp.status.${campaign.status}`)}</Pill>
          <span>{t(`camp.kind.${campaign.kind}`)} · {t("msg.parents", { n: campaign.recipients })}</span>
        </p>
      </header>
      {past > 0 ? <p role="note" data-part="past" className="rounded-lg border border-line bg-surface-2 p-3 text-base">{t("msf.r.past", { n: past })}</p> : null}
      <section aria-labelledby="mr-result" className="flex flex-col gap-3">
        <h2 id="mr-result" className="font-display text-lg font-bold">{t("msf.r.result")}</h2>
        <ResultsView results={results} words={words} simulations={simulations} simple={campaign.kind !== "fee_due"} />
      </section>
      <section aria-labelledby="mr-text" className="flex flex-col gap-2">
        <h2 id="mr-text" className="font-display text-lg font-bold">{t("msf.r.texts")}</h2>
        <div data-part="msg-bubble" className="max-w-xl p-4 text-base leading-relaxed [overflow-wrap:anywhere]">{bubble(campaign.message_text, school)}</div>
      </section>
      {who.length > 0 ? (
        <section aria-labelledby="mr-who" className="flex flex-col gap-2">
          <h2 id="mr-who" className="font-display text-lg font-bold">{t("msf.r.who")}</h2>
          <ul className="m-0 flex list-none flex-col gap-1 p-0 text-base">
            {who.map((r) => (<li key={r.id} className="flex items-baseline justify-between gap-2 border-b border-line py-1"><span>{r.contact_name}</span>{campaign.kind === "fee_due" ? <span className="text-sm text-muted">{eduDay(words, r.due_date)}</span> : null}</li>))}
          </ul>
          {campaign.recipients > who.length ? <p className="text-sm text-muted">{t("camp.sim.more", { n: campaign.recipients - who.length })}</p> : null}
        </section>
      ) : null}
      {canStop && stop && (campaign.status === "approved" || campaign.status === "running" || campaign.status === "paused") ? <StopMessage words={words} campaignId={campaign.id} stop={stop} /> : null}
    </div>
  );
}
