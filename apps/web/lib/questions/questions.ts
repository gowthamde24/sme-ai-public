import raw from "../../../../packages/contracts/questions/en.json";

/**
 * Stack19's questions and answers (owner, 15 Dec 2026): ONE source, packages/contracts/questions/en.json, for the public /questions pages, the in-app Help and the assistant (C1 reads the same file).
 * Every question has a slug (its own page), a group, a SHORT answer of at most two sentences that answers it on its own, details, related questions and one link into the product.
 * Checked here when the module loads (a broken file fails the build's tests, never a page).
 */
export type QuestionGroup = { id: string; title: string; line: string };
export type Question = { slug: string; group: string; q: string; short: string; details: string[]; related: string[]; link: { label: string; href: string } };
export type Questions = { version: string; groups: QuestionGroup[]; questions: Question[] };

const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+){1,12}$/;
/** Sentences end with . ? or ! followed by a space or the end (a ₹ amount such as "₹5." is not counted twice). */
export const sentences = (text: string): number => (text.trim().match(/[.?!](?=\s|$)/g) ?? []).length;

export function parseQuestions(json: unknown): Questions {
  const bad = (what: string): never => {
    throw new Error(`questions file: ${what}`);
  };
  const x = (typeof json === "object" && json !== null ? json : bad("not an object")) as Record<string, unknown>;
  const groups = (Array.isArray(x.groups) ? x.groups : bad("groups")) as QuestionGroup[];
  const ids = new Set(groups.map((g) => (typeof g.id === "string" && typeof g.title === "string" && typeof g.line === "string" ? g.id : bad("a group"))));
  const qs = (Array.isArray(x.questions) ? x.questions : bad("questions")) as Question[];
  const slugs = new Set<string>();
  for (const q of qs) {
    if (typeof q.slug !== "string" || !SLUG.test(q.slug) || slugs.has(q.slug)) bad(`slug ${String(q.slug)}`);
    slugs.add(q.slug);
    if (!ids.has(q.group)) bad(`group of ${q.slug}`);
    if (typeof q.q !== "string" || q.q.length < 8 || q.q.length > 120 || !q.q.endsWith("?")) bad(`question of ${q.slug}`);
    if (typeof q.short !== "string" || q.short.length > 360 || sentences(q.short) < 1 || sentences(q.short) > 2) bad(`short answer of ${q.slug} (one or two sentences)`);
    if (!Array.isArray(q.details) || q.details.some((d) => typeof d !== "string" || d.length === 0 || d.length > 600)) bad(`details of ${q.slug}`);
    if (!q.link || typeof q.link.label !== "string" || typeof q.link.href !== "string" || !q.link.href.startsWith("/")) bad(`link of ${q.slug}`);
  }
  for (const q of qs) if (!Array.isArray(q.related) || q.related.some((r) => !slugs.has(r) || r === q.slug)) bad(`related of ${q.slug}`);
  return {
    version: typeof x.version === "string" ? x.version : bad("version"),
    groups: groups.map(({ id, title, line }) => ({ id, title, line })),
    questions: qs.map(({ slug, group, q, short, details, related, link }) => ({ slug, group, q, short, details, related, link: { label: link.label, href: link.href } })),
  };
}

export const QUESTIONS: Questions = parseQuestions(raw);
export const questionPath = (slug: string): string => `/questions/${slug}`;
export const questionBySlug = (slug: string): Question | null => QUESTIONS.questions.find((q) => q.slug === slug) ?? null;
/** The groups that have at least one question, in the file's order, each with its questions. */
export const groupsWithQuestions = (): { group: QuestionGroup; questions: Question[] }[] =>
  QUESTIONS.groups.map((group) => ({ group, questions: QUESTIONS.questions.filter((q) => q.group === group.id) })).filter((g) => g.questions.length > 0);
/** The whole answer as plain text (for search engines' FAQ data, the assistant and Help). */
export const fullAnswer = (q: Question): string => [q.short, ...q.details].join(" ");
