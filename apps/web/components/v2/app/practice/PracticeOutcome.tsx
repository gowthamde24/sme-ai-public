/**
 * What a REAL call would have done with what was just said in a practice call (C1's docs/contracts/practice-call.md, `practice_outcome`): nothing is saved in practice, so one plain line says it.
 * `yes`: the number would go on the do-not-call list; `unsure`: it would go on the list for the owner to check.
 */
export function PracticeOutcome({ outcome, words, prefix }: { outcome: "yes" | "unsure" | null | undefined; /** the words under `<prefix>.yes` and `<prefix>.unsure` */ words: (key: string) => string; prefix: "tv6.talk.outcome" | "tt.voice.outcome" }) {
  if (!outcome) return null;
  return (
    <p role="status" data-part="practice-outcome" data-outcome={outcome} className="m-0 rounded-lg border border-line bg-surface-2 px-3 py-2 text-sm font-semibold text-ink">
      {words(`${prefix}.${outcome}`)}
    </p>
  );
}
