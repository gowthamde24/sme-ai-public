import { btnMain, okBox, warnBox } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { doorView, type DoorAnswer, type DoorState } from "@/lib/door/door";

type Words = Record<string, string | undefined>;
const w = (words: Words, k: string) => (words[k] ?? k).replaceAll("{brand}", BRAND_NAME);

/**
 * "Before you add your real customers" (the real-data door, owner 14 Dec 2026): on Leads, Add leads and Add one person while the workspace takes only made-up test people. The Owner ticks four statements (none pre-ticked,
 * all required) and presses "Add my real customers"; others are told only the Owner can; a workspace in special review gets the review sentence. Nothing when the door is open or not offered. Plain form: no script.
 */
export function RealDataDoor({ door, role, words, action, answer }: { door: DoorState | null; role: string; words: Words; action: (formData: FormData) => Promise<void>; answer: DoorAnswer | null }) {
  if (answer === "done") return <p role="status" id="door" className={okBox}>{w(words, "door.done")}</p>;
  const view = doorView(door, role);
  if (view === "hidden") return null;
  const said = answer && answer !== "need_all" ? <p role="alert" className="mt-2 text-sm font-medium text-red-text">{w(words, `door.ans.${answer}`)}</p> : null;
  if (view !== "ticks")
    return (
      <section id="door" aria-labelledby="door-title" className={warnBox}>
        <h2 id="door-title" className="m-0 text-base font-bold">{w(words, "door.title")}</h2>
        <p className="mt-1 mb-0">{w(words, view === "review" ? "door.review" : view === "ask_owner" ? "door.ask_owner" : "door.ans.unavailable")}</p>
        {said}
      </section>
    );
  return (
    <section id="door" aria-labelledby="door-title" className="mt-4 rounded-lg border border-line bg-surface p-4">
      <h2 id="door-title" className="m-0 text-lg font-bold text-ink">{w(words, "door.title")}</h2>
      <p className="mt-1 text-sm text-muted">{w(words, "door.intro")}</p>
      <form action={action} className="mt-3 flex flex-col gap-3">
        {[1, 2, 3, 4].map((n) => (
          <label key={n} className="flex min-h-11 items-start gap-3 text-sm text-ink">
            <input type="checkbox" name={`s${n}`} value="yes" required className="mt-0.5 size-6 shrink-0 accent-brand-text" />
            <span>
              <b>{w(words, `door.s${n}.title`)}</b> {w(words, `door.s${n}`)}
            </span>
          </label>
        ))}
        {answer === "need_all" ? <p role="alert" className="m-0 text-sm font-medium text-red-text">{w(words, "door.ans.need_all")}</p> : said}
        <div>
          <button type="submit" className={btnMain}>{w(words, "door.button")}</button>
        </div>
      </form>
    </section>
  );
}
