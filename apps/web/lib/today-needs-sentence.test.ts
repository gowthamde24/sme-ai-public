import { describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";
import { needsSentence, type NeedsSentenceItem } from "@/lib/today-needs-sentence";

const words = (lang: "en" | "te" | "hi" | "kn") => appDict(lang) as Record<string, string>;
const when = (iso: string) => `T(${iso})`;
const SCRIPT = { te: /[ఀ-౿]/, hi: /[ऀ-ॿ]/, kn: /[ಀ-೿]/ } as const;
const item = (kind: string, ref: string | undefined, amount_paise: number | null = null): NeedsSentenceItem => ({ kind, ...(ref === undefined ? {} : { ref }), amount_paise, summary: "The API's English." });

// every (kind, ref) the API makes a sentence from (services/ai-api/app/today/service.py `_summary`)
const CASES: [string, string | undefined, number | null][] = [
  ["quote_approval", "3", 500_000], ["quote_approval", "3", null], ["material_quote_approval", "M-7", 1_250_000], ["followup_due", "12", null], ["outbox_approval", undefined, null], ["call_approval", undefined, null],
  ["outreach_paused", "complaints", null], ["outreach_paused", "cap_minutes", null], ["outreach_paused", "cap_calls", null], ["hot_lead_waiting", undefined, null], ["indiamart_key_expired", undefined, null],
  ["crm_push_failing", "hubspot", null], ["crm_push_failing", "zoho_crm", null], ["crm_push_failing", "some_new_tool", null], ["line_renewal", undefined, null], ["credits_low", undefined, null], ["voice_credits", "day_80", null],
  ["campaign_approval", "payment_due", null], ["campaign_approval", "holiday", null], ["campaign_approval", "something_new", null], ["visit_requested", "2026-12-12T10:00:00+05:30", null], ["visit_requested", "not a time", null],
  ["follow_up_owed", "asked_to_be_called|2026-12-12T10:00:00+05:30", null], ["follow_up_owed", "asked_to_be_called|", null], ["follow_up_owed", "will_find_out|", null], ["person_requested", undefined, null],
  ["fees_overdue", "1", 4_000_000], ["fees_overdue", "5", null], ["order_money_held", "A-12", 250_000],
];

describe("a Needs-you card's sentence in the person's language", () => {
  it.each(["te", "hi", "kn"] as const)("%s: every kind the API makes a sentence from has one, in that language's script, with nothing left unfilled", (lang) => {
    const w = words(lang);
    for (const [kind, ref, amount] of CASES) {
      const text = needsSentence(item(kind, ref, amount), w, when);
      expect(text, `${kind} ${ref}`).not.toBeNull();
      expect(text, `${kind} ${ref}`).toMatch(SCRIPT[lang]);
      expect(text, `${kind} ${ref}`).not.toMatch(/\{\w+\}/);
    }
  });
  it("puts the reference, the amount and the time of the item into the sentence", () => {
    const w = words("hi");
    expect(needsSentence(item("quote_approval", "3", 500_000), w, when)).toContain("₹5,000");
    expect(needsSentence(item("quote_approval", "3", 500_000), w, when)).toContain("3");
    expect(needsSentence(item("visit_requested", "2026-12-12T10:00:00+05:30"), w, when)).toContain("T(2026-12-12T10:00:00+05:30)");
    expect(needsSentence(item("follow_up_owed", "asked_to_be_called|2026-12-12T10:00:00+05:30"), w, when)).toContain("T(2026-12-12T10:00:00+05:30)");
    expect(needsSentence(item("crm_push_failing", "hubspot"), words("te"), when)).toContain("HubSpot");
    expect(needsSentence(item("fees_overdue", "5", 4_000_000), words("kn"), when)).toMatch(/5.*₹40,000/);
  });
  it("a kind or a reference it does not know gives null, so the API's own sentence is shown", () => {
    const w = words("te");
    expect(needsSentence(item("something_new", "x"), w, when)).toBeNull();
    expect(needsSentence(item("quote_approval", undefined, 100), w, when)).toBeNull(); // an API from before `ref`
    expect(needsSentence(item("follow_up_owed", undefined), w, when)).toBeNull();
    expect(needsSentence(item("quote_approval", "3"), {}, when)).toBeNull(); // words not given
  });
  it("the English words say what the API's sentence says (the same facts, the same advice)", () => {
    const w = words("en");
    expect(needsSentence(item("quote_approval", "3", 500_000), w, when)).toBe("Quote 3 for ₹5,000 is ready for your approval.");
    expect(needsSentence(item("person_requested", undefined), w, when)).toBe("A caller asked to talk to a person. Call them back, then mark it done.");
    expect(needsSentence(item("follow_up_owed", "asked_to_be_called|"), w, when)).toBe("A caller asked to be called back. Call them, then mark it done.");
    expect(needsSentence(item("fees_overdue", "1", 4_000_000), w, when)).toBe("Fees are overdue on 1 fee account: ₹40,000 in all. The fee list shows whose.");
  });
});
