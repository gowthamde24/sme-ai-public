import { describe, expect, it } from "vitest";

import { ApiRequestError } from "@/lib/api/client";
import { sourceErrorOf } from "@/lib/api/source-cards";
import { appDict } from "@/i18n/app";

/** The database's own test of "these words ask to be called" (C1, `app.consent_words_mention_a_call`, migration 20261231993400): without a match the person's tick records no phone consent. */
const EN = /(\bcall(s|ed|ing)?\b|\bring me\b|\bphone me\b|\b(by|over|via|on) (the |my )?(tele)?phone\b)/i;
const INDIC = /(కాల్|ఫోన్ చే|ఫోన్\u200c చే|कॉल|फ़ोन कर|फोन कर|ಕರೆ ಮಾಡ|ಕಾಲ್|அழைக்|கால் செய|വിളിക്ക|കോൾ)/;

describe("the words we recommend for the box on a shop's ad form", () => {
  it("are counted as asking to be called in every language, and name WhatsApp", () => {
    for (const lang of ["en", "te", "hi", "kn"] as const) {
      const box = (appDict(lang) as Record<string, string>)["sc.meta.box"];
      expect(EN.test(box) || INDIC.test(box), `${lang}: ${box}`).toBe(true);
      expect(box, lang).toContain(lang === "kn" ? "ವಾಟ್ಸಾಪ್" : "WhatsApp"); // Kannada in Kannada letters (owner, 14 Dec 2026)
    }
  });
});

describe("why Facebook's Page list or a choice was refused", () => {
  it("each refusal has its own plain sentence; an unknown 409 stays the general one", () => {
    const of = (code: string, status = 409) => sourceErrorOf(new ApiRequestError(status, code, "x"));
    expect(["meta_signin_expired", "meta_page_unavailable", "meta_page_no_advertise", "meta_page_taken", "meta_disconnect_first", "meta_permission_missing", "meta_source_limit", "meta_try_later", "meta_unavailable", "something_else"].map((c) => of(c))).toEqual(["meta_signin", "meta_gone", "meta_advertise", "meta_taken", "meta_first", "meta_permission", "meta_limit", "slow", "down", "state"]);
    const words = appDict("en") as Record<string, string>;
    for (const e of ["meta_signin", "meta_gone", "meta_advertise", "meta_taken", "meta_first", "meta_permission", "meta_limit"]) expect(words[`sc.err.${e}`], e).toBeTruthy();
  });
});
