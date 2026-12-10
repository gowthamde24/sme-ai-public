/**
 * Which two-sided sample call "How it talks" shows for a business type (10 Dec 2026): the type's own (`vc.cv.<pack>.*`), else the one of a close type (a coaching centre hears the school's, a dental clinic the clinic's), else the neutral default
 * (a question about services and prices: nobody "drops by"). Pure: `has(pack)` says whether the words file has samples for that pack.
 */
export const SAMPLE_ALIAS: Readonly<Record<string, string>> = {
  coaching: "education",
  online_courses: "education",
  preschool: "education",
  skills_training: "education",
  sports_academy: "education",
  arts_music: "education",
  dental: "clinic",
  physio_rehab: "clinic",
  diagnostics_lab: "clinic",
  vet_pet: "clinic",
};
export function sampleKeyOf(pack: string | null, has: (pack: string) => boolean): string {
  if (!pack) return "default";
  if (has(pack)) return pack;
  const alias = Object.hasOwn(SAMPLE_ALIAS, pack) ? SAMPLE_ALIAS[pack] : null;
  return alias !== null && has(alias) ? alias : "default";
}
