import type { OutboxCategory, OutboxFlag, OutboxLanguage, OutboxMessageLanguage } from "@/lib/api/outbox";
import type { CallBackField } from "@/lib/calls/call-back";
import type { VisitAsked } from "@/lib/calls/visit-asked";
import type { AgentStatus, NeedsYouItem as ApiNeedsYouItem, RecentStep } from "@/lib/api/today";

/**
 * What the Today and Office screens draw. The shapes ARE lib/api's (`getToday()` and `getAgentsStatus()`, Job AD): the screens only add where "Open" goes (`href`, worked out from the
 * item's `target` by the page's data file). Money is in paise. A part that cannot be read is null and the screen says "Not available yet" in its place: nothing is guessed.
 */
export type { NeedsYouKind } from "@/lib/api/today";
/**
 * The kinds that are decided on another page: their card says what it is and "Open" goes to the page that decides. The last four are Lead Desk's: a hot lead nobody has called back, a calling plan (or a task) waiting for the
 * Owner's one approval, callbacks that are due, and calling paused by a limit. The first two of them come from the API; the others are read by the page's data file (`lead-desk-today.ts`) and have no `target`.
 */
export type ClassicKind = import("@/lib/billing/reply-kinds").ReplyKind | "quote_approval" | "followup_due" | "order_money_held" | "hot_lead_waiting" | "plan_waiting" | "callback_due" | "outreach_paused" | "prospect_waiting" | "material_quote_approval" | "campaign_approval" | "fees_overdue" | "voice_credits" | "credits_low" | "line_renewal" | "plan_upsell" | "enquired_again" | "crm_push_failing" | "indiamart_key_expired" | "two_step_off" | "phone_needs_prices" | "support_asks" | "whatsapp_payment_needed" | "visit_change_requested" | "refusal_to_check" | "auto_replies_paused" | "unknown_item";
/** `plan_upsell` (plan tiers, owner decision 4 Nov): ONE short row for the Owner and Admin of a Lead Desk workspace, "Find new retailers near you · part of AI Workforce", that opens Settings -> Plan. Made by `lead-finder-today.ts`; never counted as waiting. */
/** `prospect_waiting` (the Lead Finder, job lead-finder part D): a new business the Researcher left for the person ("Sri Sai Constructions · fit 64 · low stock"); read by the page's data file (`lead-finder-today.ts`), its helper is the Lead Finder. */
export type NeedsYouItem = Omit<ApiNeedsYouItem, "kind" | "target" | "agent"> & {
  kind: ClassicKind;
  agent: ApiNeedsYouItem["agent"] | "lead_finder";
  href: string;
  target?: ApiNeedsYouItem["target"];
  /** How many things the row stands for (the Lead Finder's "11 more prospects" row: 11); absent = 1. The count of "Needs you" adds these, so it is the number of things that wait, not of rows. */
  count?: number;
  /** The short line of the one-line row when it is not `summary` (a prospect: "Jayanagar · 4.6★ · fit 93"; the opened card keeps `summary`). */
  rowLine?: string;
  /** a caller asked to MOVE or CANCEL a visit (C1, 27 Dec 2026): which wish, and whether it was clear on the call (`clear` false: call first). Absent: the API's list could not be read, the row only opens the call. */
  visitChange?: { wish: "move" | "cancel"; clear: boolean; /** what changes, worded on the server ("Mon 28 Dec, 11 am → Tue 29 Dec, 4 pm"); null when the visit's time was not sent */ line: string | null; /** a move needs the new time the caller agreed; without it only the call and "Leave it" are offered */ acceptable: boolean };
  /** A Lead Finder business (owner, 5 Nov): its area, rating and fit after the name ("Jayanagar · 4.6★ · fit 93"), "Needs OK" as a small badge when it is one of the first calls, and Call / Skip on the row. */
  prospect?: { area: string | null; rating: number | null; needsOk: boolean; /** For "Call from your phone" (a tel: link); null = no number. */ phone?: string | null; /** The lead made from this business, when there is one ("Plan a visit" opens the visits page for it). */ leadId?: string | null };
};
/** How many things a card stands for in the count of "Needs you" (a "11 more prospects" row is 11; a caller who asked in five calls for the same visit is one). */
export const weightOf = (c: NeedsCard): number => (c.type === "item" && typeof c.item.count === "number" && c.item.count > 0 ? c.item.count : 1);
export type RecentItem = RecentStep & { href: string };
export type AgentRow = AgentStatus;
/**
 * A worker of a Lead Desk workspace, as "Your team" draws it, from the real state of its part (the leads, the calling plans and rules, the tasks). `text` is the one status line in the person's language, already made by the server;
 * `at` is when it last did something (ISO 8601). `off` = its part is switched off for this workspace; `not_available` = it could not be read.
 */
export type DeskWorker = { key: "leads" | "calls" | "rules" | "tasks"; state: "idle" | "working" | "off" | "not_available"; name: string; text: string | null; at: string | null };
export type TodayCards = { waiting: number | null; money_held_paise: number | null; orders_open: number | null };

/** The words of a WhatsApp message held for approval, as the card shows them. Only a person who may decide it is given them (the API sends them to the Owner and Admin only). */
export type OutboxCardMessage = { text: string; language: OutboxMessageLanguage; category: OutboxCategory; flags: OutboxFlag[]; /** The API's closed word for why it waits: the card says it in our own words. */ reason?: string; /** The API's English sentence, for a reason this app does not know. */ reasonText: string; /** An English gloss of the words (job BB), or null. */ gloss: string | null; /** The photos the message carries (a catalogue send), in order. */ media: { position: number; thumb_url: string | null }[] };
/** Why a call was asked for, as the card shows it, and the language the customer is spoken to in (the visit offer goes out in it). */
export type CallCardRequest = { reason: string; language: OutboxLanguage };
/** A visit Agent OWL proposed (booked, not confirmed): the card asks the person to confirm it, move it or cancel it. `startsAt` is ISO 8601. */
export type ProposedVisit = { who: string; customer: string | null; city: string | null; startsAt: string; partySize: number; purpose: string | null };

/** One card of "Needs you". `key` is unique in the list; `at` is ISO 8601. */
export type NeedsCard =
  | { type: "item"; key: string; at: string; item: NeedsYouItem }
  | { type: "outbox"; key: string; at: string; id: string; customer: string | null; city: string | null; message: OutboxCardMessage | null }
  | { type: "call"; key: string; at: string; id: string; customer: string | null; city: string | null; request: CallCardRequest | null }
  | { type: "visit"; key: string; at: string; id: string; visit: ProposedVisit }
  /**
   * A caller asked to talk to a person (C1 #347; `visitAt` null) or agreed a visit time on the call (C1 #354; `visitAt` the ISO time, `bookHref` Visits on that day and time). Call back opens the lead (null: the call has no lead),
   * Done takes it off. `gist`: the call's short summary (the API's English), null when unknown.
   */
  /** A plan that left out people whose consent is unknown ("12 people need to agree first"): they are not called; the Owner asks them on WhatsApp or confirms they agreed (owner, 14 Nov; C1's `GET /tasks/ask-first`). `asked` = how many already got a WhatsApp ask. */
  | { type: "ask_first"; key: string; at: string; taskId: string; goal: string; channel: "call" | "whatsapp" | "both" | null; people: number; asked: number }
  /**
   * What the shop told a customer it would come back to (C1, 15-16 Nov; `GET /price-asks`): "Price asked: X" (`kind` price: the assistant could not state a price) or "Promised: X" (`follow_up`: "we will check / send / confirm"). `neededBy` is the day the customer named (YYYY-MM-DD, India time) or null; `leadHref` opens the chat; Done = answered.
   */
  | { type: "promise"; key: string; at: string; id: string; kind: "price" | "follow_up"; item: string; customer: string | null; neededBy: string | null; chatHref: string | null }
  | { type: "person"; key: string; at: string; id: string; /** the other calls in which the same person asked for the same visit time (visit-group.ts): one row, settled together */ also?: readonly string[]; /** the call was a test call (C1 #1709, item 25): the card says "From a test call"; absent = a real call, or an older API */ test?: true; /** a follow-up a call promised (follow_up_owed): the server\'s sentence saying why, and the call to open */ followUp?: { why: string; callHref: string }; /** a caller nobody could help (hung_up): how long they were on the line and how often they called; `through` false = we could not take the call; null = say the server's sentence */ hungUp?: { through: boolean; seconds: number; calls: number } | null; customer: string | null; city: string | null; /** the number of the caller who asked to be called back (C1, 1 Dec 2026): undefined = the API did not send it, null = none kept */ callBack?: CallBackField; leadHref: string | null; gist: string | null; visitAt: string | null; bookHref: string | null; /** "Book this visit" (C1, 22 Dec 2026): the call's `visit_asked` and the caller's name to prefill; absent = the API sent no `visit_asked` (an older API, or the call asked for no visit): the card is as before */ book?: { asked: VisitAsked; name: string | null; /** the workspace's address ("/app/tenants/<id>"), for the Visits link after a booking */ base: string } };

/**
 * The outbox log of the last 24 hours, boiled down (components/v2/app/today/digest.ts). `none` = the person may not read the log (a Viewer); `error` = it could not be read.
 * `lines` are the "Done while you slept" lines, at most four, biggest first; `sent` and `held` feed the Agent OWL's overnight line.
 */
export type DigestKind = OutboxCategory | "quiet";
export type DigestLine = { kind: DigestKind; n: number; /** "quiet" only: "9:00", the hour the messages go out. */ time?: string };
export type Digest = { state: "ready"; sent: number; held: number; lines: DigestLine[] } | { state: "none" } | { state: "error" };

/**
 * A visit to the shop today, as "At the store today" draws it (`GET /visits/today`). `starts_at` is ISO 8601 (the section shows it in the Indian day); `extra` is how many people come with the named
 * one; `topic` is one short line ("Bridal sarees"); `here` = the customer has arrived.
 */
export type StoreVisit = { id: string; starts_at: string; who: string; extra: number; topic: string | null; status: "confirmed" | "reminder_sent" | "requested"; here: boolean };
/**
 * The store today: the visits still to come or here now, and the state of the rest of the day from the slots: `free` (with `nextFree`, the first free time still to come, ISO), `full` (every time left is taken),
 * `closed` (the shop is closed today) or `unknown` (the slots could not be read: the line is not drawn).
 */
export type StoreToday = { visits: StoreVisit[]; slots: "free" | "full" | "closed" | "unknown"; nextFree: string | null };

/** The role of the person on this workspace: the cards show only the actions it may take (the API checks again). */
export type Role = "owner" | "admin" | "sales" | "viewer";

export type TodayData = {
  cards: TodayCards;
  /** null = Today could not be read. */
  needs: NeedsCard[] | null;
  recent: RecentItem[] | null;
  team: AgentRow[] | null;
  /** The workers of a Lead Desk workspace (what "Your team" draws instead of the shop's helpers). null = this workspace has none (the helpers are drawn); a worker that could not be read says so in its own row. */
  deskTeam: DeskWorker[] | null;
  /** The store today. null = not asked (the section is not drawn); `error` = it could not be read (the section says so). */
  store: ({ state: "ready" } & StoreToday) | { state: "error" } | null;
  /** The share of this week's AI allowance used (0 to 100), for the usage card. Owner and Admin only: null = not asked; `error` = could not be read. */
  week: { percent: number } | "error" | null;
  /** C1's "3 sent on request today" (a server sentence); null = none to say. */
  sentOnRequest?: { count: number; sentence: string } | null;
  /** Whether sending is stopped for the whole system (the operator's kill switch). Owner and Admin only: null = not asked, or could not be read (no banner is drawn for what is not known). */
  sending: { stopped: boolean } | null;
  /** One promise for the last 24 hours of the outbox, never rejected: the overnight line and "Done while you slept" read it under a Suspense each. null = not asked. */
  digest: Promise<Digest> | null;
};
export const NOTHING_TODAY: TodayData = { cards: { waiting: null, money_held_paise: null, orders_open: null }, needs: null, recent: null, team: null, deskTeam: null, store: null, week: null, sending: null, digest: null };
/** The words of the screen: the page resolves them in the person's language (server side) and passes this function. */
export type T = (key: string, vars?: Record<string, string | number>) => string;
