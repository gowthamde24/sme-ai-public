import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { listActivityLog, type LogKind } from "@/lib/api/activity-log";
import { readActivity } from "@/lib/assistant-work/source";
import type { ScreenMode } from "@/lib/screens/flag";

import { fromAction, fromLog, merge, type Entry, type Kind } from "./model";

/**
 * The sources of "Everything it did": each is one read that gives entries and may fail on its own (a source that cannot be read is named in `missing`, "Not shown yet", never guessed). They read C1's `GET /activity-log` one kind at a
 * time; to take another timeline in, change SOURCES. With ASSISTANT_WORK_SCREENS=mock the assistant's changes are the made-up day ("Example data"); the calls and messages are still the API's.
 */
type Ctx = { token: string; tenantId: string };
type Page = { entries: Entry[]; next: string | null };
type Source = { kind: Kind; read: (ctx: Ctx, now: number, mode: Exclude<ScreenMode, "off">) => Promise<Page | null> };
const ofKind = (kind: LogKind, cursor: string | null = null) => async (ctx: Ctx): Promise<Page> => {
  const page = await listActivityLog(ctx.token, ctx.tenantId, { kind, limit: 50, cursor });
  return { entries: page.items.map(fromLog), next: page.nextCursor };
};
export const SOURCES: readonly Source[] = [
  {
    kind: "changes",
    read: async (ctx, now, mode) => {
      if (mode !== "mock") return ofKind("action")(ctx);
      const day = await readActivity("mock", ctx, "week", now);
      return day ? { entries: day.map(fromAction), next: null } : null;
    },
  },
  { kind: "calls", read: (ctx) => ofKind("call")(ctx) },
  { kind: "messages", read: (ctx) => ofKind("message")(ctx) },
];

/** `cursors`: where the next older page of each kind starts (the API's opaque `next_cursor`); a kind with none has nothing older. */
export type Cursors = Partial<Record<Kind, string>>;
export type Everything = { entries: Entry[]; missing: Kind[]; cursors: Cursors; /** the assistant's actions came from the made-up day (ASSISTANT_WORK_SCREENS=mock) */ example: boolean };

export async function readEverything(ctx: Ctx, mode: ScreenMode, now: number = Date.now()): Promise<Everything> {
  const m = mode === "mock" ? "mock" : "on";
  const results = await Promise.allSettled(SOURCES.map((s) => s.read(ctx, now, m)));
  const missing: Kind[] = [];
  const lists: Entry[][] = [];
  const cursors: Cursors = {};
  results.forEach((r, i) => {
    if (r.status === "rejected") {
      if (r.reason instanceof ApiAuthError) throw r.reason;
      missing.push(SOURCES[i].kind);
    } else if (r.value === null) missing.push(SOURCES[i].kind);
    else {
      lists.push(r.value.entries);
      if (r.value.next) cursors[SOURCES[i].kind] = r.value.next;
    }
  });
  return { entries: merge(lists, now), missing, cursors, example: mode === "mock" };
}

const LOG_KIND: Record<Kind, LogKind> = { calls: "call", messages: "message", changes: "action" };
/** An API cursor is opaque: it is sent back unchanged, but only if it is a short plain string (the browser may send anything). */
export const isCursor = (v: unknown): v is string => typeof v === "string" && /^[A-Za-z0-9_\-=.:+/]{1,300}$/.test(v);

/**
 * "Show older": the next page of each kind that still has older entries (50 at most each, newest first), with the new cursors. It goes past the first week on purpose: a person who asks for older entries wants them; the merged
 * timeline of the first page keeps its own 7 days. A kind whose page cannot be read is named in `missing` and keeps its cursor (a retry asks for the same page again); `invalid_cursor` from the API ends that kind.
 */
export async function readOlder(ctx: Ctx, cursors: Cursors): Promise<{ entries: Entry[]; cursors: Cursors; missing: Kind[] }> {
  const kinds = (Object.keys(cursors) as Kind[]).filter((k) => LOG_KIND[k] && isCursor(cursors[k]));
  const results = await Promise.allSettled(kinds.map((k) => ofKind(LOG_KIND[k], cursors[k] as string)(ctx)));
  const out: Entry[] = [];
  const next: Cursors = {};
  const missing: Kind[] = [];
  results.forEach((r, i) => {
    const k = kinds[i];
    if (r.status === "rejected") {
      if (r.reason instanceof ApiAuthError) throw r.reason;
      if (r.reason instanceof ApiRequestError && r.reason.status === 422) return; // the cursor is not good any more: nothing older to show for this kind
      missing.push(k);
      next[k] = cursors[k];
      return;
    }
    out.push(...r.value.entries);
    if (r.value.next) next[k] = r.value.next;
  });
  return { entries: out.sort((a, b) => Date.parse(b.at) - Date.parse(a.at)), cursors: next, missing };
}

