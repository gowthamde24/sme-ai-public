"use client";

import { Plus } from "lucide-react";
import * as React from "react";

import type { Template } from "@/lib/api/whatsapp";
import { EXAMPLES, type Example } from "@/lib/templates/examples";
import { BLANKS, fillBlanks } from "@/lib/templates/message-blanks";
import { BODY_MAX, NAME_MAX, NEW_TEMPLATE_CATEGORIES, NEW_TEMPLATE_LANGUAGES, REPAIR_WORDS, bodyProblem, freeName, likelyCategory, nameProblem, repairBody, tidyName, type BodyProblem, type NewTemplateCategory, type NewTemplateLanguage } from "@/lib/templates/new-template";

import { cardBox } from "../Card";
import { FailureNote } from "../cc/FailureNote";
import { errorLine, type Failed } from "../cc/kit";
import { fieldInput, fieldLabel } from "../ui";
import { makeT, type Words } from "../words";
import { blankWords } from "./BlankText";
import { PreviewBubble, PreviewFrame } from "./builder/PreviewFrame";
import { MessageBox, type MessageBoxHandle } from "./MessageBox";
import type { TemplateActions } from "./wa-types";

const btn = "inline-flex min-h-11 items-center justify-center gap-1.5 rounded-lg border border-edge bg-surface px-3.5 text-sm font-semibold text-ink hover:bg-surface-2 disabled:opacity-60";
const btnPrimary = "inline-flex min-h-11 items-center justify-center rounded-lg bg-brand px-4 text-sm font-bold text-on-brand disabled:opacity-60";
const hint = "m-0 mt-1.5 text-sm text-muted";

/** The words of each problem, and of the button that puts it right (null = only the person can). */
const SAID: Record<BodyProblem, { says: string; fix: string | null }> = {
  body_name: { says: "wa.tpl.nf.err.name", fix: "wa.tpl.nf.fix.name" },
  body_business: { says: "wa.tpl.nf.err.business", fix: "wa.tpl.nf.fix.business" },
  body_side: { says: "wa.tpl.nf.err.side", fix: "wa.tpl.nf.fix.side" },
  body_start: { says: "wa.tpl.nf.err.start", fix: "wa.tpl.nf.fix.words" },
  body_end: { says: "wa.tpl.nf.err.end", fix: "wa.tpl.nf.fix.words" },
  body_curly: { says: "wa.tpl.nf.err.curly", fix: "wa.tpl.nf.fix.remove" },
  body_chars: { says: "wa.tpl.nf.err.hidden", fix: "wa.tpl.nf.fix.remove" },
  body_short: { says: "wa.tpl.new.err.body_short", fix: null },
  body_long: { says: "wa.tpl.new.err.body_long", fix: null },
};

/**
 * "New template" (30 Nov 2026; made easy 29 Dec 2026): a ready example or the person's own words, saved as a DRAFT. Nothing goes to WhatsApp from here: the draft's own "Submit to WhatsApp" button does that, after a question.
 * Nobody sees {{1}}: what changes for each customer is put in with a button and shows as a coloured word. One thing at a time is said to be wrong, with a button that puts it right. The kind (offer or not) and the name are
 * proposed, and can be changed. What was typed stays when a save fails.
 */
export function NewTemplate({ words, taken, create, onSaved, business, lang = "en" }: { words: Words; taken: readonly { name: string; language: string }[]; create: NonNullable<TemplateActions["create"]>; onSaved: (saved: Template) => void; /** the business's name, for the preview */ business?: string; /** the language of the screen: the message starts in it */ lang?: string }) {
  const t = makeT(words);
  const uid = React.useId();
  const [open, setOpen] = React.useState(false);
  const [id, setId] = React.useState("");
  const [typedName, setTypedName] = React.useState<string | null>(null); // null = the proposed name
  const [language, setLanguage] = React.useState<NewTemplateLanguage>(NEW_TEMPLATE_LANGUAGES.find((l) => l === lang) ?? "en");
  const [picked, setPicked] = React.useState<NewTemplateCategory | null>(null); // null = the proposed kind
  const [body, setBody] = React.useState("");
  const [example, setExample] = React.useState<Example | null>(null);
  const [mine, setMine] = React.useState<string | null>(null); // the person's own words an example took the place of
  const [tried, setTried] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [failure, setFailure] = React.useState<Failed | null>(null);
  const box = React.useRef<MessageBoxHandle>(null);

  const blanks = blankWords(t);
  // an example may have the same name in each language (one message, several languages); the person's own message gets a name nobody has
  const name = typedName ?? freeName(example?.name ?? "my_message", new Set(taken.filter((x) => !example || x.language === language).map((x) => x.name)));
  const category = picked ?? likelyCategory(body);
  const wrongName = nameProblem(name, language, taken);
  const wrongBody = bodyProblem(body);
  const nameError = wrongName && (tried || (name !== "" && wrongName !== "name_empty")) ? t(`wa.tpl.new.err.${wrongName}`) : null;
  // an empty box is not a mistake until Save is pressed; from the first word on, the next thing to do is said
  const problem = wrongBody && (tried || body.trim() !== "") ? wrongBody : null;
  const said = problem ? SAID[problem] : null;
  const seen = fillBlanks(body.trim(), { 1: "Ravi", 2: business || blanks[2], 3: "Sat 09 Jan, 05:30 PM" });

  const write = (next: string) => {
    setBody(next);
    setMine(null);
  };
  const useExample = (x: Example) => {
    const own = body.trim() !== "" && !EXAMPLES.some((e) => NEW_TEMPLATE_LANGUAGES.some((l) => e[l] === body));
    if (own) setMine(body);
    setExample(x);
    setBody(x[language]);
    setPicked(null);
    setTried(false);
  };
  const speak = (next: NewTemplateLanguage) => {
    // an example nobody changed follows the language; the person's own words stay as they are
    if (example && body === example[language]) setBody(example[next]);
    setLanguage(next);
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
    setTypedName(null);
    setPicked(null);
    setExample(null);
    write("");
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
    <form onSubmit={(e) => void save(e)} noValidate aria-labelledby={`${uid}-h`} data-part="new-template-form" className={`${cardBox} flex min-w-0 flex-col gap-5`}>
      <h2 id={`${uid}-h`} className="m-0 font-display text-[17px] font-extrabold text-ink">
        {t("wa.tpl.new.title")}
      </h2>
      <div>
        <label htmlFor={`${uid}-lang`} className={fieldLabel}>
          {t("wa.tpl.new.language")}
        </label>
        <select id={`${uid}-lang`} className={`${fieldInput} sm:max-w-xs`} value={language} onChange={(e) => speak(e.target.value as NewTemplateLanguage)}>
          {NEW_TEMPLATE_LANGUAGES.map((l) => (
            <option key={l} value={l}>
              {t(`today.lang.${l}`)}
            </option>
          ))}
        </select>
      </div>
      <div role="group" aria-labelledby={`${uid}-ex`} data-part="examples">
        <p id={`${uid}-ex`} className={fieldLabel}>
          {t("wa.tpl.nf.ex.title")}
        </p>
        <div className="flex flex-wrap gap-2">
          {EXAMPLES.map((x) => (
            <button key={x.id} type="button" className={btn} data-example={x.id} onClick={() => useExample(x)}>
              {t(`wa.tpl.nf.ex.${x.id}`)}
            </button>
          ))}
          {mine !== null ? (
            <button type="button" className={btn} data-part="bring-back" onClick={() => (setExample(null), write(mine))}>
              {t("wa.tpl.nf.ex.back")}
            </button>
          ) : null}
        </div>
      </div>
      <div className="grid min-w-0 gap-5 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="min-w-0">
          <div role="group" aria-labelledby={`${uid}-tap`} data-part="blanks" className="mb-4">
            <p id={`${uid}-tap`} className={fieldLabel}>
              {t("wa.tpl.nf.tap")}
            </p>
            <div className="flex flex-wrap gap-2">
              {BLANKS.map((b) => (
                // the press does not take the focus from the box: the caret and the phone's keyboard stay where they are
                <button key={b} type="button" className={btn} data-insert={b} aria-describedby={b === 3 ? `${uid}-visit` : undefined} onMouseDown={(e) => e.preventDefault()} onClick={() => box.current?.insert(b)}>
                  <Plus aria-hidden="true" className="size-4" />
                  {blanks[b]}
                </button>
              ))}
            </div>
            <p id={`${uid}-visit`} className={hint}>
              {`${blanks[3]}: ${t("wa.tpl.nf.visit_note")}`}
            </p>
          </div>
          <label htmlFor={`${uid}-body`} className={fieldLabel}>
            {t("wa.tpl.new.body")}
          </label>
          <MessageBox ref={box} id={`${uid}-body`} value={body} onChange={write} words={blanks} lang={language} invalid={tried && wrongBody !== null} describedBy={`${uid}-body-e ${uid}-body-h`} />
          <div className="mt-1.5 flex items-start justify-between gap-3">
            <p id={`${uid}-body-h`} className="m-0 min-w-0 text-sm text-muted">
              {t("wa.tpl.nf.colour_note")}
            </p>
            <span data-part="count" className={`shrink-0 text-sm tabular-nums ${body.trim().length > BODY_MAX ? "font-semibold text-red-text" : "text-muted"}`}>{`${body.trim().length} / ${BODY_MAX}`}</span>
          </div>
          {example?.id === "closed" && body === example[language] ? (
            <p data-part="change-day" className="m-0 mt-2 text-sm font-semibold text-ink">
              {t("wa.tpl.nf.ex.closed.tip")}
            </p>
          ) : null}
          {/* always there, so a screen reader hears each new sentence */}
          <div id={`${uid}-body-e`} role="status" data-part="body-problem">
            {said && problem ? (
              <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg border border-edge bg-surface-2 px-3 py-2.5">
                <span className={`min-w-0 flex-1 basis-48 text-sm ${tried ? "font-semibold text-red-text" : "text-ink"}`}>{t(said.says)}</span>
                {said.fix ? (
                  <button type="button" className={btn} data-part="fix" data-problem={problem} onMouseDown={(e) => e.preventDefault()} onClick={() => write(repairBody(problem, body, language))}>
                    {t(said.fix, { words: problem === "body_start" ? REPAIR_WORDS[language].hello : REPAIR_WORDS[language].thanks })}
                  </button>
                ) : null}
              </div>
            ) : null}
          </div>
        </div>
        <div className="min-w-0" data-part="preview">
          <p className={fieldLabel}>{t("wa.tpl.nf.preview")}</p>
          <PreviewFrame lang={language} business={business || blanks[2]} t={t}>
            {seen ? (
              <PreviewBubble lang={language}>
                <p className="m-0 whitespace-pre-wrap [overflow-wrap:anywhere]">{seen}</p>
              </PreviewBubble>
            ) : (
              <PreviewBubble lang={lang}>
                <p className="m-0 text-[#54656f] dark:text-[#a9b6be]">{t("wa.tpl.nf.preview.empty")}</p>
              </PreviewBubble>
            )}
          </PreviewFrame>
          <p className={hint}>{t("wa.tpl.nf.polite")}</p>
        </div>
      </div>
      <fieldset className="m-0 min-w-0 border-0 p-0">
        <legend className={fieldLabel}>{t("wa.tpl.nf.kind")}</legend>
        <div className="grid gap-2 sm:grid-cols-2">
          {NEW_TEMPLATE_CATEGORIES.map((c) => (
            <label key={c} className={`flex min-h-11 cursor-pointer items-start gap-3 rounded-lg border bg-surface p-3 ${category === c ? "border-brand-edge" : "border-line"}`}>
              <input type="radio" name={`${uid}-kind`} value={c} checked={category === c} onChange={() => setPicked(c)} aria-describedby={`${uid}-kind-${c}`} className="mt-0.5 size-5 shrink-0 accent-brand-text" />
              <span className="min-w-0">
                <span className="block text-[15px] font-semibold text-ink">{t(`wa.tpl.nf.kind.${c}`)}</span>
                <span id={`${uid}-kind-${c}`} className="mt-0.5 block text-sm text-muted">
                  {t(`wa.tpl.new.category.${c}.hint`)}
                </span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      <div>
        <label htmlFor={`${uid}-name`} className={fieldLabel}>
          {t("wa.tpl.new.name")}
        </label>
        <input id={`${uid}-name`} className={`${fieldInput} font-mono sm:max-w-xs`} value={name} maxLength={NAME_MAX} autoComplete="off" autoCapitalize="none" spellCheck={false} placeholder="order_ready" aria-invalid={nameError ? true : undefined} aria-describedby={`${uid}-name-h`} onChange={(e) => setTypedName(tidyName(e.target.value))} />
        <p id={`${uid}-name-h`} className={hint}>
          {t("wa.tpl.new.name.hint")}
        </p>
        {nameError ? (
          <p role="alert" className={errorLine}>
            {nameError}
          </p>
        ) : null}
      </div>
      <p className="m-0 text-sm text-muted">{t("wa.tpl.nf.check")}</p>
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
