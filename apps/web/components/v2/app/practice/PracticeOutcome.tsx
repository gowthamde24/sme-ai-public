import type { PracticeFollowUp } from "@/lib/browser-voice/protocol";

/**
 * What a REAL call would have done with what was just said in a practice call (C1's practice-call and follow-up contracts, `practice_outcome`): nothing is saved in practice, so plain lines say it.
 * Not being called: `yes` the number would go on the do-not-call list; `unsure` it would go there for the owner to check. A to-do: call back, or answer a question, naming who the assistant would name.
 */
export function PracticeOutcome({ outcome, followUp = null, words, prefix }: { outcome: "yes" | "unsure" | null | undefined; followUp?: PracticeFollowUp | null; /** the words under `<prefix>.<key>` */ words: (key: string) => string; prefix: "tv6.talk.outcome" | "tt.voice.outcome" }) {
  if (!outcome && !followUp) return null;
  const line = "m-0 rounded-lg border border-line bg-surface-2 px-3 py-2 text-sm font-semibold text-ink";
  const who = followUp ? (followUp.who === "owner" || followUp.who === "team" ? words(`${prefix}.who.${followUp.who}`) : followUp.who) : "";
  return (
    <div className="flex flex-col gap-2">
      {outcome ? (
        <p role="status" data-part="practice-outcome" data-outcome={outcome} className={line}>
          {words(`${prefix}.${outcome}`)}
        </p>
      ) : null}
      {followUp ? (
        <p role="status" data-part="practice-follow-up" data-why={followUp.why} className={line}>
          {words(`${prefix}.follow.${followUp.why}`).replace("{who}", () => who)}
        </p>
      ) : null}
    </div>
  );
}
