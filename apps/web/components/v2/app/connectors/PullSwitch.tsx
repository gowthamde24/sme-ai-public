"use client";

import * as React from "react";

import type { Card, Connection } from "@/lib/api/crm-push";
import { SHORT_NAMES } from "@/lib/connectors/tool-names";

import { StatusSwitch } from "../ds/StatusSwitch";
import { Tick } from "../ds/Tick";
import { makeT, type Words } from "../words";
import type { ConnectorActions, Ok } from "./actions";

const when = (iso: string) => new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true });

/**
 * "Also bring new leads from <tool>" (C1's lead pull; only a connected card whose API says `can_pull`, today Zoho): collapsed by default, ONE switch, one small tick for the last 30 days, the last read in one line, and ALWAYS the sentence
 * that these people arrive without permission to contact (the shop decides in Leads). The switch changes at the API (the second factor, said in plain words if it is missing); a closed word explains a failed read.
 */
export default function PullSwitch({ card, conn, words, busy, actions, run, setConn }: { card: Card; conn: Connection; words: Words; busy: boolean; actions: ConnectorActions; run: <T>(go: () => Promise<Ok<T>>, done: (r: { ok: true } & T) => void) => Promise<void>; setConn: (c: Connection) => void }) {
  const t = makeT(words);
  const tool = SHORT_NAMES[card.type] ?? card.label;
  const pull = conn.pull;
  const on = pull?.on === true;
  const [back, setBack] = React.useState(false);
  const problem = pull?.lastError ?? null;
  const line = problem
    ? t(problem === "auth" ? "crm.pull.err.auth" : problem === "rate_limited" ? "crm.pull.err.rate" : "crm.pull.err.other", { tool })
    : pull?.lastAt
      ? t("crm.pull.last", { when: when(pull.lastAt), n: pull.received })
      : t("crm.pull.never");
  return (
    <details data-part="connector-pull" data-on={on ? "1" : "0"} className="border-t border-line pt-1">
      <summary className="min-h-11 cursor-pointer py-2.5 text-[15px] font-semibold text-ink">
        {t("crm.pull.title", { tool })} · <span className="text-muted">{on ? t("crm.pull.on") : t("crm.pull.off")}</span>
      </summary>
      <div className="mt-1 flex flex-col gap-1">
        {/* the app's own switch (green On, red Off), not a tick box: it is one thing that is on or off */}
        <StatusSwitch
          on={on}
          label={t("crm.pull.title", { tool })}
          onText={t("crm.pull.on")}
          offText={t("crm.pull.off")}
          busy={busy}
          onChange={(next) => void run(() => actions.pull(card.type, next, next && back ? 30 : undefined), (r) => setConn(r.connection))}
        />
        {/* a choice made WITH the switch (the API reads the days back when it is switched on): a round tick box, empty until the shop ticks it, shown while the switch is off */}
        {!on ? <Tick label={t("crm.pull.back")} checked={back} disabled={busy} onChange={(e) => setBack(e.target.checked)} /> : null}
        <p className="m-0 text-[15px] text-ink">{t("crm.pull.note")}</p>
        {on ? <p className="m-0 text-sm text-muted" data-part="pull-last">{line}</p> : null}
      </div>
    </details>
  );
}
