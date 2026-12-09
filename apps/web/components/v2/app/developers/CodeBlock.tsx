"use client";

import * as React from "react";

import { btnQuiet } from "../ui";
import { makeT, type Words } from "../words";

/**
 * A piece of code (developer-facing, English) with a Copy button. The words are the Copy / Copied of the signing-secret card (`dvh.secret.copy`, `dvh.secret.copied`). Nothing here holds a secret: the samples only name `YOUR_KEY`.
 */
export function CodeBlock({ code, words, part = "dev-code" }: { code: string; words: Words; part?: string }) {
  const t = makeT(words);
  const [copied, setCopied] = React.useState(false);
  return (
    <div className="flex flex-col gap-2" data-part={part}>
      <pre lang="en" className="m-0 max-w-full overflow-x-auto rounded-xl border border-line px-3.5 py-3 font-mono text-[14px] leading-[1.55] text-ink">
        <code>{code}</code>
      </pre>
      <button
        type="button"
        className={`${btnQuiet} self-start`}
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(code);
            setCopied(true);
          } catch {
            setCopied(false);
          }
        }}
      >
        {copied ? t("dvh.secret.copied") : t("dvh.secret.copy")}
      </button>
    </div>
  );
}
