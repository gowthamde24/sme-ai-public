import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";
import type { PhoneKnows } from "@/lib/assistant-status/knows";
import type { AssistantStatus } from "@/lib/assistant-status/types";

import { GoLivePanel, knowsMissing } from "./GoLivePanel";

const words = appDict("en") as Record<string, string>;
const k = (over: Partial<PhoneKnows>): PhoneKnows => ({ priceRows: 0, catalogueItems: 0, faqAnswers: 2, notesLines: 0, hasHours: true, missing: [], ready: true, ...over });
const STATUS: AssistantStatus = { state: "live", canGoLive: true, missing: [], usingDefaults: [] };
afterEach(() => cleanup());

describe("My assistant's 'what it can answer from' line (19 Dec 2026)", () => {
  it("items with prices already say what the business sells: no 'catalogue' while price rows exist (old and new API)", () => {
    expect(knowsMissing(k({ priceRows: 2, missing: ["catalogue"] }))).toEqual([]);
    expect(knowsMissing(k({ priceRows: 2, missing: ["catalogue", "answers"] }))).toEqual(["answers"]);
    expect(knowsMissing(k({ priceRows: 0, missing: ["price_list", "catalogue"] }))).toEqual(["price_list", "catalogue"]);
    expect(knowsMissing(k({ priceRows: 2, missing: [] }))).toEqual([]);
  });
  it("price rows and an empty catalogue: the green 'can answer' line, never 'Add what you sell'", () => {
    render(<GoLivePanel words={words} base="/app/tenants/t" status={STATUS} button={null} mock={false} knows={k({ priceRows: 2, missing: ["catalogue"], ready: false })} />);
    const line = document.querySelector('[data-part="mya-knows"]') as HTMLElement;
    expect(line).toHaveAttribute("data-ready", "true");
    expect(line).toHaveTextContent("Your assistant can answer from 2 prices, 0 items and 2 answers.");
    expect(line).not.toHaveTextContent("Add what you sell");
  });
  it("nothing priced and no catalogue: it still asks for the price list first", () => {
    render(<GoLivePanel words={words} base="/app/tenants/t" status={STATUS} button={null} mock={false} knows={k({ missing: ["price_list", "catalogue"], ready: false })} />);
    expect(document.querySelector('[data-part="mya-knows"]')).toHaveTextContent("Add your price list so the assistant can answer prices.");
  });
  it("ONE phone rule: the phone is ticked only when proven; while it is set up or checked it waits, with no 'connect' link (Go live stays allowed)", () => {
    const panel = (phoneNumberState: AssistantStatus["phoneNumberState"]) => render(<GoLivePanel words={words} base="/app/tenants/t" status={{ state: "not_live", canGoLive: true, missing: [], usingDefaults: [], phoneNumberState }} button={null} mock={false} />);
    panel("getting_ready");
    const phone = () => document.querySelector('[data-part="mya-requirements"] li:nth-child(2)') as HTMLElement;
    expect(phone()).toHaveAttribute("data-done", "false");
    expect(phone().querySelector('[data-part="phone-waiting"]')).toHaveTextContent("Being set up or checked with a first call. You can still go live.");
    expect(phone().querySelector("a")).toBeNull();
    cleanup();
    panel("ready");
    expect(phone()).toHaveAttribute("data-done", "true");
    expect(phone().querySelector('[data-part="phone-waiting"]')).toBeNull();
  });
});
