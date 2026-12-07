import { Fragment, type ReactNode } from "react";

import type { SiteLang } from "@/i18n/lang";
import { legalT } from "@/i18n/legal";
import { fillLegal, legalDocument, legalLang, LEGAL_ENGLISH_ONLY_TA, type DocId } from "@/lib/legal/documents";
import { DRAFT_DOC_IDS, LEGAL_IS_DRAFT, LEGAL_UPDATED, LEGAL_VERSION, PAGE_REVISIONS } from "@/lib/legal/version";
import { PLACEHOLDER, type Block } from "@/lib/legal/types";

/** The day of the last change, written in the visitor's language ("24 October 2026"). UTC, so the day does not move with the server's clock. */
export function updatedOn(iso: string, lang: SiteLang): string {
  return new Intl.DateTimeFormat(`${lang}-IN`, { dateStyle: "long", timeZone: "UTC" }).format(new Date(`${iso}T00:00:00Z`));
}

/** A text with {brand} and the other {tokens} filled (lib/legal/documents.ts) and any [PLACEHOLDER] drawn highlighted (a missing fact must not be missed; no text has one today). */
export function Rich({ text }: { text: string }): ReactNode {
  const filled = fillLegal(text);
  const parts: ReactNode[] = [];
  let last = 0;
  for (const m of filled.matchAll(PLACEHOLDER)) {
    const at = m.index ?? 0;
    if (at > last) parts.push(filled.slice(last, at));
    parts.push(
      <mark key={at} data-placeholder="" className="rounded bg-amber-bg px-1 font-semibold text-amber-text">
        {m[0]}
      </mark>,
    );
    last = at + m[0].length;
  }
  if (last < filled.length) parts.push(filled.slice(last));
  return parts;
}

function BlockView({ block, label }: { block: Block; label: string }) {
  if ("p" in block) return <p className="mt-3 text-base leading-relaxed">{<Rich text={block.p} />}</p>;
  if ("ul" in block)
    return (
      <ul className="mt-3 list-disc space-y-2 pl-6 text-base leading-relaxed">
        {block.ul.map((li) => (
          <li key={li}>
            <Rich text={li} />
          </li>
        ))}
      </ul>
    );
  return (
    <div role="region" aria-label={label} tabIndex={0} className="mt-3 overflow-x-auto rounded-lg border border-line">
      <table className="w-full min-w-[34rem] border-collapse text-left text-base">
        <thead className="bg-surface-2">
          <tr>
            {block.table.head.map((h) => (
              <th key={h} scope="col" className="px-3 py-2 font-semibold">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {block.table.rows.map((row) => (
            <tr key={row[0]} className="border-t border-line align-top">
              {row.map((cell, i) =>
                i === 0 ? (
                  <th key={i} scope="row" className="px-3 py-2 font-semibold">
                    <Rich text={cell} />
                  </th>
                ) : (
                  <td key={i} className="px-3 py-2">
                    <Rich text={cell} />
                  </td>
                ),
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

type SummaryKey = "legal.sum.privacy.1" | "legal.sum.privacy.2" | "legal.sum.privacy.3" | "legal.sum.privacy.4" | "legal.sum.privacy.5" | "legal.sum.privacy.6" | "legal.sum.terms.1" | "legal.sum.terms.2" | "legal.sum.terms.3" | "legal.sum.terms.4" | "legal.sum.deletion.1" | "legal.sum.deletion.2" | "legal.sum.deletion.3";

/**
 * A legal page: the title, the version and the day it was last updated, the "Draft, pending legal review" banner (only while LEGAL_IS_DRAFT), a short plain-language summary in the visitor's language and the full text.
 * The full text is in the visitor's language where one exists (the Privacy Policy and the data-deletion page; a machine-written draft, said so in a note, the English text counts) and in English otherwise (the Terms; then the
 * summary note says the English text is the one that counts). Every block of text carries the `lang` of the text it holds.
 */
export function LegalDoc({ id, summaryKeys, lang: asked, extras }: { id: DocId; summaryKeys?: readonly SummaryKey[]; lang: SiteLang; /** Something drawn from live data, inserted after the FIRST block of a section by its id (the Privacy notice's list of processors comes from the API). */ extras?: Readonly<Record<string, ReactNode>> }) {
  const tamil = asked === "ta"; // no Tamil legal words are shipped: English everywhere, plus one Tamil line
  const lang = legalLang(asked);
  const t = legalT(lang);
  const { doc, lang: docLang } = legalDocument(id, lang);
  const translated = docLang !== "en";
  return (
    <article>
      {LEGAL_IS_DRAFT || DRAFT_DOC_IDS.includes(id) ? (
        <div role="note" data-legal="draft-banner" lang="en" className="mb-6 rounded-lg border border-edge bg-amber-bg px-4 py-3 text-base font-semibold text-amber-text">
          {legalT("en")("legal.draft.banner")}
        </div>
      ) : null}
      <h1 lang={docLang} className="font-display text-3xl font-bold leading-tight sm:text-4xl">
        {doc.title}
      </h1>
      <p lang={lang} className="mt-2 text-sm text-muted">
        {t("legal.version", { version: PAGE_REVISIONS[id] ?? LEGAL_VERSION })} · {t("legal.updated", { date: updatedOn(PAGE_REVISIONS[id] ?? LEGAL_UPDATED, lang) })}
      </p>
      {translated ? (
        <p role="note" data-legal="translated" lang={lang} className="mt-3 rounded-lg border border-line bg-surface-2 px-4 py-3 text-sm text-muted">
          {t("legal.translated.note")}
        </p>
      ) : null}

      {tamil ? (
        <p data-legal="english-only" lang="ta" className="mt-6 rounded-xl border border-line bg-surface p-5 text-base">
          {LEGAL_ENGLISH_ONLY_TA}
        </p>
      ) : summaryKeys ? (
        <section aria-labelledby="summary-h" lang={lang} className="mt-6 rounded-xl border border-line bg-surface p-5">
          <h2 id="summary-h" className="text-xl font-semibold">
            {t("legal.summary.title")}
          </h2>
          <ul className="mt-3 list-disc space-y-2 pl-6 text-base leading-relaxed">
            {summaryKeys.map((k) => (
              <li key={k}>{t(k)}</li>
            ))}
          </ul>
          {lang !== "en" && !translated ? <p className="mt-3 text-sm text-muted">{t("legal.summary.note")}</p> : null}
        </section>
      ) : null}

      <div lang={docLang}>
        {doc.intro.map((p) => (
          <p key={p} className="mt-6 text-base leading-relaxed">
            <Rich text={p} />
          </p>
        ))}
      </div>

      <nav aria-label={t("legal.toc")} lang={lang} className="mt-6">
        <h2 className="text-base font-semibold">{t("legal.toc")}</h2>
        <ol lang={docLang} className="mt-1 flex flex-wrap gap-x-4">
          {doc.sections.map((s) => (
            <li key={s.id}>
              <a href={`#${s.id}`} className="inline-flex min-h-11 items-center text-base font-medium text-brand-text hover:underline">
                <Rich text={s.title.replace(/^\d+\.\s*/, "")} />
              </a>
            </li>
          ))}
        </ol>
      </nav>

      <div lang={docLang}>
        {doc.sections.map((s) => (
          <section key={s.id} id={s.id} aria-labelledby={`${s.id}-h`} className="mt-8 scroll-mt-20">
            <h2 id={`${s.id}-h`} className="font-display text-2xl font-bold leading-snug">
              <Rich text={s.title} />
            </h2>
            {s.blocks.map((b, i) => (
              <Fragment key={i}>
                <BlockView block={b} label={fillLegal(s.title.replace(/^\d+\.\s*/, ""))} />
                {i === 0 && extras?.[s.id] ? <div lang={lang}>{extras[s.id]}</div> : null}
              </Fragment>
            ))}
          </section>
        ))}
      </div>
    </article>
  );
}
