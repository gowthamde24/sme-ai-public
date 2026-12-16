"use client";

import * as React from "react";

import { btnQuiet } from "../ui";

type Line = { lang: string; text: string };
export type ConsentLineWords = { title: string; hint: string; copy: string; copied: string; langs: Record<string, string> };

/**
 * "The line for your form" (owner, 15 Dec 2026): the exact consent sentence, with the business's own name, ready to copy, in each language we have it in. The business puts it next to the
 * tick box on its own form (never ticked for the person). The same words and version are what the API stores with each enquiry.
 */
export function ConsentLine({ lines, words }: { lines: Line[]; words: ConsentLineWords }) {
  const [copied, setCopied] = React.useState<string | null>(null);
  if (lines.length === 0) return null;
  return (
    <section data-part="consent-line" className="border-y border-line py-3">
      <h3 className="m-0 text-[15px] font-semibold text-ink">{words.title}</h3>
      <p className="mt-1 mb-2 text-sm text-muted">{words.hint}</p>
      <ul className="m-0 flex list-none flex-col gap-2 p-0">
        {lines.map((l) => (
          <li key={l.lang} data-lang={l.lang} className="flex flex-wrap items-center gap-3">
            {lines.length > 1 ? <span className="text-sm font-semibold text-muted">{words.langs[l.lang] ?? l.lang}</span> : null}
            <q lang={l.lang} className="min-w-0 flex-1 text-[15px] text-ink">{l.text}</q>
            <button
              type="button"
              className={btnQuiet}
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(l.text);
                  setCopied(l.lang);
                } catch {
                  setCopied(null);
                }
              }}
            >
              {copied === l.lang ? words.copied : words.copy}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
