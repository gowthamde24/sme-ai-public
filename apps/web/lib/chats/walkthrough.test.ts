import { describe, expect, it } from "vitest";

import { replyMode } from "./handling";
import { captionOf, MAX_CAPTION } from "./photos";
import { isUnsupported } from "./when";

describe("unsupported messages", () => {
  it("knows the kind and the raw placeholder, nothing else", () => {
    expect(isUnsupported("unsupported", "")).toBe(true);
    expect(isUnsupported(null, " [Unsupported] ")).toBe(true);
    expect(isUnsupported("text", "hello [unsupported] there")).toBe(false);
  });
});

describe("who answers (replyMode)", () => {
  const on = { platform_switch_on: true, auto_send_enabled: true };
  it("says the messages wait when the platform's automatic replies are off", () => {
    expect(replyMode(on, [{ autoReplyAvailable: false }])).toBe("waits");
    expect(replyMode({ ...on, platform_switch_on: false }, [{ autoReplyAvailable: true }])).toBe("waits");
  });
  it("points at the shop's own switch when only that is off", () => {
    expect(replyMode({ platform_switch_on: true, auto_send_enabled: false }, [{ autoReplyAvailable: false }])).toBe("shopoff");
  });
  it("claims nothing new when it is on or nothing could be read", () => {
    expect(replyMode(on, [{ autoReplyAvailable: true }])).toBe("normal");
    expect(replyMode(null, [])).toBe("normal");
  });
});

describe("the words that go with photos", () => {
  const items = [{ name: "Red pattu", price: "₹4,500" }, { name: "Blue silk", price: null }];
  it("adds the price only when ticked, and only to items that have one", () => {
    expect(captionOf("Here you are", items, false)).toBe("Here you are\nRed pattu\nBlue silk");
    expect(captionOf("", items, true)).toBe("Red pattu: ₹4,500\nBlue silk");
  });
  it("never goes over what one message holds", () => {
    expect(captionOf("x".repeat(2000), items, true).length).toBe(MAX_CAPTION);
  });
});

import { priceText } from "./photos";
describe("the price in a caption", () => {
  it("says whole rupees without decimals and the rest with two, in Indian grouping", () => {
    expect(priceText(450000)).toBe("₹4,500");
    expect(priceText(125050)).toBe("₹1,250.50");
    expect(priceText(10000000)).toBe("₹1,00,000");
  });
});
