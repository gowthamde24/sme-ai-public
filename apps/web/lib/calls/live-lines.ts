/**
 * The cheap live read of a call (C1, docs/contracts/calls.md, last section): `GET /calls/{id}/lines?after=<n>`. While a call is live the API answers it from memory (no database read), so a page may ask every
 * 2 seconds. Pure functions only (no server import), because the browser part uses them too.
 *
 * Rules from the contract that the code keeps:
 * - `lines` starts at max(0, after - 3): the last three lines the page already has come again, and a line is REPLACED BY ITS `i`. That is how a late English gloss (1 to 2 s after its line) and a line the server puts
 *   earlier than the caller's words reach the page: there is no separate gloss list.
 * - `live` goes false at hang-up while `state` is "ending" (the lines so far are still there); `ended` is true only when the record is closed and the lines are final. KEEP ASKING UNTIL `ended`.
 */
export type LiveLine = { who: "assistant" | "caller"; text: string; textEn: string | null };
export type LinesAnswer = { live: boolean; state: string; ended: boolean; canWhisper: boolean; source: string; lines: { i: number; line: LiveLine }[]; next: number };

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const MAX_LINES = 2000;

export function parseLinesAnswer(json: unknown): LinesAnswer | null {
  if (!isRecord(json) || typeof json.live !== "boolean" || typeof json.next !== "number" || !Number.isInteger(json.next) || json.next < 0 || json.next > MAX_LINES || !Array.isArray(json.lines)) return null;
  const lines = json.lines.flatMap((x) => {
    if (!isRecord(x) || typeof x.i !== "number" || !Number.isInteger(x.i) || x.i < 0 || x.i >= MAX_LINES) return [];
    if ((x.who !== "assistant" && x.who !== "caller") || typeof x.text !== "string" || x.text.trim() === "") return [];
    const en = typeof x.text_en === "string" && x.text_en.trim() !== "" && x.text_en.trim() !== x.text.trim() ? x.text_en.slice(0, 2000) : null;
    return [{ i: x.i, line: { who: x.who as "assistant" | "caller", text: x.text.slice(0, 2000), textEn: en } }];
  });
  return {
    live: json.live,
    state: typeof json.state === "string" ? json.state.slice(0, 40) : "",
    ended: json.ended === true,
    canWhisper: json.can_whisper === true,
    source: typeof json.source === "string" ? json.source.slice(0, 20) : "",
    lines,
    next: json.next,
  };
}

/** The lines the page holds, with the answer's lines put in at their own place (a line with the same `i` is replaced). A gap (an `i` beyond the end) is not filled: the next ask starts from what is held. */
export function applyLines(held: readonly LiveLine[], answer: LinesAnswer): LiveLine[] {
  const out = held.slice();
  for (const { i, line } of [...answer.lines].sort((a, b) => a.i - b.i)) {
    if (i <= out.length) out[i] = line;
  }
  return out;
}

/** A full page read (the 5 s refresh) next to what the browser already holds: the page's line wins, except that an English gloss the browser already has is kept when the page's copy has none yet; lines only the browser has stay. */
export function mergeServerLines(held: readonly LiveLine[], fromPage: readonly LiveLine[]): LiveLine[] {
  const out = fromPage.map((l, i) => {
    const h = held[i];
    return h && h.text === l.text && h.textEn && !l.textEn ? { ...l, textEn: h.textEn } : l;
  });
  return held.length > out.length ? [...out, ...held.slice(out.length)] : out;
}

/** How long to wait before the next ask: 2 s while it goes well, doubling after each failure up to 20 s. */
export function nextDelayMs(failures: number): number {
  return failures <= 0 ? 2000 : Math.min(20000, 2000 * 2 ** failures);
}
