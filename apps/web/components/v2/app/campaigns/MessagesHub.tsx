import Link from "next/link";

import type { CampaignOut } from "@contracts";

import { eduDay } from "../education/day";
import { Pill } from "../parts";
import { say, type TodayWords } from "../today/today-words";
import { card } from "../visits/styles";
import { MESSAGE_KINDS, type MessageTile } from "./messages-model";

const TONE: Record<string, "green" | "info" | "neutral" | "amber"> = { draft: "neutral", approved: "info", running: "green", paused: "amber", done: "neutral", cancelled: "neutral" };

/**
 * "Messages to parents": what a school may tell (the tiles), and the messages made so far with their state. One way in for every kind; the class, the preview with the real text, the one approval and the result are the pages of the
 * campaign that a tile opens. Nothing here sends. For a real business sending stays off until it is switched on (the note says so); a demo business runs the whole way and its result says "Simulated".
 */
export function MessagesHub({ title, base, words, tiles, campaigns, canMake, realOff }: { title: string; base: string; words: TodayWords; tiles: readonly MessageTile[]; campaigns: readonly CampaignOut[] | null; canMake: boolean; realOff?: boolean }) {
  const mine = (campaigns ?? []).filter((c) => MESSAGE_KINDS.includes(c.kind)).slice(0, 12);
  return (
    <div data-screen="messages" className="flex flex-col gap-5">
      <header className="flex min-w-0 flex-col gap-1">
        <h1 className="font-display text-[26px] font-semibold leading-[1.15] md:text-4xl md:leading-[1.1]">{title}</h1>
        <p className="text-base text-muted">{say(words, "msg.sub")}</p>
        <p className="text-sm text-muted" data-part="steps">{say(words, "msg.steps")}</p>
      </header>
      {realOff ? <p role="note" className="rounded-lg border border-line bg-surface-2 p-3 text-base" data-part="real-off">{say(words, "msg.real.off")}</p> : null}
      <section aria-labelledby="msg-what" className="flex flex-col gap-3">
        <h2 id="msg-what" className="font-display text-lg font-bold">{say(words, "msg.what")}</h2>
        <ul className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
          {tiles.map((t) => (
            <li key={t.kind}>
              {canMake ? (
                <Link href={t.href} data-tile={t.kind} className={`${card} flex min-h-11 flex-col gap-1 hover:bg-surface-2`}>
                  <span className="font-semibold">{say(words, `msg.kind.${t.kind}`)}</span>
                  <span className="text-sm text-muted">{say(words, `msg.kind.${t.kind}.h`)}</span>
                </Link>
              ) : (
                <div data-tile={t.kind} className={`${card} flex flex-col gap-1 opacity-70`}>
                  <span className="font-semibold">{say(words, `msg.kind.${t.kind}`)}</span>
                  <span className="text-sm text-muted">{say(words, `msg.kind.${t.kind}.h`)}</span>
                </div>
              )}
            </li>
          ))}
        </ul>
      </section>
      <section aria-labelledby="msg-mine" className="flex flex-col gap-3">
        <h2 id="msg-mine" className="font-display text-lg font-bold">{say(words, "msg.mine")}</h2>
        {campaigns === null ? (
          <p role="alert" className="rounded-xl border border-line p-4 text-base">{say(words, "msg.mine.na")}</p>
        ) : mine.length === 0 ? (
          <p className="text-base text-muted">{say(words, "msg.mine.none")}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {mine.map((c) => (
              <li key={c.id}>
                <Link href={`${base}/announcements/${c.id}`} data-message={c.id} className="flex min-h-11 flex-wrap items-center justify-between gap-2 rounded-xl border border-line bg-surface p-3 hover:bg-surface-2">
                  <span className="min-w-0"><span className="font-semibold [overflow-wrap:anywhere]">{c.name}</span> <span className="text-sm text-muted">{say(words, `camp.kind.${c.kind}`)} · {say(words, "msg.parents", { n: c.recipients })} · {eduDay(words, c.created_at)}</span></span>
                  <Pill tone={TONE[c.status] ?? "neutral"}>{say(words, `camp.status.${c.status}`)}</Pill>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
