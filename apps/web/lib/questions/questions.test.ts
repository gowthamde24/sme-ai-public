import { describe, expect, it } from "vitest";

import raw from "../../../../packages/contracts/questions/en.json";

import { QUESTIONS, fullAnswer, groupsWithQuestions, parseQuestions, questionBySlug, sentences } from "./questions";

describe("the questions file (one source for the site, Help and the assistant)", () => {
  it("is valid: unique slugs, known groups, a short answer of one or two sentences, related questions that exist, links into our own site", () => {
    expect(QUESTIONS.questions.length).toBeGreaterThan(0);
    for (const q of QUESTIONS.questions) {
      expect(sentences(q.short), q.slug).toBeGreaterThanOrEqual(1);
      expect(sentences(q.short), q.slug).toBeLessThanOrEqual(2);
      expect(q.link.href.startsWith("/"), q.slug).toBe(true);
    }
  });
  it("never states what C1 said is not true (15 Dec 2026): no GST on calls, no 'do-not-disturb list' promise, no shared test line, no fixed free amount", () => {
    const all = QUESTIONS.questions.map(fullAnswer).join(" ");
    expect(all).not.toMatch(/plus GST|GST on (each|every) (call|minute)/i);
    expect(all).not.toMatch(/do-not-disturb list|DND list/i);
    expect(all).not.toMatch(/shared line/i);
    expect(all).not.toMatch(/₹(30|50) (free|credit)/i);
    expect(all).not.toMatch(/fully compliant/i);
  });
  it("refuses a broken file: a duplicate slug, an unknown group, three sentences, a missing related question, an outside link", () => {
    const base = raw as { groups: unknown[]; questions: Record<string, unknown>[] };
    const one = base.questions[0];
    const breaks = [
      { ...base, questions: [one, one] },
      { ...base, questions: [{ ...one, group: "nope" }] },
      { ...base, questions: [{ ...one, related: [], short: "One. Two. Three." }] },
      { ...base, questions: [{ ...one, related: ["no-such-question"] }] },
      { ...base, questions: [{ ...one, related: [], link: { label: "x", href: "https://example.com" } }] },
    ];
    for (const b of breaks) expect(() => parseQuestions({ ...b, version: "x" })).toThrow();
  });
  it("lists only the groups that have questions, and finds a question by its slug", () => {
    expect(groupsWithQuestions().every((g) => g.questions.length > 0)).toBe(true);
    expect(questionBySlug("can-i-delete-my-data")?.link.href).toBe("/data-deletion");
    expect(questionBySlug("nope")).toBeNull();
    expect(sentences("Calls are ₹5. GST is added when you buy credits.")).toBe(2);
  });
});
