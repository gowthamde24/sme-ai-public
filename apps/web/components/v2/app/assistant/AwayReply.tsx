"use client";

import * as React from "react";

import { AWAY_LANGS, AWAY_MAX, type AwayLang, type AwayReply as State, type AwayReplyError } from "@/lib/away-reply/types";

import { alertBox, btnMain, fieldHelp, fieldInput, fieldLabel, okBox, surface } from "../ui";
import { makeT, type Words } from "../words";

type Input = { enabled: boolean; texts: Partial<Record<AwayLang, string>> };
type Out = { ok: true; data: State } | { ok: false; error: AwayReplyError };
/** Each language's own name, the same in every screen language. */
const NAMES: Record<AwayLang, string> = { te: "తెలుగు", en: "English", hi: "हिन्दी", kn: "ಕನ್ನಡ" };
/** The languages whose built-in sentence is still being checked by a native reader (the API's note: Hindi and Kannada are drafts). */
const DRAFT: readonly AwayLang[] = ["hi", "kn"];

/**
 * Settings > AI assistant > "When the assistant is away" (C1's away-reply.md): ONE switch and one box for each of the four languages. A customer who writes on WhatsApp while nobody answers gets one short message of
 * these words, once per customer in 12 hours, never with a price. A box left empty uses our own sentence, shown in grey as the placeholder. Only the Owner changes it; the rest read. The state shown is what the API answered.
 */
export function AwayReply({ words, initial, canEdit, save, securityHref }: { words?: Words; initial: State; canEdit: boolean; save: (input: Input) => Promise<Out>; securityHref: string }) {
  const t = makeT(words);
  const [state, setState] = React.useState(initial);
  const [enabled, setEnabled] = React.useState(initial.enabled);
  const [texts, setTexts] = React.useState<Record<AwayLang, string>>({ te: initial.texts.te ?? "", en: initial.texts.en ?? "", hi: initial.texts.hi ?? "", kn: initial.texts.kn ?? "" });
  const [error, setError] = React.useState<AwayReplyError | null>(null);
  const [done, setDone] = React.useState(false);
  const [busy, startSave] = React.useTransition();
  const go = (e: React.FormEvent) => {
    e.preventDefault();
    startSave(async () => {
      setError(null);
      setDone(false);
      const r = await save({ enabled, texts });
      if (r.ok) {
        setState(r.data);
        setEnabled(r.data.enabled);
        setDone(true);
      } else setError(r.error);
    });
  };
  return (
    <section className={`${surface} flex flex-col gap-3`} aria-labelledby="aw-h" data-part="away-reply">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h2 id="aw-h" className="text-lg font-semibold text-ink">{t("aw.title")}</h2>
        <span data-state={state.enabled ? "on" : "off"} className={`rounded-md px-3 py-1 text-xs font-semibold ${state.enabled ? "bg-green-bg text-green-text" : "bg-surface-2 text-muted"}`}>{t(state.enabled ? "ar.on" : "ar.off")}</span>
      </div>
      <p className="text-sm text-muted">{t("aw.what")}</p>
      {state.enabled ? <p className="text-sm text-ink" data-part="away-reply-today">{t("aw.today", { n: state.sentToday, limit: state.dailyLimit })}</p> : null}
      <form className="flex flex-col gap-4" onSubmit={go}>
        <label className="flex min-h-11 items-center gap-3 text-[15px] font-semibold text-ink">
          <input type="checkbox" className="size-5 accent-ink" checked={enabled} disabled={!canEdit || busy} onChange={(e) => setEnabled(e.target.checked)} />
          {t("aw.switch")}
        </label>
        {AWAY_LANGS.map((l) => (
          <div key={l} className="flex flex-col">
            <label htmlFor={`aw-${l}`} className={fieldLabel}>
              {t("aw.box", { lang: NAMES[l] })}
            </label>
            <textarea
              id={`aw-${l}`}
              lang={l}
              rows={3}
              maxLength={AWAY_MAX}
              value={texts[l]}
              disabled={!canEdit || busy}
              placeholder={state.defaults[l]}
              onChange={(e) => setTexts((s) => ({ ...s, [l]: e.target.value }))}
              className={`${fieldInput} py-2`}
            />
            <span className={fieldHelp}>
              {texts[l] === "" && DRAFT.includes(l) ? `${t("aw.draft")} ` : ""}
              {t("aw.count", { n: texts[l].length, max: AWAY_MAX })}
            </span>
          </div>
        ))}
        <p className={fieldHelp}>{t("aw.empty")}</p>
        {canEdit ? (
          <div>
            <button type="submit" className={btnMain} disabled={busy}>
              {busy ? t("wls.saving") : t("wls.save")}
            </button>
          </div>
        ) : (
          <p className="text-sm text-muted">{t("ar.owneronly")}</p>
        )}
      </form>
      {error ? (
        <p role="alert" className={alertBox}>
          {t(`ar.err.${error === "invalid" ? "down" : error}` as "ar.err.down")}
          {error === "invalid" ? ` ${t("aw.err.invalid")}` : ""}
          {error === "mfa" ? (
            <>
              {" "}
              <a href={securityHref} className="font-semibold underline">
                {t("today.err.mfa.link")}
              </a>
            </>
          ) : null}
        </p>
      ) : null}
      {done ? <p role="status" className={okBox}>{t("aw.done")}</p> : null}
    </section>
  );
}
