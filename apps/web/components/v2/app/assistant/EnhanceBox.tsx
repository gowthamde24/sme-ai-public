"use client";

import { shownWithSaved } from "@/lib/launch-langs";
import { useState, useTransition } from "react";

import { ENHANCE_LANGS, ENHANCE_TEXT, type EnhanceLang, type EnhanceReply, type EnhanceResult } from "@/lib/api/enhance";

import { alertBox, btnQuiet, fieldHelp, noteBox } from "../ui";
import { makeT, type Words } from "../words";

/**
 * "Make it better" (C1's enhance.md) under a box of the business's own words: the language of the words, one button, then the rewrite with each real edit shown (what it was, what it became, the rule in plain words) and two choices: use it, or keep mine.
 * Nothing is saved here. When the API did not apply it, one plain sentence says why and the text stays. The numbers, amounts and dates are the ones typed (the API checks that in code).
 */
export function EnhanceBox({ words, text, defaultLang, enhance, onUse }: { words: Words; text: string; defaultLang: string; enhance: (language: string, text: string) => Promise<EnhanceReply>; onUse: (text: string) => void }) {
  const t = makeT(words);
  const [lang, setLang] = useState<EnhanceLang>((ENHANCE_LANGS as readonly string[]).includes(defaultLang) ? (defaultLang as EnhanceLang) : "en");
  const [busy, go] = useTransition();
  const [reply, setReply] = useState<EnhanceReply | null>(null);
  const long = text.trim().length > ENHANCE_TEXT.max;
  const ready = text.trim().length >= ENHANCE_TEXT.min && !long;
  const result: EnhanceResult | null = reply?.ok ? reply.result : null;
  return (
    <div data-part="enhance" className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor="enh-lang" className="text-sm font-semibold">
          {t("enh.lang")}
        </label>
        <select id="enh-lang" value={lang} onChange={(e) => setLang(e.target.value as EnhanceLang)} className="min-h-11 rounded-lg border border-edge bg-surface px-3 text-base" disabled={busy}>
          {shownWithSaved(ENHANCE_LANGS, [lang]).map((l) => (
            <option key={l} value={l}>
              {t(`enh.l.${l}`)}
            </option>
          ))}
        </select>
        <button type="button" className={btnQuiet} disabled={busy || !ready} onClick={() => go(async () => setReply(await enhance(lang, text).catch((): EnhanceReply => ({ ok: false, error: "down" }))))}>
          {busy ? t("enh.working") : t("enh.go")}
        </button>
      </div>
      {long ? <p className={fieldHelp}>{t("enh.long", { n: ENHANCE_TEXT.max })}</p> : <p className={fieldHelp}>{t("enh.help")}</p>}
      {reply && !reply.ok ? (
        <p role="alert" data-part="enhance-error" className={alertBox}>
          {t(`enh.err.${reply.error}`)}
        </p>
      ) : null}
      {result && !result.applied ? (
        <p role="status" data-part="enhance-same" className={noteBox}>
          {t(`enh.why.${result.reason ?? "nothing_to_change"}`)}
        </p>
      ) : null}
      {result?.applied ? (
        <div data-part="enhance-result" className={`${noteBox} flex flex-col gap-2`}>
          <p className="m-0 whitespace-pre-wrap text-base [overflow-wrap:anywhere]" lang={lang}>
            {result.text}
          </p>
          {result.changes.length > 0 ? (
            <ul className="m-0 flex list-none flex-col gap-1 p-0 text-sm">
              {result.changes.map((c, i) => (
                <li key={i} data-rule={c.rule} lang={lang}>
                  <s className="text-muted">{c.from}</s> → <mark className="bg-amber-bg px-0.5">{c.to}</mark>
                  <span className="ml-2 text-muted">{words[`enh.rule.${c.rule}`] ?? ""}</span>
                </li>
              ))}
            </ul>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <button type="button" className={btnQuiet} onClick={() => { onUse(result.text); setReply(null); }}>
              {t("enh.use")}
            </button>
            <button type="button" className={btnQuiet} onClick={() => setReply(null)}>
              {t("enh.keep")}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
