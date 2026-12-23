// @vitest-environment node
import { describe, expect, it } from "vitest";

import { LANGS } from "@/i18n/lang";
import { ADDRESSES, LEGAL_TOKENS } from "@/lib/site/business";

import { fillLegal, languagesOf, legalDocument, type DocId } from "./documents";
import { PLACEHOLDER, type Block, type LegalText } from "./types";

const IDS: DocId[] = ["privacy", "terms", "data-deletion", "aup"];
const strings = (doc: LegalText): string[] => [doc.title, ...doc.intro, ...doc.sections.flatMap((s) => [s.title, ...s.blocks.flatMap((b: Block) => ("p" in b ? [b.p] : "ul" in b ? [...b.ul] : [...b.table.head, ...b.table.rows.flat()]))])];
const tokens = (s: string) => [...s.matchAll(/\{([a-z_]+)\}/g)].map((m) => m[1]).sort();
const shape = (doc: LegalText) => doc.sections.map((s) => ({ id: s.id, blocks: s.blocks.map((b) => ("p" in b ? "p" : "ul" in b ? `ul${b.ul.length}` : `table${b.table.head.length}x${b.table.rows.length}`)) }));

describe("the legal documents in four languages (job DB)", () => {
  it("every document exists in all four languages (owner, 9 Dec 2026); a Tamil visitor still gets English and the page says which language it is", () => {
    for (const id of IDS) {
      expect(languagesOf(id), id).toEqual(LANGS);
      expect(legalDocument(id, "te").lang, id).toBe("te");
      expect(legalDocument(id, "ta").lang, id).toBe("en");
    }
  });
  it.each(IDS)("%s: every language has the same sections, blocks, list lengths and table sizes as English, and the same {tokens} in each string", (id) => {
    const en = legalDocument(id, "en").doc;
    for (const lang of LANGS) {
      const { doc } = legalDocument(id, lang);
      expect(shape(doc), `${id}:${lang}`).toEqual(shape(en));
      const a = strings(en);
      const b = strings(doc);
      expect(b.length, `${id}:${lang}`).toBe(a.length);
      a.forEach((s, i) => expect(tokens(b[i]), `${id}:${lang}:${i}`).toEqual(tokens(s)));
    }
  });
  it.each(IDS)("%s: no missing fact left in any text, and only known {tokens}", (id) => {
    for (const lang of LANGS) {
      for (const s of strings(legalDocument(id, lang).doc)) {
        expect(s.match(PLACEHOLDER), `${id}:${lang}: ${s.slice(0, 60)}`).toBeNull();
        expect(s, `${id}:${lang}`).not.toMatch(/\[(CONFIRM|LEGAL REVIEW|[A-Z ]+)\]/);
        for (const t of tokens(s)) expect(["brand", "trial_days", "deletion_days", ...Object.keys(LEGAL_TOKENS)], `${id}:${lang}: {${t}}`).toContain(t);
      }
    }
  });
  it.each(["te", "hi", "kn"] as const)("%s: every document is written in that language's script, section by section", (lang) => {
    const script = { te: /[\u0C00-\u0C7F]/, hi: /[\u0900-\u097F]/, kn: /[\u0C80-\u0CFF]/ }[lang];
    for (const id of IDS) {
      const { doc } = legalDocument(id, lang);
      const all = strings(doc).join("\n");
      expect((all.match(new RegExp(script.source, "g")) ?? []).length, `${id}:${lang}`).toBeGreaterThan(all.length / 4);
      for (const s of strings(doc)) expect(s, `${id}:${lang}: ${s.slice(0, 40)}`).toMatch(script);
    }
  });
  it("a translation carries every number of its English line (days, hours, months, prices and limits are not lost or changed)", () => {
    const numbers = (text: string) => (text.replace(/\{[a-z_]+\}/g, "").match(/\d+/g) ?? []).sort();
    for (const id of IDS) {
      const en = strings(legalDocument(id, "en").doc);
      for (const lang of ["te", "hi", "kn"] as const) strings(legalDocument(id, lang).doc).forEach((s, i) => expect(numbers(s), `${id}:${lang}:${en[i].slice(0, 50)}`).toEqual(numbers(en[i])));
    }
  });
  it.each(IDS)("%s: names no assistant: it says 'our AI assistant', in every language (job DO)", (id) => {
    for (const lang of LANGS) expect(JSON.stringify(legalDocument(id, lang).doc), `${id}:${lang}`).not.toMatch(/\{assistant\}|your assistant|Agent OWL/);
  });
  it("fillLegal puts the facts of lib/site/business.ts into a text, and leaves an unknown {word} visible", () => {
    expect(fillLegal("Write to {privacy_email} within {grievance_days} days. {brand}. {nope}")).toBe(`Write to ${ADDRESSES.privacy} within 30 days. Stack19. {nope}`);
    expect(fillLegal("{request_days} and {grievance_days} and {withdrawal_hours}")).toBe("7 and 30 and 48");
  });
  it("the English texts carry the facts C1 gave (18 Nov): where it is stored, what is not kept, who to write to, how fast we answer; the terms carry the launch facts (pay per use, 30 days' notice, refunds, the data facts: 14 Dec 2026)", () => {
    const privacy = fillLegal(strings(legalDocument("privacy", "en").doc).join("\n"));
    for (const w of ["Privacy notice", "SODANAPALLI GOWTHAM REDDY", "privacy@stack19.com", "security@stack19.com", "Mumbai", "We do not store the sound of calls", "Stack19 does not keep them. We keep only the application status", "395 days", "12 months", "Say STOP in a message, or ask on a call not to be called again", "We do the same when someone calls while every line is busy", "within 48 hours", "within 7 days", "within 30 days", "within 48 hours", "Settings, then Privacy and data", "/data-deletion", "The assistant in Stack19 is an AI", "always the list in use", "Call businesses found by the Lead Finder", "the last three digits of the caller's number", "we also keep their full number, only so that your business can call them", "at most 14 days", "a scrambled, one-way form of their number (never the number itself)"]) expect(privacy.toLowerCase(), w).toContain(w.toLowerCase());
    const terms = fillLegal(strings(legalDocument("terms", "en").doc).join("\n"));
    expect(terms).not.toMatch(/early access/i);
    expect(terms).not.toMatch(/privacy review|Digital Personal Data Protection/i); // the DPDP review line ships after the owner signs the checklist
    for (const w of ["You pay per use", "counted in steps of 30 seconds", "Free credit", "It is never refunded", "unused paid credits are not refunded, except if we stop the service or charge you by mistake", "We can stop the service with 30 days' notice", "we have built and tested the tool", "backups are kept for 7 days", "in the United States our AI partner", "Our other voice partner, our phone service partner and Cashfree work in India", "no Lead Finder prospects", "does not store the sound of calls", "We do not sell it", "Mumbai", "Stack19 does not keep the file", "hello@stack19.com", "support@stack19.com", "privacy@stack19.com", "Indian law applies"]) expect(terms.toLowerCase(), w).toContain(w.toLowerCase());
    const deletion = fillLegal(strings(legalDocument("data-deletion", "en").doc).join("\n"));
    for (const w of ["Settings", "Privacy@stack19.com".toLowerCase(), "after 7 days", "delete your data within 7 days", "any other complaint about your data is answered within 30 days", "within 48 hours", "do not have to delete anything"]) expect(deletion.toLowerCase(), w).toContain(w.toLowerCase());
  });
  it("makes no claim the product cannot keep (compliant, certified, guarantee, a percentage)", async () => {
    const { FORBIDDEN_CLAIMS } = await import("@/i18n/strings/forbidden");
    for (const id of IDS) for (const lang of LANGS) for (const s of strings(legalDocument(id, lang).doc)) for (const [re, label] of FORBIDDEN_CLAIMS) expect(re.test(s), `${id}:${lang}:${label}: ${s.slice(0, 80)}`).toBe(false);
  });
});
