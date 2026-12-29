import { describe, expect, it } from "vitest";

import { EXAMPLES } from "./examples";
import { NEW_TEMPLATE_LANGUAGES, bodyProblem, nameProblem, tidyName } from "./new-template";
import { freeName, likelyCategory, repairBody } from "./repairs";

const taken = [{ name: "visit_reminder", language: "en" }];

describe("the rules of a new message template", () => {
  it("the name: small letters, numbers and _, a letter first, at most 60, not used for the same language", () => {
    expect(tidyName("Order Ready Today")).toBe("order_ready_today");
    expect(nameProblem("", "en", taken)).toBe("name_empty");
    for (const bad of ["1_order", "_order", "order-ready", "order.ready", "ఆర్డర్", `a${"b".repeat(60)}`]) expect(nameProblem(bad, "en", taken), bad).toBe("name_shape");
    expect(nameProblem("visit_reminder", "en", taken)).toBe("name_used");
    expect(nameProblem("visit_reminder", "te", taken)).toBeNull();
    expect(nameProblem(`a${"b".repeat(59)}`, "en", taken)).toBeNull();
  });
  it("the message: what the database allows, and the first thing to put right", () => {
    const says: [string, ReturnType<typeof bodyProblem>][] = [
      ["", "body_short"],
      ["Your order is ready today.", "body_name"],
      ["Hello {{1}}, see you on {{3}} then.", "body_business"],
      ["Hello {{1}} {{2}} is open.", "body_side"],
      ["Hello {{1}}\n{{2}} is open.", "body_side"],
      ["{{1}} your order is ready.", "body_start"],
      ["Your order is ready {{1}}", "body_end"],
      ["Your order is ready {{1}}.", "body_end"],
      ["Hello {{1}}, and {{4}} too.", "body_curly"],
      ["Hello {{name}}, {{1}} is ready.", "body_curly"],
      ["Hello }} there, {{1}} is ready.", "body_curly"],
      ["Hello\u200b {{1}}, your order is ready.", "body_chars"],
      [`Hello {{1}} ${"x".repeat(1024)}`, "body_long"],
      ["Hello {{1}}, your order is ready.\nThank you.", null],
      ["Hello {{1}} and {{1}} again.", null],
      ["Hello {{1}}, {{2}} here.", null],
      ["Hello {{1}}, your visit to {{2}} on {{3}} is booked.", null],
      ["నమస్తే {{1}} గారు, మీ ఆర్డర్ రెడీ.", null],
      ["a {{1}} bcd", null],
      ["a {{1}} b", "body_short"],
    ];
    for (const [body, problem] of says) expect(bodyProblem(body), body).toBe(problem);
  });
  it("one tap puts each problem right, in every language, and never needs more than a few taps", () => {
    const broken = ["Hello", "Hello, your order is ready", "{{1}}", "{{1}}{{2}}{{3}}", "Your order {{4}} is ready {{ {{1}}", "{{3}}", "Come on {{3}}", "Hello\u200b {{1}}, your order is ready.", "నమస్తే, మీ ఆర్డర్ రెడీ", "ನಮಸ್ಕಾರ {{2}}", "नमस्ते"];
    for (const language of NEW_TEMPLATE_LANGUAGES)
      for (const start of broken) {
        let body = start;
        for (let i = 0; i < 6; i += 1) {
          const p = bodyProblem(body);
          if (p === null) break;
          const next = repairBody(p, body, language);
          expect(bodyProblem(next), `${language} ${p}: ${next}`).not.toBe(p);
          body = next;
        }
        expect(bodyProblem(body), `${language}: ${start} -> ${body}`).toBeNull();
      }
  });
  it("the name goes into a greeting that is already there", () => {
    expect(repairBody("body_name", "Hello, your order is ready.", "en")).toBe("Hello {{1}}, your order is ready.");
    expect(repairBody("body_name", "నమస్తే, మీ ఆర్డర్ రెడీ.", "te")).toBe("నమస్తే {{1}} గారు, మీ ఆర్డర్ రెడీ.");
    expect(repairBody("body_name", "Your order is ready.", "en")).toBe("Hello {{1}}, Your order is ready.");
    expect(repairBody("body_name", "Hiking starts at six.", "en")).toBe("Hello {{1}}, Hiking starts at six.");
  });
  it("the four examples pass in all four languages, name no kind of business, and get the right kind without being told", () => {
    expect(EXAMPLES.map((e) => e.id)).toEqual(["offer", "thanks", "visit", "closed"]);
    for (const e of EXAMPLES)
      for (const l of NEW_TEMPLATE_LANGUAGES) {
        expect(bodyProblem(e[l]), `${e.id} ${l}`).toBeNull();
        expect(e[l].includes("{{3}}"), `${e.id} ${l}`).toBe(e.id === "visit");
        expect(e[l]).not.toMatch(/saree|silk|cloth|shop|stock|दुकान|सामान|షాప్|చీర|ಅಂಗಡಿ|ಸೀರೆ/i);
        expect(likelyCategory(e[l]), `${e.id} ${l}`).toBe(e.category);
      }
    expect(likelyCategory("Hello {{1}}, 20% off this week.")).toBe("marketing");
    expect(likelyCategory("Hello {{1}}, your order is ready.")).toBe("utility");
  });
  it("a free name to start with", () => {
    expect(freeName("my_offer", new Set())).toBe("my_offer");
    expect(freeName("my_offer", new Set(["my_offer", "my_offer_2"]))).toBe("my_offer_3");
  });
});
