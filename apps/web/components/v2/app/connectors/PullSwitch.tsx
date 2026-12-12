"use client";

import * as React from "react";

import type { Card, Connection } from "@/lib/api/crm-push";
import { PULL_EVERY } from "@/lib/connectors/crm-words";
import { SHORT_NAMES } from "@/lib/connectors/tool-names";

import { StatusSwitch } from "../ds/StatusSwitch";
import { Tick } from "../ds/Tick";
import { btnQuiet, fieldInput, fieldLabel } from "../ui";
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
  const [said, setSaid] = React.useState<string | null>(null); // "We will read it within a minute."
  // HubSpot brings in contacts and Pipedrive people (their own words); Zoho leads
  const own = (key: string): string => (words[`${key}.${card.type}`] !== undefined ? `${key}.${card.type}` : key);
  const title = t(own("crm.pull.title") as "crm.pull.title", { tool });
  const everyId = `pull-every-${card.type}`;
  const every = pull?.everyMin ?? 5;
  const choices = PULL_EVERY.filter((n) => n !== 1 || pull?.fastAllowed === true || every === 1);
  const problem = pull?.lastError ?? null;
  const line = problem
    ? t(problem === "auth" ? "crm.pull.err.auth" : problem === "rate_limited" ? "crm.pull.err.rate" : "crm.pull.err.other", { tool })
    : pull?.lastAt
      ? t("crm.pull.last", { when: when(pull.lastAt), n: pull.received })
      : t("crm.pull.never");
  return (
    <div data-part="connector-pull" data-on={on ? "1" : "0"} className="border-t border-line pt-2">
      <div className="flex flex-col gap-1">
        {/* the main action is on the line itself (owner, 6 Dec 2026): the name of what it does and the app's own switch (green On, red Off), no triangle to open first */}
        <div className="flex flex-wrap items-center justify-between gap-x-4">
          <p className="m-0 text-[15px] font-semibold text-ink">{title}</p>
          <StatusSwitch
            on={on}
            label={title}
            onText={t("crm.pull.on")}
            offText={t("crm.pull.off")}
            busy={busy}
            onChange={(next) => void run(() => actions.pull(card.type, next, next && back ? 30 : undefined), (r) => setConn(r.connection))}
          />
        </div>
        {/* a choice made WITH the switch (the API reads the days back when it is switched on): a round tick box, empty until the shop ticks it, shown while the switch is off */}
        {!on ? <Tick label={t("crm.pull.back")} checked={back} disabled={busy} onChange={(e) => setBack(e.target.checked)} /> : null}
        <p className="m-0 text-[15px] text-ink">{t("crm.pull.note")}</p>
        {words[`crm.pull.only.${card.type}`] !== undefined ? <p className="m-0 text-[15px] text-muted">{t(`crm.pull.only.${card.type}` as "crm.pull.note")}</p> : null}
        {on ? (
          <>
            <p className="m-0 flex flex-wrap items-center gap-x-3 text-sm text-muted" data-part="pull-last">
              <span>{line}</span>
              <button
                type="button"
                disabled={busy}
                className={`${btnQuiet} !min-h-11`}
                onClick={() => {
                  setSaid(null);
                  // a 404 (the API has no pull for this tool or workspace) draws nothing: the same connection comes back and nothing is said
                  void run(
                    async () => {
                      const r = await actions.readNow(card.type);
                      return r.ok === false && r.error === "unavailable" ? { ok: true as const, connection: conn } : r;
                    },
                    (r) => {
                      if (r.connection === conn) return;
                      setConn(r.connection);
                      setSaid(t("crm.pull.readnow.done"));
                    },
                  );
                }}
              >
                {t("crm.pull.readnow")}
              </button>
            </p>
            {said ? (
              <p role="status" className="m-0 text-sm text-muted">
                {said}
              </p>
            ) : null}
            <div className="flex flex-col" data-part="pull-every">
              <label htmlFor={everyId} className={fieldLabel}>
                {t("crm.pull.every")}
              </label>
              {/* an interval-only change: sends NO back_days (it keeps the start and the cursor) */}
              <select id={everyId} className={`${fieldInput} sm:max-w-xs`} value={every} disabled={busy} onChange={(e) => void run(() => actions.pull(card.type, true, undefined, Number(e.target.value)), (r) => setConn(r.connection))}>
                {choices.map((n) => (
                  <option key={n} value={n}>
                    {t(`crm.pull.every.${n}` as "crm.pull.every.5")}
                  </option>
                ))}
              </select>
            </div>
          </>
        ) : null}
      </div>
    </div>
  );
}
