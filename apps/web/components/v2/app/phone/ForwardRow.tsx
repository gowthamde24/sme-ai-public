import { ChevronDown } from "lucide-react";

import { cardBox } from "../Card";
import { makeT, type Words } from "../words";
import { Forwarding } from "./Forwarding";

/** "Keep your business number too" as ONE closed row (owner, 27 Dec 2026): pressed, it opens the phone company and its code. A native <details>: Enter and Space work, a screen reader says expanded or collapsed. */
export function ForwardRow({ words, number }: { words: Words; number: string }) {
  const t = makeT(words);
  return (
    <section data-part="forward-card" className={`${cardBox} py-2!`}>
      <details className="group">
        <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-3 [&::-webkit-details-marker]:hidden">
          <h2 className="m-0 min-w-0 font-display text-[17px] font-extrabold text-ink">{t("nrow.forward")}</h2>
          <ChevronDown aria-hidden="true" className="size-4 shrink-0 text-muted transition-transform group-open:rotate-180 motion-reduce:transition-none" />
        </summary>
        <p className="m-0 mt-1 text-[15px] text-muted">{t("pick.s3.body")}</p>
        <Forwarding words={words} number={number} idPrefix="fwd" />
      </details>
    </section>
  );
}
