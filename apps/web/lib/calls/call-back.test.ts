import { describe, expect, it } from "vitest";

import { parseCallDetail } from "@/lib/api/calls";
import { parseNeedsYouItem } from "@/lib/api/today";

import { parseCallBack, phoneForReading, telHref } from "./call-back";

const GOOD = { phone: "+919876543210", on_do_not_call: false, expires_at: "2026-12-15T10:00:00Z" };
const ID = "33333333-3333-4333-8333-333333333333";

describe("the number of a caller who asked to be called back (C1's caller-number.md)", () => {
  it("reads the three fields; the do-not-contact flag is true only when the API says true", () => {
    expect(parseCallBack(GOOD)).toEqual({ phone: "+919876543210", onDoNotCall: false, expiresAt: "2026-12-15T10:00:00Z" });
    expect(parseCallBack({ ...GOOD, on_do_not_call: true })?.onDoNotCall).toBe(true);
    expect(parseCallBack({ ...GOOD, on_do_not_call: "yes" })?.onDoNotCall).toBe(false);
  });
  it("anything that is not that shape is no number: null, a list, a number that is not E.164, a bad date", () => {
    for (const bad of [null, undefined, "+919876543210", [GOOD], { ...GOOD, phone: "9876543210" }, { ...GOOD, phone: "tel:+91987" }, { ...GOOD, phone: "+91 98765 43210" }, { ...GOOD, phone: "+91987" }, { ...GOOD, expires_at: "soon" }, { ...GOOD, expires_at: undefined }]) expect(parseCallBack(bad)).toBeNull();
  });
  it("the link is tel: and the number is written in groups for an Indian number", () => {
    expect(telHref("+919876543210")).toBe("tel:+919876543210");
    expect(phoneForReading("+919876543210")).toBe("+91 98765 43210");
    expect(phoneForReading("+14155550100")).toBe("+14155550100");
  });
  it("the call page: the field is read when the API sent it (null included) and absent when it did not", () => {
    const base = { id: ID, direction: "inbound", state: "completed", who: "Caller ending 998", created_at: "2026-12-01T06:00:00Z" };
    expect(parseCallDetail({ ...base, call_back: GOOD }, ID).callBack).toEqual({ phone: "+919876543210", onDoNotCall: false, expiresAt: "2026-12-15T10:00:00Z" });
    expect(parseCallDetail({ ...base, call_back: null }, ID).callBack).toBeNull();
    expect("callBack" in parseCallDetail(base, ID)).toBe(false);
  });
  it("Today: only the three call kinds carry it; an item of another kind never does", () => {
    const item = { kind: "person_requested", id: ID, customer: "Ravi", city: null, agent: "followup_desk", summary: "s", at: "2026-12-01T06:00:00Z", amount_paise: null, target: { type: "phone_call", id: ID } };
    expect(parseNeedsYouItem({ ...item, call_back: GOOD }).callBack?.phone).toBe("+919876543210");
    expect(parseNeedsYouItem({ ...item, kind: "visit_requested", call_back: null }).callBack).toBeNull();
    expect("callBack" in parseNeedsYouItem(item)).toBe(false);
    expect("callBack" in parseNeedsYouItem({ ...item, kind: "followup_due", target: { type: "lead", id: ID }, call_back: GOOD })).toBe(false);
  });
});
