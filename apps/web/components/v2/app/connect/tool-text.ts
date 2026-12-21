import { whenWords } from "@/lib/connectors/when";
import type { Chip, Tool } from "@/lib/connectors/unified";

type T = (key: string, vars?: Record<string, string | number>) => string;

/** The state of a tool in one word: Connected, Needs a look, Not connected. */
export const stateWord = (t: T, tool: Tool): string => (tool.state === "connected" ? t("cx.st.working") : tool.state === "needs_attention" ? t("cx.st.stopped") : t("cx.st.none"));

/** The line of facts under a tool's state (the last lead, what it does, what stopped it). */
export function factOf(t: T, tool: Tool, lang: string, now: number): string {
  if (tool.state === "needs_attention") return tool.problemText ?? t(`cx.r.${tool.reason ?? "other"}`);
  if (tool.state === "connected" && tool.paused) return t("cx.f.out.paused"); // connected, but nothing goes out (console walk, 21 Dec 2026: it said "Sending your calls and leads")
  if (tool.state === "connected" && tool.pull) return tool.pull.on ? (tool.pull.lastAt ? t("cx.f.pull.on", { when: whenWords(tool.pull.lastAt, lang, now) }) : t("cx.f.pull.on.never")) : t("cx.f.pull.off");
  if (tool.state === "connected") {
    if (tool.received7d !== null) return tool.lastAt ? t("cx.f.last", { when: whenWords(tool.lastAt, lang, now), n: tool.received7d }) : t("cx.f.noleads");
    return tool.group === "out" ? t("cx.f.out.on") : t(`cx.f.${tool.factKey}`); // a calendar says what it does, not "Connected" a second time
  }
  return t(`cx.f.${tool.factKey}`);
}

/** One job of a tool as a small chip: "Leads in: Connected · Last lead 2 minutes ago", "Results out: Not connected", "Leads in: On · Last read 12:05". */
export function chipText(t: T, chip: Chip, lang: string, now: number): { label: string; value: string } {
  const tool = chip.tool;
  const label = t(chip.kind === "in" ? "cx.chip.in" : "cx.chip.out");
  if (tool.pull !== undefined && tool.id.startsWith("in-")) {
    // a CRM that can also bring leads in: on or off, and the last read (not connected: just that)
    if (tool.state === "connected" && tool.pull) return { label, value: tool.pull.on ? (tool.pull.lastAt ? t("cx.f.pull2.on", { when: whenWords(tool.pull.lastAt, lang, now) }) : t("cx.f.pull2.on.never")) : t("cx.f.pull2.off") };
    return { label, value: tool.state === "needs_attention" ? `${stateWord(t, tool)} · ${factOf(t, tool, lang, now)}` : stateWord(t, tool) };
  }
  const fact = tool.state === "not_connected" ? "" : factOf(t, tool, lang, now);
  return { label, value: fact ? `${stateWord(t, tool)} · ${fact}` : stateWord(t, tool) };
}
