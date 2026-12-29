"use client";

import * as React from "react";

import type { Template } from "@/lib/api/whatsapp";
import { isAdded, SAVED_LANGUAGES, STARTER_LANGUAGES, STARTERS, starterName, type Starter } from "@/lib/templates/starters";

import { FailureNote } from "../cc/FailureNote";
import { type Failed } from "../cc/kit";
import { cardBox } from "../Card";
import { makeT, type Words } from "../words";
import { BlankText } from "./BlankText";
import { waSentence } from "./wa-model";
import type { TemplateActions } from "./wa-types";

const btn = "inline-flex min-h-11 items-center justify-center rounded-lg border border-line bg-surface px-3.5 text-sm font-semibold text-ink hover:bg-surface-2 disabled:opacity-60";

/**
 * "Ready-made messages" on the Templates page: four common messages (festival offer, new stock, visit reminder, payment reminder), each in Telugu, English, Hindi and Kannada. "Add" saves a Telugu and an English draft (marketing is English and Telugu only; the Hindi and Kannada text is shown, not saved), with the
 * same action as "New template"; nothing goes to WhatsApp until the owner sends them for approval. A message already added is not offered again. Drawn only where the person may create templates.
 */
export function StarterTemplates({ words, taken, create, onSaved }: { words: Words; taken: readonly { name: string; language: string }[]; create: NonNullable<TemplateActions["create"]>; onSaved: (saved: Template) => void }) {
  const t = makeT(words);
  const [busy, setBusy] = React.useState<string | null>(null);
  const [failure, setFailure] = React.useState<Failed | null>(null);
  const left = STARTERS.filter((s) => !isAdded(s, taken));
  if (left.length === 0) return null;
  const add = async (s: Starter) => {
    setBusy(s.id);
    setFailure(null);
    for (const language of SAVED_LANGUAGES) {
      // the id is made here, once for each message: pressing twice never makes two (the same id is the same template)
      const r = await create({ id: crypto.randomUUID(), name: starterName(s.id), language, category: s.category, body: s[language] }).catch((): Failed => ({ ok: false, kind: "unavailable", error: t("today.err.generic") }));
      if (!r.ok) {
        setFailure(r);
        break;
      }
      const saved = r.data.templates[0];
      if (saved) onSaved(saved);
    }
    setBusy(null);
  };
  return (
    <section className={`${cardBox} flex min-w-0 flex-col gap-3`} aria-labelledby="wa-starters-h" data-part="starter-templates">
      <div>
        <h2 id="wa-starters-h" className="m-0 font-display text-[17px] font-extrabold text-ink">{t("wa.tpl.st.title")}</h2>
        <p className="m-0 mt-1 text-[15px] text-muted">{t("wa.tpl.st.sub")}</p>
      </div>
      <ul className="m-0 flex list-none flex-col divide-y divide-line p-0">
        {left.map((s) => (
          <li key={s.id} data-starter={s.id} className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 py-3">
            <div className="min-w-0 flex-1">
              <p className="m-0 text-[16px] font-semibold text-ink">{t(`wa.tpl.st.${s.id}`)}</p>
              {STARTER_LANGUAGES.map((l) => (
                <p key={l} className="m-0 mt-1 text-[14px] text-muted" lang={l}>
                  <BlankText body={s[l]} t={t} />
                </p>
              ))}
            </div>
            <button type="button" className={btn} disabled={busy !== null} onClick={() => void add(s)} aria-label={`${t("wa.tpl.st.add")}: ${t(`wa.tpl.st.${s.id}`)}`}>
              {busy === s.id ? t("dta.btn.working") : t("wa.tpl.st.add")}
            </button>
          </li>
        ))}
      </ul>
      <FailureNote failure={failure} words={words} own={(code) => (code === "whatsapp_refused" && failure?.error ? failure.error : waSentence(code, t))} />
    </section>
  );
}
