import type { ReactNode } from "react";

export type Tone = "green" | "amber" | "red" | "grey";
const TONE: Record<Tone, string> = { green: "bg-green-bg text-green-text", amber: "bg-amber-bg text-amber-text", red: "bg-red-bg text-red-text", grey: "bg-surface-2 text-muted" };

/** Where a number stands, as a dot and a word (the shape of ds/StatusPill, which is for calls and leads). The colour is never the only sign. */
export function Badge({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span data-part="badge" data-tone={tone} className={`inline-flex h-7 items-center gap-1.5 whitespace-nowrap rounded-md px-2.5 text-sm font-semibold ${TONE[tone]}`}>
      <span aria-hidden="true" className="size-2 rounded-full bg-current" />
      {children}
    </span>
  );
}
