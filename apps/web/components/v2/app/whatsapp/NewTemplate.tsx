"use client";

import * as React from "react";

import { BLANK, BODY_MAX, NAME_MAX, NEW_TEMPLATE_CATEGORIES, NEW_TEMPLATE_LANGUAGES, bodyProblem, nameProblem, tidyName, type NewTemplateCategory, type NewTemplateLanguage } from "@/lib/templates/new-template";
import type { Template } from "@/lib/api/whatsapp";

import { cardBox } from "../Card";
import { FailureNote } from "../cc/FailureNote";
import { errorLine, type Failed } from "../cc/kit";
import { fieldInput, fieldLabel, fieldTextarea } from "../ui";
import { makeT, type Words } from "../words";
import type { TemplateActions } from "./wa-types";

const btn = "inline-flex min-h-11 items-center justify-center rounded-lg border border-line bg-surface px-3.5 text-sm font-semibold text-ink hover:bg-surface-2 disabled:opacity-60";
const btnPrimary = "inline-flex min-h-11 items-center justify-center rounded-lg bg-brand px-4 text-sm font-bold text-on-brand disabled:opacity-60";
const hint = "m-0 mt-1.5 text-sm text-muted";

/**
 * "New template" (30 Nov 2026): name, language, category and the message, saved as a DRAFT. Nothing goes to WhatsApp from here: the draft's own "Submit to WhatsApp" button does that, after a question.
 * WhatsApp's main rules are said under the fields, and the form's own checks are shown when Save is pressed. What was typed stays when a save fails.
 */
export function NewTemplate({ words, taken, create, onSaved }: { words: Words; taken: readonly { name: string; language: string }[]; create: NonNullable<TemplateActions["create"]>; onSaved: (saved: Template) => void }) {
  const t = makeT(words);
  const uid = React.useId();
  const [open, setOpen] = React.useState(false);
  const [id, setId] = React.useState("");
  const [name, setName] = React.useState("");
  const [language, setLanguage] = React.useState<NewTemplateLanguage>("en");
  const [category, setCategory] = React.useState<NewTemplateCategory>("utility");
  const [body, setBody] = React.useState("");
  const [tried, setTried] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [failure, setFailure] = React.useState<Failed | null>(null);
  const box = React.useRef<HTMLTextAreaElement>(null);

  const wrongName = nameProblem(name, language, taken);
  const wrongBody = bodyProblem(body);
  const nameError = wrongName && (tried || (name !== "" && wrongName === "name_shape")) ? t(`wa.tpl.new.err.${wrongName}`) : null;
  const bodyError = wrongBody && tried ? t(`wa.tpl.new.err.${wrongBody}`) : null;

  const insertBlank = () => {
    const el = box.current;
    const at = el?.selectionStart ?? body.length;
    const end = el?.selectionEnd ?? at;
    setBody(`${body.slice(0, at)}${BLANK}${body.slice(end)}`);
    el?.focus();
  };
  async function save(event: React.FormEvent) {
    event.preventDefault();
    setTried(true);
    setFailure(null);
    if (wrongName || wrongBody || busy) return;
    setBusy(true);
    const r = await create({ id, name, language, category, body: body.trim() }).catch((): Failed => ({ ok: false, kind: "unavailable", error: t("today.err.generic") }));
    setBusy(false);
    if (!r.ok) return setFailure(r);
    const saved = r.data.templates[0];
    setOpen(false);
    setName("");
    setBody("");
    setTried(false);
    if (saved) onSaved(saved);
  }

  if (!open)
    return (
      <p className="m-0">
        {/* the id is made when the form opens, so saving the same form twice is one template */}
        <button type="button" className={btnPrimary} data-part="new-template" onClick={() => (setId(crypto.randomUUID()), setFailure(null), setOpen(true))}>
          {t("wa.tpl.new.open")}
        </button>
      </p>
    );
  return (
    <form onSubmit={(e) => void save(e)} noValidate aria-labelledby={`${uid}-h`} data-part="new-template-form" className={`${cardBox} flex min-w-0 flex-col gap-4`}>
      <h2 id={`${uid}-h`} className="m-0 font-display text-[17px] font-extrabold text-ink">
        {t("wa.tpl.new.title")}
      </h2>
      <div>
        <label htmlFor={`${uid}-name`} className={fieldLabel}>
          {t("wa.tpl.new.name")}
        </label>
        <input id={`${uid}-name`} className={`${fieldInput} font-mono`} value={name} maxLength={NAME_MAX} autoComplete="off" autoCapitalize="none" spellCheck={false} placeholder="order_ready" aria-invalid={nameError ? true : undefined} aria-describedby={`${uid}-name-h`} onChange={(e) => setName(tidyName(e.target.value))} />
        <p id={`${uid}-name-h`} className={hint}>
          {t("wa.tpl.new.name.hint")}
        </p>
        {nameError ? (
          <p role="alert" className={errorLine}>
            {nameError}
          </p>
        ) : null}
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label htmlFor={`${uid}-lang`} className={fieldLabel}>
            {t("wa.tpl.new.language")}
          </label>
          <select id={`${uid}-lang`} className={fieldInput} value={language} onChange={(e) => setLanguage(e.target.value as NewTemplateLanguage)}>
            {NEW_TEMPLATE_LANGUAGES.map((l) => (
              <option key={l} value={l}>
                {t(`today.lang.${l}`)}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor={`${uid}-cat`} className={fieldLabel}>
            {t("wa.tpl.new.category")}
          </label>
          <select id={`${uid}-cat`} className={fieldInput} value={category} aria-describedby={`${uid}-cat-h`} onChange={(e) => setCategory(e.target.value as NewTemplateCategory)}>
            {NEW_TEMPLATE_CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {t(`wa.tpl.new.category.${c}`)}
              </option>
            ))}
          </select>
          <p id={`${uid}-cat-h`} className={hint}>
            {t(`wa.tpl.new.category.${category}.hint`)}
          </p>
        </div>
      </div>
      <div>
        <label htmlFor={`${uid}-body`} className={fieldLabel}>
          {t("wa.tpl.new.body")}
        </label>
        <textarea id={`${uid}-body`} ref={box} rows={5} maxLength={BODY_MAX} className={fieldTextarea} value={body} aria-invalid={bodyError ? true : undefined} aria-describedby={`${uid}-body-h`} onChange={(e) => setBody(e.target.value)} />
        <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2">
          <button type="button" className={btn} onClick={insertBlank} data-part="insert-blank">
            {t("wa.tpl.new.insert")}
          </button>
          <span className="text-sm tabular-nums text-muted">{`${body.length} / ${BODY_MAX}`}</span>
        </div>
        <p id={`${uid}-body-h`} className={hint}>
          {t("wa.tpl.new.body.hint")}
        </p>
        {bodyError ? (
          <p role="alert" className={errorLine}>
            {bodyError}
          </p>
        ) : null}
      </div>
      <p className="m-0 text-sm text-muted">{t("wa.tpl.new.review")}</p>
      <FailureNote failure={failure} words={words} own={(code) => (code === "name_used" || code === "template_state" ? (failure?.error ?? null) : null)} />
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className={btnPrimary} disabled={busy}>
          {busy ? t("dta.btn.working") : t("wa.tpl.new.save")}
        </button>
        <button type="button" className={btn} disabled={busy} onClick={() => setOpen(false)}>
          {t("wa.tpl.cancel")}
        </button>
      </div>
    </form>
  );
}
