import { goesWhen, isDeleted, isUnsupported } from "@/lib/chats/when";
import { IntentLink as Link } from "../../NavGroups"; // (prefetched when a pointer or a finger comes near, never all at once: a refresh of this screen empties the router cache and every Link in sight would be asked for again)

import type { Conversation } from "@/lib/api/whatsapp";
import { avatarOf, chatTime, PHOTO_ONLY } from "@/lib/chats/display";
import { chatHandling, CHAT_FILTERS, filterCounts, inFilter, type ChatFilter, type Handling } from "@/lib/chats/handling";
import { leadTitle } from "@/lib/lead-desk/leads";
import { numberEnd } from "@/lib/person-name";

import { makeT, type Words } from "../../words";
import { KeepListPlace } from "./KeepListPlace";
import { quietButton } from "@/components/v2/quiet-button";

export type ChatListProps = { words: Words; base: string; filter: ChatFilter; q: string; chats: readonly Conversation[]; waiting: ReadonlySet<string>; selectedId: string | null; now: number; olderHref: string | null; /** the list is only part of the chats (an Older page exists, or this page was reached through it): the chips then show no numbers, and the search says it looks here only */ partial?: boolean };

const TONE: Record<Handling, string> = { reply_ready: "text-brand-text", needs_you: "text-red-text", assistant: "text-brand-text", answered: "text-muted", done: "text-green-text" };
const chip = "inline-flex min-h-11 shrink-0 items-center gap-1 whitespace-nowrap rounded border px-2 text-xs md:px-2";

const href = (base: string, filter: ChatFilter, q: string, id: string | null) => {
  const p = new URLSearchParams();
  if (filter !== "all") p.set("filter", filter);
  if (q) p.set("q", q);
  const s = p.toString();
  return `${base}/chats${id ? `/${id}` : ""}${s ? `?${s}` : ""}`;
};

/**
 * The left column of the Chats page (approved mock): the filters (All 18 · Needs you 2 · By assistant 14 · Done) in one row, then the chats newest first, each with a coloured avatar, the name, the time ("9:44", "Yesterday", "Mon"), the last words and who handled it: "Reply ready for you"
 * (orange), "Answered by assistant" (orange), "Needs you" (red), or how it ended ("Visit booked", green). The open chat is peach. A dot marks something new. The customer's number is not shown. Plain links, no script.
 */
export function ChatList({ words, base, filter, q, chats, waiting, selectedId, now, olderHref, partial = false }: ChatListProps) {
  const t = makeT(words);
  const rows = chats.map((c) => ({ c, h: chatHandling(c, waiting.has(c.lead_id)) }));
  const counts = filterCounts(rows.map((r) => r.h.state));
  const shown = rows.filter((r) => inFilter(r.h.state, filter));
  return (
    <section className="flex min-h-0 min-w-0 flex-col" data-chats="list" aria-label={t("chats6.list")}>
      <nav aria-label={t("chats6.filters")} className="flex flex-nowrap gap-1 overflow-x-auto border-b border-line p-3 [scrollbar-width:none] max-md:gap-1.5 max-md:p-2" data-part="chat-filters">
        {CHAT_FILTERS.map((f) => (
          <Link key={f} href={href(base, f, q, selectedId)} aria-current={filter === f ? "true" : undefined} data-filter={f} className={`${chip} ${filter === f ? "border-ink bg-transparent font-semibold text-ink shadow-[0_0_0_1px_var(--v2-ink)]" : "border-line bg-surface text-ink hover:bg-surface-2"}`}>
            {t(`chats6.f.${f}`)}
            {!partial && (f !== "done" || counts.done > 0) ? <span className="tabular-nums">{counts[f].toLocaleString("en-IN")}</span> : null}
          </Link>
        ))}
      </nav>
      {shown.length === 0 ? (
        <p className="m-0 p-4 text-sm text-muted" data-part="chats-none">
          {t("chats6.none")}
        </p>
      ) : (
        <KeepListPlace className="m-0 min-h-0 flex-1 list-none overflow-y-auto p-0">
          {shown.map(({ c, h }) => {
            const raw = leadTitle(c.display_name ?? c.name ?? c.company, null, t("wa.chats.customer"));
            // "Customer ending 123" is cut off before its digits in a narrow row, so every such row looked the same: the digits come last and short ("Customer …123")
            const ending = numberEnd(raw);
            const name = ending ? t("chats6.ending", { n: ending }) : raw;
            // "Answered" only when our reply really went (C1's reply_state, 25 Dec 2026): a reply that waits for the morning says so; no reply_state = as before
            const waitingWord = (h.state === "answered" || h.state === "assistant") && c.replyState && c.replyState !== "sent" ? replyWord(c, t) : null;
            const label = waitingWord ?? (h.state === "done" && h.outcome ? (words[`outcome.cat.${h.outcome}`] ?? t("chats6.row.done")) : t(`chats6.row.${h.state}`));
            const open = selectedId === c.lead_id;
            const av = avatarOf(name);
            return (
              <li key={c.lead_id} className="border-b border-line">
                <Link href={href(base, filter, q, c.lead_id)} aria-current={open ? "true" : undefined} data-unread={c.unread ? "yes" : undefined} data-handling={h.state} className={`flex gap-[11px] px-3.5 py-3 hover:bg-surface-2 max-md:py-2 ${open ? "bg-surface-2" : ""}`}>
                  <span aria-hidden="true" data-c={av.colour} className="ds-av inline-flex size-10 shrink-0 items-center justify-center rounded-full font-extrabold max-md:size-9">
                    {av.letter}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="flex items-baseline justify-between gap-2">
                      <span className="flex min-w-0 items-center gap-1.5">
                        {c.unread ? <span className="chat-badge size-2.5 shrink-0 rounded-full" role="img" aria-label={t("wa.chats.new")} /> : null}
                        <span className="truncate text-sm font-bold text-ink">{name}</span>
                        {/* a new chat nobody answered "Is this a customer?" for yet (C1 #1719) */}
                        {c.customerCheck === "ask" ? <span data-part="customer-new" className="shrink-0 rounded bg-surface-2 px-1.5 text-[11px] font-bold text-brand-text">{t("nc.new")}</span> : null}
                      </span>
                      <span className="shrink-0 text-[11.5px] text-muted">{chatTime(c.last_at, now, t("chats6.yesterday"))}</span>
                    </span>
                    <span className="mt-[3px] block truncate text-[12.5px] text-muted max-md:mt-0">
                      {c.last_direction === "out" ? `${t("wa.chats.you")} ` : ""}
                      {c.preview === PHOTO_ONLY ? t("chats6.photo") : isDeleted(c.lastKind, c.preview) ? t("wa.deleted") : isUnsupported(c.lastKind, c.preview) ? t("wa.unsupported.short") : c.preview}
                    </span>
                    <span className="mt-1 flex flex-wrap gap-x-2 max-md:mt-0">
                      <span className={`text-[11px] font-bold ${TONE[h.state]}`} data-part="handled-by">
                        {label}
                      </span>
                      {c.stopped ? <span className="text-[11px] font-bold text-red-text">{t("wa.chats.stopped")}</span> : null}
                    </span>
                  </span>
                </Link>
              </li>
            );
          })}
        </KeepListPlace>
      )}
      {olderHref ? (
        <Link href={olderHref} className={`${quietButton} self-start`}>
          {t("wa.chats.older")}
        </Link>
      ) : null}
    </section>
  );
}

/** The row's word for our reply that has not gone yet (C1's reply_state): the night (with the time when the API gives it), on its way, or waiting for an OK. */
function replyWord(c: { replyState?: string | null; goesAt?: string | null; holdReason?: string | null }, t: (k: string, v?: Record<string, string | number>) => string): string {
  if (c.holdReason === "window_closed") return t("chats6.row.window");
  if (c.replyState === "waiting_morning") {
    const when = c.goesAt ? goesWhen(c.goesAt) : null;
    return when ? t(when.day === "today" ? "wa.goes.today" : when.day === "tomorrow" ? "wa.goes.tomorrow" : "wa.goes.at", { time: when.time }) : t("chats6.row.morning");
  }
  return c.replyState === "waiting_approval" ? t("chats6.row.reply_ready") : t("chats6.row.sending");
}
