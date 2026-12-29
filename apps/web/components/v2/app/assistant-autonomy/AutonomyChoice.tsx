"use client";

import * as React from "react";

import type { Autonomy, AutonomyLevel } from "@/lib/api/autonomy";

import { alertBox, btnMain, fieldHelp, okBox } from "../ui";
import { makeT, type Words } from "../words";

export type SaveAutonomy = (level: AutonomyLevel) => Promise<{ ok: true; autonomy: Autonomy } | { ok: false; error: string }>;
const LEVELS: readonly { id: AutonomyLevel; key: string }[] = [
  { id: "routine", key: "routine" },
  { id: "ask_all", key: "ask" },
  { id: "routine_and_visits", key: "visits" },
];

/**
 * "What it may do on its own" as three plain choices and ONE Save (planner's words; C1's assistant-autonomy.md). Saving sets BOTH stored settings at once (automatic WhatsApp replies, and booking a visit by itself on calls and WhatsApp).
 * The state `custom` (replies off but visits booked on calls) is said as it is and has no choice ticked: never "nothing goes out without your OK". Only the Owner can save (the others read it). A failure says whether it may have been saved;
 * pressing Save again is safe. Its own chunk.
 */
export function AutonomyChoice({ words, initial, canEdit, save, rulesHref, setupHref, cost = null }: { /** what automatic replies cost, drawn by the server right above Save: two of the three choices turn them on (null = they cost nothing) */ cost?: React.ReactNode; words: Words; initial: Autonomy; canEdit: boolean; save: SaveAutonomy; rulesHref: string; /** where the first full save of the assistant is made: offered when the API says the settings were never saved */ setupHref?: string }) {
  const t = makeT(words);
  const [current, setCurrent] = React.useState<Autonomy>(initial);
  const [pick, setPick] = React.useState<AutonomyLevel | null>(current.level === "custom" ? null : current.level);
  const [busy, startBusy] = React.useTransition();
  const [said, setSaid] = React.useState<{ ok: true; level: AutonomyLevel } | { ok: false; error: string } | null>(null);
  const send = () => {
    if (!pick || busy) return;
    setSaid(null);
    startBusy(async () => {
      const out = await save(pick).catch(() => ({ ok: false as const, error: "unconfirmed" }));
      if (out.ok) {
        setCurrent(out.autonomy);
        setSaid({ ok: true, level: pick });
      } else setSaid(out);
    });
  };
  const changed = pick !== null && pick !== current.level;
  return (
    <fieldset data-part="autonomy" className="m-0 flex min-w-0 flex-col gap-3 border-0 p-0" disabled={!canEdit}>
      <legend className="mb-1 p-0 text-[16px] font-semibold text-ink">{t("sg.v.auto")}</legend>
      <div role="radiogroup" aria-label={t("sg.v.auto")} className="flex flex-col gap-2">
        {LEVELS.map((l) => (
          <label key={l.id} className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 ${pick === l.id ? "border-ink bg-surface-2" : "border-line bg-surface"}`}>
            <input type="radio" name="autonomy" value={l.id} checked={pick === l.id} onChange={() => (setPick(l.id), setSaid(null))} className="mt-1 size-4 shrink-0" disabled={!canEdit || busy} />
            <span className="min-w-0">
              <span className="block text-[16px] font-semibold text-ink">
                {t(`sg.v.auto.${l.key}`)}
                {l.id === "routine" ? <b data-part="recommended" className="ml-2 text-sm font-semibold text-brand-text">{t("sg.v.recommended")}</b> : null}
              </span>
              <span className="block text-sm text-muted">{t(`sg.v.auto.${l.key}.d`)}</span>
            </span>
          </label>
        ))}
      </div>
      {current.level === "custom" ? (
        <p data-part="autonomy-custom" role="note" className={`${fieldHelp} m-0 font-medium text-ink`}>
          <b>{t("sg.v.auto.custom")}.</b> {t("sg.v.auto.custom.d")} {t("sg.a.custom.pick")}
        </p>
      ) : null}
      {cost ? <div data-part="reply-cost" className="border-t border-line pt-3">{cost}</div> : null}
      {canEdit ? (
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" data-part="autonomy-save" disabled={busy || !pick || (!changed && said === null)} onClick={send} className={btnMain}>
            {busy ? t("sg.a.saving") : t("sg.a.save")}
          </button>
          <a href={rulesHref} className="text-sm font-semibold text-brand-text underline underline-offset-4">
            {t("sg.a.rules")}
          </a>
        </div>
      ) : (
        <p data-part="autonomy-owner-only" className={`${fieldHelp} m-0`}>
          {t("sg.a.owneronly")}
        </p>
      )}
      {said && said.ok ? (
        <p role="status" data-part="autonomy-saved" className={`${okBox} m-0`}>
          {t("sg.a.saved", { choice: t(`sg.v.auto.${LEVELS.find((x) => x.id === said.level)?.key ?? "routine"}`) })}
        </p>
      ) : null}
      {said && !said.ok ? (
        <p role="alert" data-part="autonomy-error" className={`${alertBox} m-0`}>
          {t(words[`sg.a.err.${said.error}`] ? `sg.a.err.${said.error}` : "sg.a.err.unconfirmed")}
          {said.error === "not_saved" && setupHref ? (
            <>
              {" "}
              <a href={setupHref} data-part="setup-link" className="font-semibold underline">
                {t("sg.a.setup")}
              </a>
            </>
          ) : null}
        </p>
      ) : null}
    </fieldset>
  );
}
