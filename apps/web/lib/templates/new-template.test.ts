import { describe, expect, it } from "vitest";

import { bodyProblem, nameProblem, tidyName } from "./new-template";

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
  it("the message: 10 to 1024 characters, {{1}} once, with words before and after", () => {
    expect(bodyProblem("Hi {{1}}")).toBe("body_short");
    expect(bodyProblem(`Hello {{1}} ${"x".repeat(1024)}`)).toBe("body_long");
    expect(bodyProblem("Your order is ready today.")).toBe("body_blank");
    expect(bodyProblem("Hello {{1}}, and {{2}} too.")).toBe("body_other");
    expect(bodyProblem("Hello {{1}} and {{1}} again.")).toBe("body_other");
    expect(bodyProblem("Hello {{name}}, {{1}} is ready.")).toBe("body_other");
    expect(bodyProblem("Hello }} there, {{1}} is ready.")).toBe("body_braces");
    expect(bodyProblem("{{1}} your order is ready.")).toBe("body_edge");
    expect(bodyProblem("Your order is ready {{1}}.")).toBe("body_edge");
    expect(bodyProblem("Hello\u200b {{1}}, your order is ready.")).toBe("body_chars");
    expect(bodyProblem("Hello {{1}}, your order is ready.\nThank you.")).toBeNull();
    expect(bodyProblem("నమస్తే {{1}} గారు, మీ ఆర్డర్ రెడీ.")).toBeNull();
  });
});
