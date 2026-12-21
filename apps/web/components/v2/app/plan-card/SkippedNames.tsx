import { skipKey, type SkippedPerson } from "@/lib/tasks/call-plan";

/** The people a plan leaves out, each with the reason in words (at most the ten the API sent). */
export function SkippedNames({ people, t }: { people: readonly SkippedPerson[]; t: (key: string) => string }) {
  return (
    <ul className="m-0 mt-1 list-disc pl-5 text-sm text-muted">
      {people.map((p, i) => (
        <li key={i} className="[overflow-wrap:anywhere]">
          {p.name}
          {p.reason ? `: ${t(skipKey(p.reason))}` : null}
        </li>
      ))}
    </ul>
  );
}
