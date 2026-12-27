"use client";

import { ChevronDown } from "lucide-react";
import * as React from "react";

import { quietButton } from "@/components/v2/quiet-button";

import { copyToClipboard } from "../lead-desk/CopyBox";

/** The foot of a number's card: "Copy number" and, when there is something in it, "More" (the rarely used actions, closed until it is pressed). */
export function CardFoot({ number, words, children }: { number: string; words: { copy: string; copied: string; failed: string; more: string }; children?: React.ReactNode }) {
  const [said, setSaid] = React.useState<boolean | null>(null);
  const [open, setOpen] = React.useState(false);
  const id = React.useId();
  return (
    <>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <button type="button" data-part="copy-number" className={quietButton} onClick={() => void copyToClipboard(number).then(setSaid)}>
          {said ? words.copied : words.copy} <span className="sr-only">{number}</span>
        </button>
        {children ? (
          <button type="button" data-part="card-more" aria-expanded={open} aria-controls={id} className={quietButton} onClick={() => setOpen(!open)}>
            {words.more} <span className="sr-only">{number}</span>
            <ChevronDown aria-hidden="true" className={`size-4 transition-transform motion-reduce:transition-none ${open ? "rotate-180" : ""}`} />
          </button>
        ) : null}
        <span role="status" className="sr-only">
          {said ? words.copied : ""}
        </span>
      </div>
      {said === false ? (
        <p role="alert" className="m-0 mt-2 text-sm text-red-text">
          {words.failed}
        </p>
      ) : null}
      {children ? (
        <div id={id} hidden={!open} data-part="card-more-part" className="mt-4 border-t border-line">
          {children}
        </div>
      ) : null}
    </>
  );
}
