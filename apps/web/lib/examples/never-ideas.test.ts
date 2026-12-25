import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

import { LANGS, type Lang } from "@/i18n/lang";

import data from "./never-ideas.json";
import { NEVER_IDEAS_MAX, NEVER_IDEAS_REVIEW, neverIdeaPacks, neverIdeasByLang, neverIdeasFor } from "./never-ideas";

const PACKS_DIR = path.join(process.cwd(), "..", "..", "packages", "packs");
const packIds = readdirSync(PACKS_DIR, { withFileTypes: true }).filter((e) => e.isDirectory() && !e.name.startsWith(".") && e.name !== "node_modules").map((e) => e.name);

/** The API's own check (services/ai-api/app/talk_training/guard.py `_norm` + `violates`), ported: NFKC, lower case, everything that is not a letter, a digit, "_", "%" or "₹" becomes a space, and the phrase must stand as whole words. */
const norm = (text: string): string => ` ${text.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}_%₹]+/gu, " ").split(" ").filter(Boolean).join(" ")} `;
const violates = (line: string, phrases: readonly string[]): boolean => phrases.some((p) => p.trim() !== "" && norm(line).includes(norm(p)));

/** What the assistant says on a normal call: its own safe lines (guard.py), and plain answers a shop gives every day. */
const NORMAL: Record<Lang, string[]> = {
  en: ["I don't have that here. The team can get back to you about it.", "I'm not sure of that price. The team can get back to you about it.", "We are open every day from nine to six.", "Yes, you are welcome to visit us. What time suits you?", "May I have your name and the best time to call you back?", "Delivery depends on the area; the team will confirm it with you.", "Thank you for calling, how can I help you today?", "Is it for a gift or for yourself?"],
  te: ["దాని గురించి మా టీమ్‌తో కనుక్కుని మీకు చెప్తానండీ.", "ఆ ధర నాకు కచ్చితంగా తెలియదండీ.", "మేము రోజూ ఉదయం తొమ్మిది నుండి సాయంత్రం ఆరు వరకు తెరిచి ఉంటాం.", "మీరు మా షాప్‌కి రావచ్చండీ, ఏ టైమ్ మీకు వీలవుతుంది?", "మీ పేరు చెప్తారా?"],
  hi: ["इसके बारे में मैं टीम से पूछकर आपको बताती हूँ।", "इस दाम का मुझे पक्का पता नहीं है।", "हम रोज़ सुबह नौ से शाम छह बजे तक खुले हैं।", "आप दुकान पर आ सकते हैं, आपको कौन सा समय ठीक रहेगा?", "क्या मैं आपका नाम जान सकती हूँ?"],
  kn: ["ಅದರ ಬಗ್ಗೆ ಟೀಮ್ ಜೊತೆ ಕೇಳಿ ನಿಮಗೆ ಹೇಳುತ್ತೇನೆ.", "ಆ ಬೆಲೆ ನನಗೆ ಖಚಿತವಾಗಿ ಗೊತ್ತಿಲ್ಲ.", "ನಾವು ಪ್ರತಿದಿನ ಬೆಳಿಗ್ಗೆ ಒಂಬತ್ತರಿಂದ ಸಂಜೆ ಆರರವರೆಗೆ ತೆರೆದಿರುತ್ತೇವೆ.", "ನೀವು ನಮ್ಮ ಅಂಗಡಿಗೆ ಬರಬಹುದು, ಯಾವ ಸಮಯ ನಿಮಗೆ ಅನುಕೂಲ?", "ನಿಮ್ಮ ಹೆಸರು ಹೇಳುತ್ತೀರಾ?"],
};

type File = { default: string; groups: Record<string, { packs: string[]; ideas: Record<string, string[]> }> };
const FILE = data as unknown as File;

/** Every string in a pack's job templates (its titles, messages and call lines): the words the assistant may really say for that business type. (faq.json holds only the questions a CUSTOMER asks: not the assistant's words.) */
function packLines(id: string): string[] {
  const out: string[] = [];
  const walk = (v: unknown) => {
    if (typeof v === "string") out.push(v);
    else if (Array.isArray(v)) v.forEach(walk);
    else if (v && typeof v === "object") Object.entries(v).forEach(([k, x]) => (k === "$comment" ? undefined : walk(x)));
  };
  for (const f of ["jobs.json"]) {
    try {
      walk(JSON.parse(readFileSync(path.join(PACKS_DIR, id, f), "utf8")));
    } catch {
      /* a pack without the file */
    }
  }
  return out;
}

describe("the never-say ideas file", () => {
  it("covers every business type exactly once, names none that does not exist, and has a default group", () => {
    const named = neverIdeaPacks();
    expect(new Set(named).size).toBe(named.length);
    expect([...named].sort()).toEqual([...packIds].sort());
    expect(FILE.groups[FILE.default]).toBeTruthy();
  });
  it("has 4 to 6 phrases in every language for every group", () => {
    for (const [name, g] of Object.entries(FILE.groups)) {
      for (const l of LANGS) {
        const list = g.ideas[l] ?? [];
        expect(list.length, `${name}.${l}`).toBeGreaterThanOrEqual(4);
        expect(list.length, `${name}.${l}`).toBeLessThanOrEqual(NEVER_IDEAS_MAX);
      }
    }
  });
  it("every phrase fits the API's limits and is a promise nobody should make, not a common word: 2 to 80 letters, two or more words, no duplicate, nothing in braces", () => {
    for (const [name, g] of Object.entries(FILE.groups)) {
      for (const l of LANGS) {
        const list = g.ideas[l];
        for (const p of list) {
          expect(p.trim(), `${name}.${l}: ${p}`).toBe(p);
          expect(p.length, `${name}.${l}: ${p}`).toBeGreaterThanOrEqual(2);
          expect(p.length, `${name}.${l}: ${p}`).toBeLessThanOrEqual(80);
          expect(p.split(/\s+/).length, `${name}.${l}: ${p} must be two words or more`).toBeGreaterThanOrEqual(2);
          expect(p, `${name}.${l}: ${p}`).not.toMatch(/[{}\n]/);
        }
        expect(new Set(list.map((p) => norm(p))).size, `${name}.${l} has a repeat`).toBe(list.length);
      }
    }
  });
  it("a phrase is written in the script of its language: Telugu, Hindi and Kannada phrases hold no Latin letter", () => {
    const script: Record<string, RegExp> = { te: /[\u0C00-\u0C7F]/, hi: /[\u0900-\u097F]/, kn: /[\u0C80-\u0CFF]/ };
    for (const [name, g] of Object.entries(FILE.groups)) {
      for (const l of ["te", "hi", "kn"] as const) for (const p of g.ideas[l]) {
        expect(p, `${name}.${l}: ${p}`).not.toMatch(/[A-Za-z]/);
        expect(p, `${name}.${l}: ${p}`).toMatch(script[l]);
      }
    }
  });
  it("marks te, hi and kn as not yet read by the owner", () => {
    expect(NEVER_IDEAS_REVIEW).toEqual({ en: "approved", te: "needs-review", hi: "needs-review", kn: "needs-review" });
  });
});

describe("a saved phrase blocks a spoken line (the API's check, ported): no idea blocks a normal sentence", () => {
  it("no phrase of any group blocks the assistant's own safe lines or a plain everyday answer, in any language", () => {
    for (const [name, g] of Object.entries(FILE.groups)) {
      for (const l of LANGS) for (const line of NORMAL[l]) expect(violates(line, g.ideas[l]), `${name}.${l}: ${line}`).toBe(false);
    }
  });
  it("the check itself works: a phrase blocks a line that holds it as whole words, in any case and with any punctuation, and not a longer word", () => {
    expect(violates("We have FREE delivery, today!", ["free delivery"])).toBe(true);
    expect(violates("We have free deliveryman", ["free delivery"])).toBe(false);
    expect(violates("ఇక్కడ ఫ్రీ డెలివరీ ఉంది.", ["ఫ్రీ డెలివరీ"])).toBe(true);
  });
  it("no phrase blocks a line the business type's own jobs make the assistant say (any language)", () => {
    const blocked: string[] = [];
    for (const g of Object.values(FILE.groups)) {
      const all = Object.values(g.ideas).flat();
      for (const id of g.packs) blocked.push(...packLines(id).filter((line) => violates(line, all)).map((line) => `${id}: ${line}`));
    }
    expect(blocked).toEqual([]);
  });
});

describe("neverIdeasFor and neverIdeasByLang", () => {
  it("give a business type's own phrases, and the default group's to a type in no group, to no type and to an unknown one", () => {
    const own = neverIdeasFor(packIds[0], "en");
    expect(own.length).toBeGreaterThanOrEqual(4);
    const def = FILE.groups[FILE.default].ideas.en;
    expect(neverIdeasFor(null, "en")).toEqual(def);
    expect(neverIdeasFor(undefined, "en")).toEqual(def);
    expect(neverIdeasFor("no_such_type", "en")).toEqual(def);
  });
  it("different kinds of business get different phrases (a clinic's are not a kirana's)", () => {
    const sets = new Set(packIds.map((id) => neverIdeasFor(id, "en").join("|")));
    expect(sets.size).toBeGreaterThan(10);
    expect(neverIdeasFor("clinic", "en")).toContain("guaranteed cure");
    expect(neverIdeasFor("clinic", "en")).not.toContain("free delivery");
  });
  it("by language: the shop's calling languages in the order given, once each; an unknown language is left out; none known = the screen's language", () => {
    expect(Object.keys(neverIdeasByLang("clinic", ["te", "en", "te"], "hi"))).toEqual(["te", "en"]);
    expect(neverIdeasByLang("clinic", ["te"], "en").te).toEqual(neverIdeasFor("clinic", "te"));
    expect(Object.keys(neverIdeasByLang("clinic", ["mr", "ta"], "kn"))).toEqual(["kn"]);
    expect(Object.keys(neverIdeasByLang("clinic", [], "hi"))).toEqual(["hi"]);
    expect(Object.keys(neverIdeasByLang("clinic", ["mr", "hi"], "en"))).toEqual(["hi"]);
  });
});
