"use client";

import * as React from "react";

import type { RetentionDays, TextRetention } from "@/lib/api/text-retention";

import { alertBox, btnMain, fieldHelp, okBox } from "../ui";
import { makeT, type Words } from "../words";

export type SaveRetention = (days: RetentionDays | null) => Promise<{ ok: true; retention: TextRetention } | { ok: false; error: string }>;
const FOREVER = "forever";

/**
 * "How long call text is kept" (C1's calls-search.md): keep until the workspace is deleted (the usual), or delete the words said on calls after 30, 90, 180 or 365 days. ONE Save. Only the words go: the call, its summary, the answers it
 * captured, the result, the length and the cost stay. Choosing a shorter time than now deletes older call text within the hour and it cannot be brought back, so the page says that before the press and the button names it. Only the Owner
 * can save (the others read it). A failure says whether it may have been saved; pressing Save again is safe. Its own chunk.
 */
export function TextRetentionChoice({ words, initial, canEdit, save, setupHref }: { words: Words; initial: TextRetention; canEdit: boolean; save: SaveRetention; /** where the first full save of the assistant is made: offered when the API says the settings were never saved */ setupHref?: string }) {
  const t = makeT(words);
  const [current, setCurrent] = React.useState<TextRetention>(initial);
  const [pick, setPick] = React.useState<string>(initial.days === null ? FOREVER : String(initial.days));
  const [busy, startBusy] = React.useTransition();
  const [said, setSaid] = React.useState<{ ok: true; days: RetentionDays | null } | { ok: false; error: string } | null>(null);
  const days = pick === FOREVER ? null : Number(pick);
  const asWords = (d: number | null) => (d === null ? t("sg.tr.forever") : t("sg.tr.days", { n: String(d) }));
  // deleting sooner than now: the first time any limit is set, or a shorter one than before
  const deletesNow = days !== null && (current.days === null || days < current.days);
  const unchanged = days === current.days;
  const send = () => {
    if (busy) return;
    setSaid(null);
    startBusy(async () => {
      const out = await save(days as RetentionDays | null).catch(() => ({ ok: false as const, error: "unconfirmed" }));
      if (out.ok) {
        setCurrent(out.retention);
        setSaid({ ok: true, days: out.retention.days });
      } else setSaid(out);
    });
  };
  return (
    <fieldset data-part="retention" className="m-0 flex min-w-0 flex-col gap-3 border-0 p-0" disabled={!canEdit}>
      <legend className="mb-1 p-0 text-[16px] font-semibold text-ink">{t("sg.tr.title")}</legend>
      <p className={`${fieldHelp} m-0`}>{t("sg.tr.honest")}</p>
      <div role="radiogroup" aria-label={t("sg.tr.title")} className="flex flex-col gap-2">
        {[FOREVER, ...current.options.map(String)].map((v) => (
          <label key={v} className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 ${pick === v ? "border-ink bg-surface-2" : "border-line bg-surface"}`}>
            <input type="radio" name="retention" value={v} checked={pick === v} onChange={() => (setPick(v), setSaid(null))} className="mt-1 size-4 shrink-0" disabled={!canEdit || busy} />
            <span className="min-w-0">
              <span className="block text-[16px] font-semibold text-ink">
                {v === FOREVER ? t("sg.tr.forever.pick") : t("sg.tr.days.pick", { n: v })}
              </span>
              {v === FOREVER ? <span className="block text-sm text-muted">{t("sg.tr.forever.d")}</span> : null}
            </span>
          </label>
        ))}
      </div>
      <p data-part="retention-stays" className={`${fieldHelp} m-0`}>{t("sg.tr.stays")}</p>
      {deletesNow ? (
        <p data-part="retention-warn" role="note" className={`${fieldHelp} m-0 font-medium text-ink`}>
          {t("sg.tr.warn", { n: String(days) })}
        </p>
      ) : null}
      {canEdit ? (
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" data-part="retention-save" disabled={busy || (unchanged && said === null)} onClick={send} className={btnMain}>
            {busy ? t("sg.a.saving") : deletesNow ? t("sg.tr.save.delete") : t("sg.a.save")}
          </button>
        </div>
      ) : (
        <p data-part="retention-owner-only" className={`${fieldHelp} m-0`}>
          {t("sg.a.owneronly")}
        </p>
      )}
      {said && said.ok ? (
        <p role="status" data-part="retention-saved" className={`${okBox} m-0`}>
          {t("sg.a.saved", { choice: asWords(said.days) })}
        </p>
      ) : null}
      {said && !said.ok ? (
        <p role="alert" data-part="retention-error" className={`${alertBox} m-0`}>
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
