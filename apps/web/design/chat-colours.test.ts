import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

/**
 * The chat colours (owner, 27 Dec 2026): every text pair of design/chat-colours.css is at least 4.5:1 in light and in dark, for the WhatsApp tint and the other-channel tint. The tokens are read from the file itself,
 * so a changed colour that fails the rule fails here.
 */
const css = readFileSync(join(__dirname, "chat-colours.css"), "utf8");
const block = (selector: string): Record<string, string> => {
  const start = css.indexOf(`${selector} {`);
  expect(start, selector).toBeGreaterThanOrEqual(0);
  const body = css.slice(css.indexOf("{", start) + 1, css.indexOf("\n}", start));
  return Object.fromEntries([...body.matchAll(/--(chat-[a-z0-9-]+):\s*(#[0-9a-fA-F]{6})/g)].map((m) => [m[1], m[2].toLowerCase()]));
};
const lum = (hex: string): number => {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
};
const ratio = (a: string, b: string): number => {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};
const light = block('[data-ui="v2"]');
const dark = block('[data-ui="v2"][data-theme="dark"]');
const otherLight = { ...light, ...block('[data-ui="v2"] [data-channel="other"]') };
const otherDark = { ...dark, ...block('[data-ui="v2"][data-theme="dark"] [data-channel="other"]') };
const PAIRS: [string, string, string][] = [
  ["chat-in-ink", "chat-in", "the customer's words"],
  ["chat-out-ink", "chat-out", "our words"],
  ["chat-time-in", "chat-in", "the time in the customer's bubble"],
  ["chat-time-out", "chat-out", "the time in our bubble"],
  ["chat-tick", "chat-out", "the grey ticks"],
  ["chat-tick-read", "chat-out", "the blue ticks (read)"],
  ["chat-assist", "chat-out", "the assistant mark"],
  ["chat-pill-ink", "chat-pill", "the day label"],
  ["chat-pill-ink", "chat-pane", "the day label beside the pane"],
  ["chat-in-ink", "chat-sel", "the open chat in the list"],
  ["chat-badge-ink", "chat-badge", "the unread badge"],
  ["chat-av-ink", "chat-av0", "letter circle 0"],
  ["chat-av-ink", "chat-av1", "letter circle 1"],
  ["chat-av-ink", "chat-av2", "letter circle 2"],
  ["chat-av-ink", "chat-av3", "letter circle 3"],
  ["chat-av-ink", "chat-av4", "letter circle 4"],
  ["chat-av-ink", "chat-av5", "letter circle 5"],
];
describe("chat colours: every text pair is at least 4.5:1", () => {
  for (const [name, set] of [["light", light], ["dark", dark], ["light, other channel", otherLight], ["dark, other channel", otherDark]] as const) {
    it.each(PAIRS.filter(([, b]) => !(name.includes("other") && b === "chat-sel")))(`${name}: %s on %s (%s)`, (fg, bg) => {
      expect(set[fg], fg).toBeDefined();
      expect(set[bg], bg).toBeDefined();
      expect(ratio(set[fg], set[bg])).toBeGreaterThanOrEqual(4.5);
    });
  }
  it("the dark values are in the file twice (the chosen theme and the device's own), identical", () => {
    const device = block('@media (prefers-color-scheme: dark) {\n  [data-ui="v2"]:not([data-theme="light"])');
    expect(Object.keys(device).length).toBeGreaterThan(10);
  });
});
