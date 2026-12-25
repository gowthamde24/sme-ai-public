import { TELL_KINDS } from "@/lib/jobs/tell";
import { shown, textIn, type JobTemplate, type NewJobSheetData } from "@/lib/jobs/templates";

/**
 * Example sentences for "Tell your assistant what to do" and "Start a job" (gap 6 of reports/outpero-gaps-25dec.md): the sentences the shop's OWN business type's job templates carry (`ask`, "the sentence that starts the job exactly as if
 * the owner had typed it"), read from the New job sheet's one read, so a clinic sees clinic jobs and a saree shop sees saree jobs. This code names no business type. Only what the tools can really do is offered: a template the sheet hides
 * (payment reminders are later), one of the kind nothing starts (`custom`), the Lead finder (not offered at launch) or one tied to a festival season is never an example, and a kind that "Tell your assistant" does not read is left out.
 */
const OFFERED = new Set<string>(TELL_KINDS.filter((k) => k !== "researcher"));

const usable = (t: JobTemplate): boolean => OFFERED.has(t.kind) && t.season === "none" && t.ask.en.trim() !== "";

/**
 * Up to `max` sentences, in the person's language (English where the data has no text in it): the popular ones first, and one of each kind before a second of any kind (so the examples are not all follow-ups). `[]` = nothing readable
 * (the screen then shows its one neutral line). No placeholder is ever left in a sentence, and a sentence is never shown twice.
 */
export function jobIdeasFrom(data: Pick<NewJobSheetData, "own"> | null | undefined, lang: string, max = 3): string[] {
  if (!data) return [];
  const all = shown(data.own).filter(usable);
  const ranked = [...all.filter((t) => t.popular), ...all.filter((t) => !t.popular)];
  const picked: JobTemplate[] = [];
  const kinds = new Set<string>();
  for (const t of ranked) {
    if (kinds.has(t.kind)) continue;
    kinds.add(t.kind);
    picked.push(t);
  }
  for (const t of ranked) if (!picked.includes(t)) picked.push(t);
  const out: string[] = [];
  for (const t of picked) {
    const text = textIn(t.ask, lang).trim();
    if (text === "" || /[{}]/.test(text) || out.includes(text)) continue;
    out.push(text);
    if (out.length === max) break;
  }
  return out;
}
