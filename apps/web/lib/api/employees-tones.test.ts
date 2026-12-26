import { describe, expect, it } from "vitest";

import { STYLES, TONES } from "../employees/types";
import { parseEmployee, parseEmployees } from "./employees";

// "Be more cheerful" on a copy's page saves one of seven tones (migration 20261231998837): reading only the form's four made that employee vanish from every list (review, 26 Dec 2026)
const row = (style: string | null) => ({ id: "11111111-1111-4111-8111-111111111111", name: "Arjun", role_code: "custom", status: "on", is_default: false, copy_of_main: true, voice_gender: "male", copy_rules: [], style });

describe("the tone an employee has", () => {
  it.each(TONES)("%s is read, on its page and in the team list", (tone) => {
    expect(parseEmployee(row(tone)).style).toBe(tone);
    expect(parseEmployees({ employees: [row(tone), row(null)], limit: 5 }).employees.map((e) => e.style)).toEqual([tone, null]);
  });
  it("are the eight words the database takes, the form's four among them", () => {
    expect([...TONES].sort()).toEqual(["calm_caring", "casual", "cheerful", "confident", "friendly", "professional", "quick", "respectful"]);
    expect(STYLES).toEqual(["friendly", "respectful", "quick", "casual"]);
  });
  it("another word is still refused", () => {
    expect(() => parseEmployee(row("rude"))).toThrow();
  });
});
