import { ChevronDown } from "lucide-react";
import type { ReactNode } from "react";

import { jobCard, jobH2 } from "./types";

/** A card of the job page that is closed until somebody opens it (planner, 25 Dec 2026: the page was several phone screens long). Its title says what is inside, with how many; the keyboard and the screen reader open it as any `details`. */
export function Fold({ part, title, count = 0, children }: { part: string; title: string; count?: number; children: ReactNode }) {
  return (
    <details data-part={part} className={`${jobCard} group`}>
      <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-3 [&::-webkit-details-marker]:hidden">
        <h2 className={jobH2}>
          {title}
          {count > 0 ? <span className="ml-2 font-sans text-[15px] font-normal text-muted">{count}</span> : null}
        </h2>
        <ChevronDown aria-hidden="true" className="size-5 shrink-0 text-muted transition-transform group-open:rotate-180" />
      </summary>
      {children}
    </details>
  );
}
