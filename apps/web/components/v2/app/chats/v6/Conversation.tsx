"use client";

import { ASK_EVENT } from "@/components/v2/app/today/ask/ask-event";
import { ArrowUp, ChevronDown, ChevronLeft, ChevronUp, Clock, Info, Maximize2, Minimize2, Phone, Search, UserRound, X } from "lucide-react";
import { IntentLink as Link } from "../../NavGroups"; // (prefetched when a pointer or a finger comes near, never all at once: a refresh of this screen empties the router cache and every Link in sight would be asked for again)
import { useRouter } from "next/navigation";
import * as React from "react";

import { Orb } from "@/components/v2/Orb";
import { MessagePhotos } from "@/components/v2/app/catalogue/MessagePhotos";
import { TeachThis, type TeachActions } from "@/components/v2/app/ds/TeachThis";
import { NewPill, useStickyScroll } from "@/components/v2/app/ds/sticky-scroll";
import type { DecisionResult } from "@/components/v2/app/today/actions-types";
import type { QueuedHello, QueuedMessage } from "@/lib/api/chat-queue";
import type { ChatTemplate, Thread, ThreadItem } from "@/lib/api/whatsapp";
import { avatarOf, chatTime, dayTime, filledPreview, PHOTO_ONLY, windowClosedAt } from "@/lib/chats/display";
import { senderKey, sentByAssistant } from "@/lib/chats/handling";

import { FailureNote } from "../../cc/FailureNote";
import { pillClass, type Failed } from "../../cc/kit";
import { indiaClock, indiaDay } from "../../today/time";
import { fieldTextarea } from "../../ui";
import { makeT, type Words } from "../../words";
import { VoiceMic } from "../../voice-input/LazyVoiceMic";
import { ChatPhotos, CustomerPhotoView } from "./ChatPhotos";
import { useChatLayout } from "./ChatLayout";
import { CustomerCheck, type CustomerActions } from "./CustomerCheck";
import { ReplyBox } from "./ReplyBox";
import { useTyped } from "./typed";
import { clearSent, dropId, sendId, unanswered } from "@/lib/chats/typed-store";
import { keepPicked, readPicked } from "@/lib/chats/picked-store";
import { replyWords } from "./reply-words";
import { QueueComposer } from "./queue/LazyQueueComposer";
import type { QueueActions } from "./queue/QueueComposer";
import { NEVER_MADE } from "./queue/queue-model";
import { chronological, failureWord, LANGS, OUT_TONE, outState } from "../../whatsapp/wa-model";
import { nightLine } from "../../whatsapp/night-line";
import { MAX_CHAT_PHOTOS, MAX_CHAT_ITEMS, type PhotoItem } from "@/lib/chats/photos";
import { batchesOf } from "@/lib/catalogue/select-send";
import { isDeleted, isUnsupported } from "@/lib/chats/when";
import { AddPhotos } from "./AddPhotos";
import type { ReplyResult, ReplyState } from "../../whatsapp/wa-types";
import { quietButton } from "@/components/v2/quiet-button";

/** The reply of the assistant that waits for the owner's OK (an outbox message with status needs_approval for this chat). */
export type WaitingReply = { id: string; /** the outbox's closed reason word (C1): "gst_not_said" leads to the shop's one GST question */ reason?: string; /** who wrote it: a person (`owner`) or the assistant; a person's own message that waits is never called the assistant's reply */ source?: string; text: string; language: string; media: { position: number; thumb_url: string | null }[]; reasons: string[] };
type Out<T> = { ok: true; data: T } | Failed;
export type ConversationActions = {
  /** `sendNow`: the Owner or an Admin pressed Send on their own words; one press sends them when the saved message has no flag and waits for nothing but a person's OK (the API decides; lib/outbox/one-press.ts) */
  reply: (messageId: string, text: string, language: string, sendNow?: boolean) => Promise<Out<ReplyResult>>;
  /** What became of a reply whose answer was lost: read only. */
  replyState: (messageId: string) => Promise<Out<ReplyState>>;
  /** An approved template to this chat (the 24 hour window is closed): its id only, never words. */
  sendTemplate: (templateId: string) => Promise<Out<ReplyResult>>;
  /** "Add photos" > "From what you sell": the items that have a photo, and a reply with the chosen items' photos (at most 4; price only when asked). null = not offered (an older screen or a person who may not write). */
  photoItems?: (() => Promise<Out<PhotoItem[]>>) | null;
  replyPhotos?: ((messageId: string, text: string, language: string, itemIds: string[], withPrice: boolean, sendNow?: boolean) => Promise<Out<ReplyResult>>) | null;
  markRead: () => Promise<Out<null>>;
  approve: (id: string) => Promise<DecisionResult>;
  reject: (id: string) => Promise<DecisionResult>;
  edit: (id: string, text: string) => Promise<DecisionResult>;
  setAssistant: ((on: boolean) => Promise<{ ok: true; on: boolean } | { ok: false; error: string }>) | null;
};
export type ConversationProps = {
  /** false = the chat was put beside the list by the page, not opened by the person: it is not marked read (default true) */
  autoRead?: boolean;
  words: Words;
  /** the signed-in person: what they typed is kept for them alone */
  userId: string;
  leadId: string;
  name: string;
  thread: Thread;
  waiting: WaitingReply | null;
  /** Owner and Admin send, edit and decline the waiting reply; Sales reads it */
  canDecide: boolean;
  /** the price page and its GST question are switched on (PRICE_SAVE_SCREENS): only then is there a page for "Answer the GST question" to lead to */
  gstScreens?: boolean;
  /** may send, edit and decline the waiting message of this chat (C1 #1849: Sales too, where the API says so); default = `canDecide`. It never opens the owner-only links (approvals, templates, setup). */
  canJudge?: boolean;
  canReply: boolean;
  /** WhatsApp is not connected for this business: said above the box before anyone types, and nothing can be sent (missing = not known: the box works as before) */
  notConnected?: boolean;
  /** the shop kept its WhatsApp app on its phone, so a customer's photo can be opened there */
  phoneApp?: boolean;
  /** The approved templates for this chat, read only while the 24 hour window is closed: a list (empty = none approved), null = could not be read, undefined = not read (the window is open). */
  templates?: readonly ChatTemplate[] | null;
  /** CHAT_QUEUE_SCREENS: the composer queue. undefined = off (the old template picker for a closed window); null = on, nothing queued; else the message that waits (an ended one is already left out). */
  queued?: QueuedMessage | null;
  /** the hello that goes before a queued message, shown before Send; null = not known (an older API) */
  hello?: QueuedHello | null;
  /** (also passed while the window is open: a queued message whose answer was lost is asked about before the same words are sent) */
  queue?: QueueActions;
  assistantOn: boolean;
  /** the switch is drawn (the flag) and the person may flip it */
  switchState: "hidden" | "locked" | "free";
  teach: TeachActions | null;
  /** "Is this a customer?" / "Not a customer" (C1 #1719): null = not offered here */
  customer?: CustomerActions | null;
  actions: ConversationActions;
  backHref: string;
  cardHref: string;
  /** the customer's page (where a call is made from), the source in words, and the moment the page is drawn (ms) */
  customerHref: string;
  source: string | null;
  now: number;
  /** this is the staging system (lib/screens/preview.ts `previewAllowed`): the line that WhatsApp sending is a sample there is shown under the waiting reply; never in production */
  staging?: boolean;
};

const REFRESH_MS = 20_000;
const REFRESH_IDLE_MS = 40_000; // the pace after ten minutes without a touch
const ACTIVE_FOR_MS = 10 * 60_000;
const b1 = "inline-flex min-h-11 items-center justify-center rounded-xl bg-brand px-3.5 text-[13px] font-bold text-on-brand disabled:opacity-60";
const b2 = "inline-flex min-h-11 items-center justify-center rounded-xl border border-line bg-surface px-3.5 text-[13px] font-semibold text-ink hover:bg-surface-2 disabled:opacity-60";

/**
 * The middle column of the Chats page (design system v6): the chat's bubbles (the assistant's marked "sent by assistant", "Teach this" under each of them), the next reply in a glowing "REPLY READY · WAITING FOR YOUR OK" card with its words and catalogue photos and
 * Send / Edit / Write my own, the composer ("Type a message, or tell your assistant what to reply…", the mic, attach) and the per-chat "Assistant: on/off". Everything goes through the EXISTING outbox: Send is the approve (second factor, every rule re-checked), Edit is the
 * edit of a waiting message, Write my own declines the draft once your own words go. The auto-send policy decides what needs approval; nothing here skips it. WhatsApp sending is mocked on staging (and only there says so under the waiting reply), and Attach is a sample (nothing is attached or sent). The customer's number is not shown.
 */
const subscribeNothing = (): (() => void) => () => {};

/** Where the browser keeps whether the reply box is folded (a private window or blocked storage: it lasts for this page only). */
const COMPOSER_KEY = "sme.chat.composer";
let composerHere: boolean | null = null;
const composerListeners = new Set<() => void>();
const subscribeComposer = (l: () => void) => {
  composerListeners.add(l);
  window.addEventListener("storage", l);
  return () => {
    composerListeners.delete(l);
    window.removeEventListener("storage", l);
  };
};
const composerFolded = (): boolean => {
  try {
    return window.localStorage.getItem(COMPOSER_KEY) === "closed";
  } catch {
    return composerHere ?? false; // storage blocked: this page's own choice
  }
};
const setComposerFolded = (next: boolean) => {
  composerHere = next;
  try {
    window.localStorage.setItem(COMPOSER_KEY, next ? "closed" : "open");
  } catch {
    /* storage off: kept for this page */
  }
  composerListeners.forEach((l) => l());
};

/**
 * The line that says what Send came to survives the page drawing the chat again (recheck N6): a waiting reply that appears after a one-press refusal changes the chat's key, so the chat is drawn anew; the line is kept here, per chat, for a
 * short while and shown again once. Nothing is stored outside this tab.
 */
const SAID_MS = 30_000;
const saidHere = new Map<string, { ok: boolean; text: string; at: number }>();
function takeSaid(leadId: string): { ok: boolean; text: string } | null {
  const kept = saidHere.get(leadId);
  saidHere.delete(leadId);
  return kept && Date.now() - kept.at < SAID_MS ? { ok: kept.ok, text: kept.text } : null;
}
const keepSaid = (leadId: string, v: { ok: boolean; text: string } | null) => (v ? saidHere.set(leadId, { ...v, at: Date.now() }) : saidHere.delete(leadId));

export function Conversation(p: ConversationProps) {
  const t = makeT(p.words);
  // "Ravi" for "Ravi Kumar": the window note and the composer speak to the customer by first name (owner, 18 Nov); without a name, "the customer"
  const [previewAll, setPreviewAll] = React.useState(false); // the template preview shows two lines; "Show all" opens it
  const closedAt = windowClosedAt(p.thread.items, p.thread.window_expires_at);
  const first = p.name.trim().split(/\s+/)[0] || t("chats6.the_customer");
  // a template shows a plain name (lead_ack = "Thanks for your enquiry"); an internal name this app has no word for shows as readable words
  const tplTitle = (x: { name: string; purpose?: string | null }): string => {
    const own = p.words[`chats6.tplname.${x.name}`] ?? (x.purpose ? p.words[`chats6.tplname.${x.purpose}`] : undefined);
    if (own) return own;
    const plain = x.name.replace(/_/g, " ").trim();
    return plain.charAt(0).toUpperCase() + plain.slice(1);
  };
  const router = useRouter();
  const id = React.useId();
  const { key: typedAt, text, setText, language, setLanguage } = useTyped(p.userId, p.leadId);
  const off = p.notConnected === true;
  const [own, setOwn] = React.useState(false);
  const [editing, setEditing] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState<string | null>(null);
  const [said, setSaidState] = React.useState<{ ok: boolean; text: string } | null>(() => takeSaid(p.leadId));
  const setSaid = (v: { ok: boolean; text: string } | null) => {
    setSaidState(v);
    keepSaid(p.leadId, v);
  };
  const [failure, setFailure] = React.useState<Failed | null>(null);
  const [on, setOn] = React.useState(p.assistantOn);
  // the spot in the profile panel of the one "Not a customer" button (null on the server and until the page has it)
  const checkSlot = React.useSyncExternalStore(subscribeNothing, () => document.querySelector<HTMLElement>('[data-part="profile-check-slot"]'), () => null);
  const layout = useChatLayout();
  const [infoOpen, setInfoOpen] = React.useState(false);
  const [searching, setSearching] = React.useState(false);
  const [sq, setSq] = React.useState("");
  const [hitAt, setHitAt] = React.useState(0);

  const [waitingText, setWaitingText] = React.useState(p.waiting?.text ?? "");
  const composer = React.useRef<HTMLDivElement>(null);
  const boxRef = React.useRef<HTMLTextAreaElement>(null);
  // the reply box can be folded to one bar so the conversation gets the room (owner 5 Dec 2026); the choice is kept in this browser; a draft, a reply action or dictation opens it. `peek` is the person's own opening in this visit (a draft, a reply action); no effect sets state here
  const folded = React.useSyncExternalStore(subscribeComposer, composerFolded, () => false);
  const [peek, setPeek] = React.useState(text !== "");
  const open = !folded || peek;
  const setFolded = (next: boolean) => {
    setComposerFolded(next);
    setPeek(false);
  };
  const reveal = () => {
    setPeek(true);
    window.requestAnimationFrame(() => boxRef.current?.focus());
  };
  // one id per draft (review of #1716, recheck N2): the id is kept WITH what it was made for (the words and the language); pressing Send again after a lost answer is the same message (the outbox replays it), never a second one;
  // anything changed (the words, the language, "write again") is a new id, so a retry never meets a conflict
  // (kept with the typed words in lib/chats/typed-store.ts, so it also survives the chat being drawn anew; an emptied box drops it, L1)
  const sending = React.useRef(false);
  // the items chosen under "Add photos" (their photos go with the next reply)
  // (kept beside what is typed: the chat is drawn anew when its waiting reply goes or changes, and the photos chosen for the person's own reply stay)
  const [picked, setPickedState] = React.useState<PhotoItem[]>(() => [...readPicked(typedAt).items]);
  const [withPrice, setWithPriceState] = React.useState(() => readPicked(typedAt).withPrice);
  const setPicked = (items: PhotoItem[]) => {
    setPickedState(items);
    keepPicked(typedAt, { items });
  };
  const setWithPrice = (on: boolean) => {
    setWithPriceState(on);
    keepPicked(typedAt, { withPrice: on });
  };
  const photoTry = React.useRef<{ key: string; ids: string[]; went: number } | null>(null);
  const edit = (v: string) => {
    setText(v);
    if (v !== "") setPeek(true);
  };
  const [tplId, setTplId] = React.useState<string | null>(null);
  const queueMode = !p.thread.window_open && p.queued !== undefined && p.queue !== undefined;
  const templateMode = !queueMode && !p.thread.window_open && p.templates !== undefined;
  const { leadId } = p;
  const went = React.useCallback(() => {
    setSaidState(null); // the queue's box says what happened: an older line ("we could not confirm it") no longer stands
    keepSaid(leadId, null);
    router.refresh();
  }, [router, leadId]);
  const tpl = p.templates?.find((x) => x.id === tplId) ?? p.templates?.[0] ?? null;
  React.useEffect(() => {
    if (p.autoRead !== false && p.thread.items.some((i) => i.direction === "in")) void p.actions.markRead();
    // The page reads itself again every 20 s while it is in front and the person has done something in the last ten minutes (a customer's message must not wait): after ten minutes of nothing at 40 s; behind another tab not at all, and at once when it
    // comes back, and at once at the person's first touch after such a pause (job fast-taps, 1 Jan 2027). A cheap "changed since" mark would let it ask more often and refresh only on a change; it does not exist yet.
    let lastActive = Date.now();
    let lastRefresh = Date.now();
    let timer: ReturnType<typeof setTimeout>;
    const visible = () => document.visibilityState === "visible";
    const pace = () => (Date.now() - lastActive > ACTIVE_FOR_MS ? REFRESH_IDLE_MS : REFRESH_MS);
    const readAgain = () => {
      lastRefresh = Date.now();
      router.refresh();
    };
    const tick = () => {
      if (visible()) readAgain();
      timer = setTimeout(tick, pace());
    };
    const restart = (ms: number) => {
      clearTimeout(timer);
      timer = setTimeout(tick, ms);
    };
    const onActivity = () => {
      const paused = Date.now() - lastActive > ACTIVE_FOR_MS;
      lastActive = Date.now();
      if (paused && visible()) {
        readAgain();
        restart(REFRESH_MS);
      }
    };
    const onBack = () => {
      if (!visible()) return;
      if (Date.now() - lastRefresh > 5_000) readAgain();
      restart(pace());
    };
    timer = setTimeout(tick, REFRESH_MS);
    const touches = ["pointerdown", "keydown", "touchstart", "scroll"] as const;
    for (const e of touches) window.addEventListener(e, onActivity, { capture: true, passive: true });
    document.addEventListener("visibilitychange", onBack);
    window.addEventListener("focus", onBack);
    return () => {
      clearTimeout(timer);
      for (const e of touches) window.removeEventListener(e, onActivity, { capture: true });
      document.removeEventListener("visibilitychange", onBack);
      window.removeEventListener("focus", onBack);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [p.leadId]);

  const items = chronological(p.thread.items).filter((m) => !(p.waiting && m.id === p.waiting.id));
  // search inside this chat (the messages that were read): the words anywhere in a message, a jump between the hits
  const needle = sq.trim().toLowerCase();
  const hits = needle ? items.filter((m) => m.text.toLowerCase().includes(needle)).map((m) => m.id) : [];
  const hitNow = hits.length ? hits[Math.min(hitAt, hits.length - 1)] : null;
  React.useEffect(() => {
    if (hitNow) document.querySelector(`[data-msg="${hitNow}"]`)?.scrollIntoView({ block: "center" });
  }, [hitNow]);
  // the thread follows the newest message; a reader who scrolled up is left alone and gets a "↓ New" pill (owner, 14 Nov)
  const { ref: threadRef, onScroll: onThreadScroll, unseen: threadUnseen, toBottom: threadToBottom } = useStickyScroll<HTMLOListElement>(`${items.length}:${items.length > 0 ? items[items.length - 1].id : ""}:${p.waiting?.id ?? ""}`, p.leadId);
  const result = (r: ReplyResult): string => replyWords(r, t, p.words, undefined, p.thread.window_expires_at);
  async function decide(what: "approve" | "reject") {
    if (!p.waiting) return;
    setBusy(what);
    setFailure(null);
    setSaid(null);
    const r = await (what === "approve" ? p.actions.approve(p.waiting.id) : p.actions.reject(p.waiting.id)).catch(() => ({ ok: false as const, error: t("today.err.generic") }));
    setBusy(null);
    if (!r.ok) return setSaid({ ok: false, text: r.error });
    setSaid({ ok: true, text: r.message });
    router.refresh();
  }
  // "Don't send" (owner, 31 Dec 2026: "I need to cancel this dialog box, but no option"): the waiting reply is declined, nothing is sent, the box goes at once (and comes back with its words if the decline fails). The same decline "Write my own" already does.
  const [dismissed, setDismissed] = React.useState<string | null>(null);
  async function dismiss() {
    if (!p.waiting) return;
    const id = p.waiting.id;
    setDismissed(id);
    setBusy("reject");
    setFailure(null);
    setSaid(null);
    const r: Awaited<ReturnType<typeof p.actions.reject>> = await p.actions.reject(id).catch(() => ({ ok: false as const, error: t("today.err.generic") }));
    setBusy(null);
    if (!r.ok) {
      setDismissed(null);
      if (r.stale) router.refresh(); // (the reply was decided or changed meanwhile: read the chat again, the box then shows what is true)
      return setSaid({ ok: false, text: r.error });
    }
    setSaid({ ok: true, text: t("chats6.ready.dismissed") });
    router.refresh();
  }
  async function saveEdit() {
    if (!p.waiting) return;
    setBusy("edit");
    const r = await p.actions.edit(p.waiting.id, waitingText).catch(() => ({ ok: false as const, error: t("today.err.generic") }));
    setBusy(null);
    if (!r.ok) return setSaid({ ok: false, text: r.error });
    if (r.text) setWaitingText(r.text);
    setEditing(null);
    setSaid({ ok: true, text: r.message });
  }
  async function send() {
    const words = text.trim();
    const photos = picked.length > 0 && p.actions.replyPhotos ? picked : [];
    if ((!words && photos.length === 0) || sending.current || off) return;
    sending.current = true;
    setBusy("reply");
    setFailure(null);
    setSaid(null);
    const messageId = sendId(typedAt, "reply", `${language}\u0000${words}${photos.length ? `\u0000${photos.map((x) => x.id).join(",")}\u0000${withPrice ? "p" : ""}` : ""}`);
    try {
      const before = unanswered(typedAt, "queue", words);
      if (before) {
        // the queue took these words and its answer was lost: the customer may have them already (M1). Asked with the SAME id, the API answers with that message, or says it has none; with the 24 hours open it can never make one
        const was = await p.queue?.queue(before, words, null).catch(() => null);
        if (was?.ok) {
          dropId(typedAt, "queue", before);
          const ended = was.data.status === "failed" || was.data.status === "expired" || was.data.status === "cancelled";
          if (!ended) clearSent(typedAt, words);
          setSaid({ ok: !ended, text: t(ended ? "chats6.said.ended" : "chats6.said.already") });
          return router.refresh();
        }
        if (!was || !NEVER_MADE.includes(was.refusal)) return setSaid({ ok: false, text: t("chats6.said.cannot_check") });
      }
      const batches = batchesOf(photos, MAX_CHAT_PHOTOS);
      // more than four items go as several messages in order; the first carries the typed words. Each message keeps its own id for THIS exact choice, so a second press after a failure sends only the rest and nothing twice
      const tryId = JSON.stringify([language, words, withPrice, photos.map((x) => x.id)]);
      if (photoTry.current?.key !== tryId) photoTry.current = { key: tryId, ids: batches.map((_, i) => (i === 0 ? messageId : crypto.randomUUID())), went: 0 };
      let r: Out<ReplyResult> | null = null;
      if (photos.length > 0 && p.actions.replyPhotos) {
        for (let i = photoTry.current.went; i < batches.length; i++) {
          r = await p.actions.replyPhotos(photoTry.current.ids[i], i === 0 ? words : "", language, batches[i].map((x) => x.id), withPrice, p.canDecide);
          const gone = r.ok && r.data.note !== "unconfirmed" && r.data.status !== "failed" && r.data.status !== "blocked";
          if (!gone) break;
          photoTry.current.went = i + 1;
          setPicked(photos.slice((i + 1) * MAX_CHAT_PHOTOS)); // what went leaves the strip; what did not stays
          if (i === 0) clearSent(typedAt, words);
          if (i + 1 < batches.length) setSaid({ ok: true, text: t("chats6.photos.progress", { done: i + 1, total: batches.length }) });
        }
      } else r = await p.actions.reply(messageId, words, language, p.canDecide);
      if (!r) return;
      if (!r.ok) return setFailure(r);
      if (r.data.note === "unconfirmed") return setSaid({ ok: false, text: result(r.data) }); // the words stay, and the same id makes a second press safe
      const notSent = r.data.status === "failed" || r.data.status === "blocked"; // it did not go: the words stay in the box
      if (own && p.waiting && !notSent) await p.actions.reject(p.waiting.id).catch(() => null); // your own words replace the assistant's draft
      dropId(typedAt, "reply", messageId);
      if (!notSent) {
        clearSent(typedAt, words);
        setOwn(false);
        setPicked([]);
        setWithPrice(false);
      }
      setSaid({ ok: !notSent, text: result(r.data) });
      router.refresh();
    } catch {
      setSaid({ ok: false, text: t("chats6.said.unconfirmed") }); // the answer was lost: it may have gone
    } finally {
      sending.current = false;
      setBusy(null);
    }
  }
  async function sendTemplate() {
    if (!tpl || off) return;
    setBusy("reply");
    setFailure(null);
    setSaid(null);
    const r = await p.actions.sendTemplate(tpl.id).catch((): Failed => ({ ok: false, kind: "unavailable", error: t("today.err.generic") }));
    setBusy(null);
    if (!r.ok) return setFailure(r);
    setSaid({ ok: r.data.status !== "failed" && r.data.status !== "blocked" && r.data.note !== "unconfirmed", text: result(r.data) });
    router.refresh();
  }
  async function flip() {
    if (!p.actions.setAssistant || p.switchState !== "free") return;
    const next = !on;
    setOn(next);
    const r = await p.actions.setAssistant(next).catch(() => ({ ok: false as const, error: "down" }));
    if (!r.ok) setOn(!next);
  }

  // a message that was not sent says WHY in one line (C1's closed reason or failure) and, when there is something the person can do, the next step as a button (owner, 16 Nov): a closed 24 hours -> pick a template; a failed send -> write it again; WhatsApp not set up -> set it up
  const setupHref = `${p.backHref.replace(/\/chats.*$/, "")}/integrations/whatsapp`;
  const pickTemplate = () => {
    const form = document.querySelector('[data-part="composer"]') as HTMLElement | null;
    form?.scrollIntoView({ block: "center", behavior: "smooth" });
    (document.getElementById(`${id}-tpl`) as HTMLElement | null)?.focus({ preventScroll: true });
  };
  const appBase = p.backHref.replace(/\/chats.*$/, "");
  const nextStepOf = (m: ThreadItem): NextStep | null => {
    if (m.direction !== "out") return null;
    // C1's `not_sent` (16 Nov) says why, what to try and which button; its `action` word picks the button
    if (m.notSent) {
      switch (m.notSent.action) {
        case "send_template":
          return p.canReply && templateMode ? { kind: "template", run: pickTemplate } : null; // (with the queue on there is no picker: the box is always there)
        case "open_approvals":
          return p.canDecide ? { kind: "link", href: `${appBase}/outbox`, label: "chats6.next.approvals" } : null;
        case "open_templates":
          return p.canDecide ? { kind: "link", href: `${appBase}/chats/templates`, label: "chats6.next.templates" } : null;
        case "open_settings":
          return p.canDecide ? { kind: "link", href: `${appBase}/integrations/whatsapp`, label: "chats6.next.settings" } : null;
        case "open_consent":
          return { kind: "link", href: p.customerHref, label: "chats6.next.consent" };
        case "check_number":
          return { kind: "link", href: p.customerHref, label: "chats6.next.number" };
        default:
          return null; // wait / none: nothing to press
      }
    }
    if (m.notSent === null && m.status !== "blocked" && m.status !== "failed") return null;
    // an API from before `not_sent`: read the closed reason and failure code here
    if (m.status !== "blocked" && m.status !== "failed") return null;
    const code = m.failure_code ?? m.delivery_error ?? m.reason ?? "";
    const closed = ["window_closed", "template_required", "no_inbound_window"].includes(code) || m.delivery_error === "window_closed";
    if (closed) return p.canReply && !p.thread.window_open && !queueMode ? { kind: "template", run: pickTemplate } : null;
    if (["not_configured", "no_key", "token_expired"].includes(code)) return p.canDecide ? { kind: "link", href: setupHref, label: "chats6.next.setup" } : null;
    if (["send_failed", "adapter_error", "timeout", "rejected", "rate_limited", "unreachable", "recipient_unreachable", "not_delivered_health", "spam_limited", "other_error"].includes(code)) {
      return p.canReply && !off && p.thread.window_open && !p.thread.stopped ? { kind: "again", run: () => { setText(m.text); reveal(); } } : null;
    }
    return null; // a customer who said STOP, no opt-in, a daily limit...: nothing the person can do from here; the reason says it
  };
  const day = (iso: string) => indiaDay(iso);
  const today = indiaDay(new Date(p.now).toISOString());
  const av = avatarOf(p.name);
  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col" data-chat="conversation" data-channel={p.thread.channel === "instagram" ? "other" : "whatsapp"} aria-label={p.name}>
      <header className="chat-bar flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line bg-surface px-[18px] py-3">
        <Link href={p.backHref} aria-label={t("chats6.back")} title={t("chats6.back")} className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-xl border border-edge bg-surface text-ink hover:bg-surface-2 lg:hidden" data-part="chat-back">
          <ChevronLeft aria-hidden="true" className="size-5 shrink-0" />
        </Link>
        {layout ? (
          <button type="button" onClick={() => layout.setProfile(!layout.profile)} aria-expanded={layout.profile} aria-label={layout.profile ? t("chats6.profile.close") : t("chats6.profile.open")} className="hidden min-w-0 flex-1 basis-0 items-center gap-3 rounded-xl text-left lg:flex" data-part="chat-profile-open">
            <span aria-hidden="true" data-c={av.colour} className="ds-av inline-flex size-10 shrink-0 items-center justify-center rounded-full font-extrabold">
              {av.letter}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-[15px] font-bold">{p.name}</span>
              <span data-chat-sub="" className="block truncate text-[12.5px] text-muted">{[t("chats6.channel"), p.source ? t("chats6.came_from", { source: p.source }) : null].filter(Boolean).join(" · ")}</span>
            </span>
          </button>
        ) : null}
        <span aria-hidden="true" data-c={av.colour} className={`ds-av ${layout ? "sm:inline-flex lg:hidden" : "sm:inline-flex"} hidden size-10 shrink-0 items-center justify-center rounded-full font-extrabold`}>
          {av.letter}
        </span>
        <Link href={p.cardHref} aria-label={t("chats6.profile.open")} className={`block min-w-[7.5rem] flex-1 basis-0 ${layout ? "lg:hidden" : ""}`} data-part="chat-card-link">
          <h2 className="m-0 truncate text-[15px] font-bold">{p.name}</h2>
          <p data-chat-sub="" className="m-0 truncate text-[12.5px] text-muted">{[t("chats6.channel"), p.source ? t("chats6.came_from", { source: p.source }) : null].filter(Boolean).join(" · ")}</p>
        </Link>
        <Link href={p.customerHref} className="hidden min-h-11 items-center gap-1.5 rounded-xl border border-line bg-surface px-2.5 text-[13px] font-semibold text-ink hover:bg-surface-2 sm:inline-flex" data-part="chat-call" aria-label={t("chats6.call")}>
          <Phone aria-hidden="true" className="size-4" />
          <span className="max-2xl:sr-only">{t("chats6.call")}</span>
        </Link>
        <button type="button" onClick={() => (setSearching((on) => !on), setSq(""), setHitAt(0))} aria-pressed={searching} aria-label={t("chats6.search.in")} className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-xl border border-edge bg-surface text-ink hover:bg-surface-2" data-part="chat-search-open">
          <Search aria-hidden="true" className="size-4 shrink-0" />
        </button>
        {layout ? (
          <button type="button" onClick={layout.toggleExpanded} aria-pressed={layout.expanded} aria-label={layout.expanded ? t("chats6.exp.close") : t("chats6.exp.open")} title={layout.expanded ? t("chats6.exp.close") : t("chats6.exp.open")} className="hidden min-h-11 min-w-11 items-center justify-center rounded-xl border border-edge bg-surface text-ink hover:bg-surface-2 lg:inline-flex" data-part="chat-expand">
            {layout.expanded ? <Minimize2 aria-hidden="true" className="size-4 shrink-0" /> : <Maximize2 aria-hidden="true" className="size-4 shrink-0" />}
          </button>
        ) : null}
        {p.switchState !== "hidden" ? (
          <button type="button" role="switch" aria-checked={on} disabled={p.switchState === "locked"} onClick={() => void flip()} className="inline-flex min-h-11 items-center gap-1.5 rounded-xl border border-line bg-surface px-2.5 text-[13px] font-semibold text-ink hover:bg-surface-2 disabled:opacity-70" data-part="assistant-switch">
            <span aria-hidden="true" className={`relative inline-block h-5 w-9 rounded-full transition-colors ${on ? "bg-brand" : "bg-surface-2 shadow-[inset_0_0_0_1.5px_var(--v2-border)]"}`}>
              <span className={`absolute top-0.5 size-4 rounded-full bg-white shadow transition-[left] ${on ? "left-[18px]" : "left-0.5"}`} />
            </span>
            {on ? t("chats6.assistant.on") : t("chats6.assistant.off")}
          </button>
        ) : null}
      </header>
      {searching ? (
        <div className="chat-bar flex flex-wrap items-center gap-2 border-b border-line px-[18px] py-2" role="search" data-part="chat-search">
          <input
            type="search"
            autoFocus
            value={sq}
            onChange={(e) => (setSq(e.target.value), setHitAt(0))}
            onKeyDown={(e) => {
              if (e.key === "Enter") setHitAt((n) => (hits.length ? (e.shiftKey ? (n - 1 + hits.length) % hits.length : (n + 1) % hits.length) : 0));
              if (e.key === "Escape") (setSearching(false), setSq(""), e.stopPropagation());
            }}
            aria-label={t("chats6.search.in")}
            placeholder={t("chats6.search.in")}
            className="min-h-11 min-w-0 flex-1 rounded-xl border border-line bg-surface px-3 text-sm text-ink"
          />
          <span className="text-sm text-muted" role="status" aria-live="polite" data-part="chat-search-count">
            {needle ? (hits.length ? t("chats6.search.count", { n: Math.min(hitAt, hits.length - 1) + 1, total: hits.length }) : t("chats6.search.none")) : ""}
          </span>
          <button type="button" disabled={hits.length < 2} onClick={() => setHitAt((n) => (n - 1 + hits.length) % hits.length)} aria-label={t("chats6.search.prev")} className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-xl border border-edge bg-surface text-ink hover:bg-surface-2 disabled:opacity-60">
            <ChevronUp aria-hidden="true" className="size-4 shrink-0" />
          </button>
          <button type="button" disabled={hits.length < 2} onClick={() => setHitAt((n) => (n + 1) % hits.length)} aria-label={t("chats6.search.next")} className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-xl border border-edge bg-surface text-ink hover:bg-surface-2 disabled:opacity-60">
            <ChevronDown aria-hidden="true" className="size-4 shrink-0" />
          </button>
          <button type="button" onClick={() => (setSearching(false), setSq(""))} aria-label={t("chats6.search.close")} className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-xl border border-edge bg-surface text-ink hover:bg-surface-2">
            <X aria-hidden="true" className="size-4 shrink-0" />
          </button>
        </div>
      ) : null}
      <div className="chat-pane flex min-h-0 flex-1 flex-col overflow-y-auto" data-part="chat-column">
        {p.thread.stopped ? (
          <p role="note" className="m-0 mx-4 mt-3 shrink-0 rounded-lg border border-red-text bg-red-bg px-3 py-2 text-base font-medium text-red-text">
            {t("wa.note.stopped")}
          </p>
        ) : p.thread.whatsapp_consent === "withdrawn" ? (
          <p role="note" className="m-0 mx-4 mt-3 shrink-0 rounded-lg border border-red-text bg-red-bg px-3 py-2 text-base font-medium text-red-text">
            {t("wa.note.withdrawn")}
          </p>
        ) : !p.thread.window_open && !queueMode && !off ? (
          <p role="note" data-part="window-note" className="m-0 mx-4 mt-3 shrink-0 rounded-lg border border-amber-text bg-amber-bg px-3 py-1.5 text-sm font-medium leading-snug text-amber-text">
            {t("chats6.window.note", { name: first })}
            {closedAt ? <span className="font-normal" data-part="window-closed-at"> {t("chats6.window.closed_at", { when: dayTime(closedAt) })}</span> : null}
          </p>
        ) : null}
        {/* an API from before C1 #1719 sends no customer_check at all: nothing of "Not a customer" is drawn then (review of #1733) */}
        {p.customer && p.thread.customerCheck !== undefined ? <CustomerCheck key={`check-${p.leadId}`} words={p.words} ask={p.thread.customerCheck === "ask"} actions={p.customer} listHref={p.backHref} leadId={p.leadId} userId={p.userId} name={p.name} slot={checkSlot} /> : null}
        {!on && p.switchState !== "hidden" ? (
          <p role="note" className="m-0 mx-4 mt-3 rounded-lg border border-line bg-surface px-3 py-2 text-sm text-muted">
            {t("chats6.assistant.off.note")}
          </p>
        ) : null}
        <div className="relative flex min-h-[max(18rem,50svh)] min-w-0 flex-1 shrink-0 flex-col">
        <ol ref={threadRef} onScroll={onThreadScroll} className="m-0 flex min-h-0 flex-1 list-none flex-col gap-2.5 overflow-y-auto p-[18px] text-sm leading-[1.45]" aria-label={t("wa.thread.messages")}>
          {items.length === 0 ? <li className="text-base text-muted">{t("wa.thread.none")}</li> : null}
          {items.map((m, i) => (
            <React.Fragment key={`${m.direction}-${m.id}`}>
              {i === 0 || day(items[i - 1].at) !== day(m.at) ? (
                <li className="chat-day self-center rounded-lg px-2.5 py-[3px] text-[11.5px] font-medium" data-part="day">
                  {day(m.at) === today ? t("chats6.today") : chatTime(m.at, p.now, t("chats6.yesterday"))}
                </li>
              ) : null}
              <Bubble m={m} index={i} hit={hits.includes(m.id) ? (m.id === hitNow ? "current" : "yes") : undefined} first={i === 0 || items[i - 1].direction !== m.direction || day(items[i - 1].at) !== day(m.at)} t={t} words={p.words} teach={p.teach} next={nextStepOf(m)} phoneApp={p.phoneApp === true} />
            </React.Fragment>
          ))}
        </ol>
        <NewPill unseen={threadUnseen} onClick={threadToBottom} label={t("wa.thread.new")} />
        </div>

        {off && p.canReply ? (
          <div role="note" data-part="not-connected" className="mx-[18px] mb-3 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-amber-text bg-amber-bg px-3 py-1.5 text-sm font-medium leading-snug text-amber-text">
            <p className="m-0">
              {t("chats6.off.note")}
              {p.canDecide ? "" : ` ${t("chats6.off.owner")}`}
            </p>
            {p.canDecide ? (
              <Link href={setupHref} className={quietButton}>
                {t("chats6.empty.action")}
              </Link>
            ) : null}
          </div>
        ) : null}
        {p.waiting && dismissed !== p.waiting.id ? (
          <article className="ds-glow mx-[18px] mb-3 flex flex-col gap-2.5 rounded-xl p-3.5" data-part="reply-ready" aria-labelledby={`${id}-ready`}>
            <h3 id={`${id}-ready`} className="m-0 flex items-center gap-2 text-[11.5px] font-extrabold uppercase tracking-[0.08em] text-brand-text">
              {p.waiting.source === "owner" ? null : <Orb px={22} state="ambient" />}
              {t(p.waiting.source === "owner" ? "chats6.ready.label.own" : "chats6.ready.label")}
            </h3>
            {editing === p.waiting.id ? (
              <div className="flex flex-col gap-2">
                <label htmlFor={`${id}-edit`} className="text-sm font-semibold">
                  {t("chats6.ready.edit.label")}
                </label>
                <textarea id={`${id}-edit`} rows={4} maxLength={3000} value={waitingText} onChange={(e) => setWaitingText(e.target.value)} className={fieldTextarea} />
                <div className="flex flex-wrap gap-2">
                  <button type="button" disabled={busy !== null || waitingText.trim().length < 2} onClick={() => void saveEdit()} className={b1}>
                    {busy === "edit" ? t("dta.btn.working") : t("chats6.ready.edit.save")}
                  </button>
                  <button type="button" disabled={busy !== null} onClick={() => (setEditing(null), setWaitingText(p.waiting?.text ?? ""))} className={b2}>
                    {t("chats6.ready.edit.cancel")}
                  </button>
                </div>
              </div>
            ) : (
              <p className="m-0 whitespace-pre-wrap text-[14.5px] leading-[1.5] text-ink [overflow-wrap:anywhere]">{waitingText}</p>
            )}
            <MessagePhotos media={p.waiting.media} words={p.words} size="md" />
            {(p.canJudge ?? p.canDecide) && editing !== p.waiting.id ? (
              <div className="flex flex-wrap items-center gap-2">
                <button type="button" disabled={busy !== null || off} onClick={() => void decide("approve")} className={b1}>
                  {busy === "approve" ? t("dta.btn.working") : t("chats6.ready.send")}
                </button>
                <button type="button" disabled={busy !== null} onClick={() => setEditing(p.waiting!.id)} className={b2}>
                  {t("chats6.ready.edit")}
                </button>
                {p.waiting.source === "owner" ? null : (
                  <button
                    type="button"
                    disabled={busy !== null || off}
                    onClick={() => {
                      setOwn(true);
                      reveal();
                    }}
                    className={b2}
                  >
                    {t("chats6.ready.own")}
                  </button>
                )}
                <button type="button" disabled={busy !== null} onClick={() => void dismiss()} data-part="reply-dismiss" className={b2}>
                  {busy === "reject" ? t("dta.btn.working") : t("chats6.ready.dismiss")}
                </button>
                {p.waiting.media.length ? <span className="ml-auto text-xs text-muted">{t("chats6.ready.photos")}</span> : null}
              </div>
            ) : !(p.canJudge ?? p.canDecide) ? (
              <p className="m-0 text-sm font-medium text-muted">{t("chats6.ready.owner_only")}</p>
            ) : null}
            {p.waiting.reasons.length ? <p className="m-0 text-xs text-muted">{t("chats6.ready.why", { why: p.waiting.reasons.join(", ") })}</p> : null}
            {/* the held price reply that only lacks the shop's GST answer: a real button to the one question (C1 #1854) */}
            {p.waiting.reason === "gst_not_said" && p.canDecide && p.gstScreens ? (
              <Link href={`${appBase}/price-list#gst`} className={`${quietButton} self-start`} data-part="gst-link">
                {t("pl.gst.link")}
              </Link>
            ) : null}
            <p className="m-0 text-xs text-muted" data-part="ready-note">
              {t("chats6.ready.note")}
              {p.staging ? ` ${t("chats6.ready.note.staging")}` : ""}
            </p>
          </article>
        ) : null}

        {p.canReply && queueMode && p.queue ? (
          <QueueComposer
            key={`queue-${p.leadId}`}
            words={p.words}
            leadId={p.leadId}
            first={first}
            initial={p.queued ?? null}
            hello={p.hello ?? null}
            actions={p.queue}
            replyState={p.actions.replyState}
            reply={p.actions.reply}
            sendNow={p.canDecide}
            off={off}
            userId={p.userId}
            callHref={p.customerHref}
            dncHref={`${appBase}/do-not-call`}
            setupHref={p.canDecide ? setupHref : null}
            approvalsHref={p.canDecide ? `${appBase}/outbox` : null}
            onWent={went}
          />
        ) : null}
        {p.canReply && templateMode ? (
          <form
            className="chat-bar sticky bottom-0 z-10 flex scroll-mb-24 flex-col gap-2 border-t border-line bg-surface px-3.5 pb-3 pt-2.5 shadow-[0_-8px_8px_-8px_var(--v2-border)]"
            data-part="composer" data-orb-avoid=""
            data-mode="template"
            data-row="template-send-row"
            onSubmit={(e) => {
              e.preventDefault();
              if (busy === null) void sendTemplate();
            }}
          >
            <div className="flex flex-wrap items-baseline justify-between gap-x-3">
              <h3 className="m-0 text-[13px] font-bold text-ink">{t("chats6.tpl.title")}</h3>
              {p.canDecide ? (
                <Link href={`${p.backHref.replace(/\/chats.*$/, "")}/chats/templates`} className="text-[13px] font-semibold text-brand-text underline underline-offset-4" data-part="see-templates">
                  {t("chats6.tpl.see")}
                </Link>
              ) : null}
            </div>
            {p.templates === null ? (
              <p role="note" className="m-0 text-sm font-medium text-amber-text" data-part="template-none">
                {t("chats6.tpl.unread")}
              </p>
            ) : p.templates?.length === 0 ? (
              <p role="note" className="m-0 text-sm font-medium text-amber-text" data-part="template-none">
                {t("chats6.tpl.none")}
              </p>
            ) : (
              <>
                {tpl ? (
                  <div className="flex flex-col gap-1 rounded-xl border border-line bg-surface-2 px-3 py-2" data-part="template-preview">
                    <p className={`m-0 whitespace-pre-wrap text-[14px] leading-5 text-ink [overflow-wrap:anywhere] ${previewAll ? "" : "line-clamp-2"}`} data-part="template-text">{filledPreview(tpl.preview, tpl.variables)}</p>
                    {previewAll && tpl.variables.length > 0 ? (
                      <p className="m-0 text-xs text-muted" data-part="template-variables">
                        {t("chats6.tpl.vars")}: {tpl.variables.map((v) => `${v.label}: ${v.value ?? "—"}`).join(" · ")}
                      </p>
                    ) : null}
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs text-muted" data-part="template-internal">{tpl.name}</span>
                      <button type="button" aria-expanded={previewAll} onClick={() => setPreviewAll((v) => !v)} className={quietButton} data-part="template-expand">
                        {previewAll ? t("chats6.tpl.show_less") : t("chats6.tpl.show_all")}
                      </button>
                    </div>
                  </div>
                ) : null}
                <div className="flex items-center gap-2">
                  <label htmlFor={`${id}-tpl`} className="sr-only">
                    {t("chats6.tpl.pick")}
                  </label>
                  <select id={`${id}-tpl`} value={tpl?.id ?? ""} onChange={(e) => setTplId(e.target.value)} className="min-h-11 min-w-0 flex-1 rounded-xl border border-line bg-surface px-3 text-[14px] text-ink">
                    {p.templates?.map((x) => (
                      <option key={x.id} value={x.id}>
                        {tplTitle(x)}
                      </option>
                    ))}
                  </select>
                  <button type="submit" disabled={busy !== null || !tpl || off} className={`${b1} shrink-0`}>
                    {busy === "reply" ? t("dta.btn.working") : t("chats6.tpl.send")}
                  </button>
                </div>
              </>
            )}
          </form>
        ) : null}
        {p.canReply && !templateMode && !queueMode ? (
          <form
            className="chat-bar sticky bottom-0 z-10 flex scroll-mb-24 flex-col gap-1.5 border-t border-line px-3.5 pb-3.5 pt-2"
            data-part="composer" data-orb-avoid=""
            onSubmit={(e) => {
              e.preventDefault();
              void send();
            }}
          >
            <div ref={composer} className="flex flex-col gap-1.5">
              <label htmlFor={`${id}-text`} className="sr-only">
                {t("chats6.composer.to", { name: first })}
              </label>
              {p.actions.photoItems && p.actions.replyPhotos && !off ? <AddPhotos words={p.words} load={p.actions.photoItems} picked={picked} onPick={setPicked} withPrice={withPrice} onWithPrice={setWithPrice} disabled={busy !== null} sellHref={p.canDecide ? `${appBase}/what-you-sell` : null} /> : null}
              {/* one slim row (owner, 27 Dec 2026): the field that grows to about five lines, the microphone, the language, Send as an arrow, and a small "i" for the long explanation */}
              <div className="flex items-end gap-1.5" data-part="composer-row">
                <div className="min-w-[8rem] flex-1" data-part="composer-body">
                  <ReplyBox id={`${id}-text`} lang={language} inputRef={boxRef} value={text} onChange={edit} onSend={() => { if (busy === null && (text.trim() !== "" || picked.length > 0)) void send(); }} maxLength={1000} placeholder={t("chats6.composer.placeholder", { name: first })} shortPlaceholder={t("chats6.composer.placeholder.short", { name: first })} disabled={off && text === ""} />
                </div>
                {off ? null : (
                  // the language menu beside the box is the one control: the microphone listens in the box's `lang`, so its own "Speak in" chip is hidden here
                  <div className="[&_[data-part=hear]]:hidden">
                    <VoiceMic target={boxRef} focused />
                  </div>
                )}
                <select aria-label={t("wa.reply.language")} value={language} onChange={(e) => setLanguage(e.target.value)} className="hidden min-h-12 w-[6.5rem] shrink-0 sm:block rounded-xl border border-line bg-surface px-1.5 text-[13px] text-ink">
                  {LANGS.map((l) => (
                    <option key={l} value={l}>
                      {t(`today.lang.${l}`)}
                    </option>
                  ))}
                </select>
                <button type="submit" aria-label={busy === "reply" ? t("dta.btn.working") : t("wa.reply.send")} title={t("wa.reply.send")} disabled={busy !== null || off || (text.trim() === "" && picked.length === 0)} data-part="composer-send" className="inline-flex size-11 shrink-0 items-center justify-center rounded-xl border border-transparent bg-brand text-on-brand disabled:!border-edge disabled:!bg-surface-2 disabled:!text-muted disabled:!opacity-100">
                  <ArrowUp aria-hidden="true" className="size-5 shrink-0" />
                </button>
                <button type="button" onClick={() => setInfoOpen((v) => !v)} aria-expanded={infoOpen} aria-controls={`${id}-composer-info`} aria-label={t("chats6.composer.info")} title={t("chats6.composer.info")} data-part="composer-info" className="inline-flex size-11 shrink-0 items-center justify-center rounded-xl border border-edge bg-surface text-ink hover:bg-surface-2">
                  <Info aria-hidden="true" className="size-5 shrink-0" />
                </button>
              </div>
              {own ? <p className="m-0 text-sm text-brand-text">{t("chats6.ready.own.hint")}</p> : null}
              {infoOpen ? (
                <div id={`${id}-composer-info`} className="flex flex-col items-start gap-2 rounded-xl border border-line bg-surface-2 p-3" data-part="composer-info-panel">
                  <label className="flex items-center gap-2 text-sm text-ink sm:hidden">
                    {t("wa.reply.language")}
                    <select value={language} onChange={(e) => setLanguage(e.target.value)} className="min-h-11 rounded-xl border border-line bg-surface px-2 text-[13px] text-ink">
                      {LANGS.map((l) => (
                        <option key={l} value={l}>
                          {t(`today.lang.${l}`)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <p className="m-0 text-xs text-muted">{t("wa.reply.rules")}</p>
                  <button type="button" onClick={() => window.dispatchEvent(new Event(ASK_EVENT))} className={quietButton} data-part="ask-assistant">
                    {t("chats6.composer.ask")}
                  </button>
                </div>
              ) : null}
            </div>
          </form>
        ) : null}
        <div className="px-4 pb-2">
          <FailureNote failure={failure} words={p.words} />
          {said ? (
            <p role={said.ok ? "status" : "alert"} className={`m-0 text-base font-medium ${said.ok ? "text-green-text" : "text-red-text"}`}>
              {said.text}
            </p>
          ) : null}
        </div>
      </div>
    </section>
  );
}

/** The closed word that says why a message did not go: C1's `not_sent.code`, else the same word read from the message (an API from before `not_sent`). The words for it are ours (`chats6.ns.<code>`, in the person's language); the API's English sentence is the fallback for a word this screen does not know yet. */
function notSentCode(m: ThreadItem): string | null {
  if (m.direction !== "out") return null;
  if (m.notSent) return m.notSent.code;
  if (m.delivery === "failed" || (m.delivery_error && m.status === "sent" && m.delivery !== "delivered")) return m.delivery_error ?? "other_error";
  if (m.status === "failed") return m.failure_code ?? "send_failed";
  if (m.status === "blocked") return m.reason ?? "blocked";
  return null;
}

type NextStep = { kind: "template" | "again"; run: () => void } | { kind: "link"; href: string; label: string };
function Bubble({ m, index, first, hit, t, words, teach, next, phoneApp }: { m: ThreadItem; index: number; /** the first of a run from the same side: it carries the small tail */ first: boolean; /** a hit of the search in this chat (the one the search is on is "current") */ hit?: "yes" | "current"; t: ReturnType<typeof makeT>; words: Words; teach: TeachActions | null; next: NextStep | null; phoneApp: boolean }) {
  const mine = m.direction === "out";
  const assistant = sentByAssistant(m);
  const state = mine ? outState(m) : null;
  const phone = m.by === "phone"; // typed in the shop's WhatsApp app: it went from the phone itself
  const isBad = mine && (m.status === "blocked" || m.status === "failed" || state === "blocked" || state === "failed");
  // one line: the failure word when WhatsApp gave one, else C1's closed reason for the block, else 'the reason is not known'
  const code = notSentCode(m);
  const ownText = code ? words[`chats6.ns.${code}`] : undefined; // who or what stopped it, in the person's language
  const ownNext = code ? words[`chats6.ns.${code}.next`] : undefined;
  const bad = mine ? (ownText ?? m.notSent?.text ?? failureWord(m, t) ?? (isBad ? (m.reason ? (words[`outbox.reason.${m.reason}`] ?? t("wa.derr.other_error")) : t("wa.derr.other_error")) : null)) : null;
  // a message that did not go carries no tick and is never called "sent" (staging, 8 Dec 2026: "sent by assistant" stood over a red "Not sent")
  const ticks = bad ? null : state === "delivered" || state === "read" ? "✓✓" : state === "sent" ? "✓" : null;
  const sender = senderKey(m, ticks !== null || phone);
  // a message that only waits (the night, an approval, the queue) is said in plain grey; red is for a message that really did not go (owner, 26 Dec 2026)
  const onlyWaits = mine && !isBad && (state === "waiting" || state === "queued" || code === "quiet_hours");
  // an entry with no words, no picture and no photo count (a photo or message that is still waiting): never an empty bubble. Ours says it waits; the customer's has nothing to show.
  const empty = !m.text.trim() && !(m.media && m.media.length > 0) && !(m.photos > 0) && !isDeleted(m.kind, m.text) && !isUnsupported(m.kind, m.text);
  if (empty && !mine) return null;
  // a photo the customer sent (the API sends it when CUSTOMER_PHOTOS is on): the picture, or why it is not here; one that could not be fetched keeps the line below
  const theirs = m.customerPhoto?.state;
  return (
    <li className={`flex flex-col gap-1 ${mine ? "items-end" : "items-start"}`} data-msg={m.id} data-hit={hit} data-direction={m.direction} data-by={mine ? (m.by ?? "unknown") : "customer"}>
      <div data-tail={first ? "yes" : undefined} className={`chat-bubble max-w-[78%] px-[13px] py-2.5 sm:max-w-[68%] ${isBad ? "outline outline-1 outline-red-text" : ""} ${mine ? "chat-out" : "chat-in"} ${first ? (mine ? "rounded-[8px_2px_8px_8px]" : "rounded-[2px_8px_8px_8px]") : "rounded-[8px]"}`}>
        {m.media && m.media.length > 0 ? <ChatPhotos media={m.media} words={words} id={m.id} /> : null}
        {m.customerPhoto?.state === "stored" ? <CustomerPhotoView photo={m.customerPhoto} words={words} id={m.id} /> : null}
        {theirs === "waiting" || theirs === "expired" ? (
          <p className="m-0 text-muted" data-part={`photo-${theirs}`} role={theirs === "waiting" ? "status" : undefined}>
            {t(`chats6.photo.${theirs}`)}
          </p>
        ) : null}
        {/* a photo a customer sent, or one sent from the shop's phone, is not kept here: say where it is */}
        {m.text === PHOTO_ONLY && theirs && theirs !== "gone" ? null : m.text === PHOTO_ONLY && (!mine || phone) ? (
          <p className="m-0 text-muted" data-part="photo-elsewhere">
            {t(mine ? "chats6.photo.out.phone" : phoneApp ? "chats6.photo.in.phone" : "chats6.photo.in")}
          </p>
        ) : empty ? (
          <p className="m-0 text-muted" data-part="entry-waiting">{t("chats6.entry.waiting")}</p>
        ) : isDeleted(m.kind, m.text) ? (
          // the customer deleted it: our own words, never the placeholder ("[revoke]") (owner, 25 Dec 2026)
          <p className="m-0 italic text-muted" data-part="deleted">{t("wa.deleted")}</p>
        ) : isUnsupported(m.kind, m.text) ? (
          // WhatsApp did not pass this one on: say what it is, never the placeholder ("[unsupported]")
          <p className="m-0 italic text-muted" data-part="unsupported">{t("wa.unsupported")}</p>
        ) : (
          <p className="m-0 whitespace-pre-wrap [overflow-wrap:anywhere]">{m.text}</p>
        )}
        {!(m.media && m.media.length > 0) && m.photos > 0 ? (
          <p className="m-0 mt-1 text-sm text-muted">{t("wa.thread.photos", { n: m.photos })}</p>
        ) : null}
        <p className="chat-time m-0 mt-1 text-right text-[11px]">
          {indiaClock(m.at)}
          {sender ? (
            <>
              {" · "}
              <span className={assistant ? "chat-assist" : undefined} data-part={assistant ? "sent-by-assistant" : "sent-by"}>{t(sender)}</span>
            </>
          ) : null}
          {ticks ? (
            <span className="chat-tick ml-1" data-read={state === "read" ? "yes" : undefined} data-ticks={ticks.length} aria-hidden="true">
              {ticks}
            </span>
          ) : null}
          {mine && state && !ticks ? (
            <span className={`ml-1 inline-flex items-center gap-1 ${pillClass(OUT_TONE[state])}`}>
              {state === "waiting" || state === "queued" ? <Clock aria-hidden="true" className="size-4 min-w-4 shrink-0" /> : null}
              {nightLine(m, t) ?? t(`wa.out.${state}`)}
            </span>
          ) : null}
        </p>
      </div>
      {bad ? (
        <div className="flex max-w-[68%] flex-col items-end gap-1" data-part="not-sent">
          <p className={`m-0 text-right text-sm ${onlyWaits ? "text-muted" : "font-medium text-red-text"}`} data-part={onlyWaits ? "waits-note" : "failed-note"}>{bad}</p>
          {ownNext ?? m.notSent?.nextStep ? (
            <p className="m-0 text-right text-sm text-muted" data-part="next-step-text">
              {ownNext ?? m.notSent?.nextStep}
            </p>
          ) : null}
          {next ? (
            next.kind === "link" ? (
              <Link href={next.href} className={b2} data-part="next-step">
                {t(next.label)}
              </Link>
            ) : (
              <button type="button" onClick={next.run} className={b2} data-part="next-step">
                {t(next.kind === "template" ? "chats6.next.template" : "chats6.next.again")}
              </button>
            )
          ) : null}
        </div>
      ) : null}
      {assistant && m.status !== "blocked" ? <TeachThis words={words} source="chat" sourceId={m.id} lineIndex={index} line={m.text} actions={teach} /> : null}
    </li>
  );
}
