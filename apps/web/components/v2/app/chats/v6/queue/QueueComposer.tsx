"use client";

import { ASK_EVENT } from "@/components/v2/app/today/ask/ask-event";
import { AlertTriangle, Check, Clock, Info, Pencil, Phone, RotateCcw, X } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import type { QueuedHello, QueuedMessage, QueueRefusal, QueueResult } from "@/lib/api/chat-queue";

import { VoiceMic } from "../../../voice-input/LazyVoiceMic";
import { makeT, type Words } from "../../../words";
import { LANGS } from "../../../whatsapp/wa-model";
import type { ReplyResult } from "../../../whatsapp/wa-types";
import type { Failed } from "../../../cc/kit";
import { ReplyBox } from "../ReplyBox";
import { replyWords } from "../reply-words";
import { CAN_SEND, isCancelled, LIVE, READ_ONLY, viewOf, type Local, type QView } from "./queue-model";

/**
 * The composer of a chat whose 24 hour WhatsApp window is closed (owner, 19 Nov 2026): THE BOX IS ALWAYS THERE. The owner types normally; the message is queued, the approved hello goes first, and the message goes the moment the customer replies (also at night: an answer to a customer who
 * wrote first is never held). One status area under the box has ONE height for every state, so nothing jumps; its words are all keys (`chats6.q.*`). The 5-second poll runs only while the chat is open and visible; the tap is optimistic (the status shows at once, the answer fixes it).
 * A chunk of its own (LazyQueueComposer): the Chats route does not carry it, and it loads only when a window is closed.
 */
export type QueueActions = {
  /** `hello` = the hello this person saw above Send, word for word (null = none was shown): only that one is approved by the press */
  queue: (clientId: string, text: string, hello: string | null) => Promise<QueueResult<QueuedMessage>>;
  cancel: (id: string) => Promise<QueueResult<{ id: string; status: "cancelled" }>>;
  poll: () => Promise<QueueResult<QueuedMessage | null | undefined>>;
};
export type QueueComposerProps = {
  words: Words;
  leadId: string;
  /** the customer's first name, or "the customer" */
  first: string;
  /** what the page read: null = nothing waits (an ended or cancelled one was already left out) */
  initial: QueuedMessage | null;
  /** the hello that goes first, as the page read it (shown before Send) */
  hello?: QueuedHello | null;
  actions: QueueActions;
  /** the normal send, for a window that opened while the owner was typing (409 window_open) */
  reply: (messageId: string, text: string, language: string, sendNow?: boolean) => Promise<{ ok: true; data: ReplyResult } | Failed>;
  /** the Owner or an Admin: the normal send uses one press (lib/outbox/one-press.ts) */
  sendNow?: boolean;
  /** the customer's page, where a call is made from (its own approval and rules) */
  callHref: string;
  /** the plain page about the Do Not Call list */
  dncHref: string;
  /** where WhatsApp is connected, for the people who may (Owner, Admin); null = this person asks the owner */
  setupHref: string | null;
  /** the messages that wait for an OK, for the people who may give it (Owner, Admin); null = this person cannot */
  approvalsHref: string | null;
  /** a message went out: the page reads the thread again */
  onWent: () => void;
};

export const POLL_MS = 5000;
const pill = "inline-flex min-h-11 items-center justify-center gap-1.5 rounded-md px-4 text-[14px] font-semibold disabled:opacity-60";
const pill1 = `${pill} bg-brand text-on-brand font-bold`;
const pill2 = `${pill} border border-line bg-surface text-ink hover:bg-surface-2`;

type Tone = "done" | "wait" | "fail" | "info";
const TONE_ICON = { done: Check, wait: Clock, fail: AlertTriangle, info: Info } as const;
function Chip({ tone, children }: { tone: Tone; children: React.ReactNode }) {
  const Icon = TONE_ICON[tone];
  return (
    <span data-tone={tone} className="cq-chip">
      <Icon aria-hidden="true" />
      {children}
    </span>
  );
}

export function QueueComposer(p: QueueComposerProps) {
  const t = makeT(p.words);
  const id = React.useId();
  const [text, setText] = React.useState("");
  const [language, setLanguage] = React.useState("en");
  const [q, setQ] = React.useState<QueuedMessage | null>(p.initial);
  const [local, setLocal] = React.useState<Local>(null);
  const [dismissed, setDismissed] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [err, setErr] = React.useState<QueueRefusal | "reply" | "cancel" | null>(null);
  // what the normal send really came to, when it did not go at once (review of #1716: never "sent" on a guess)
  const [line, setLine] = React.useState<{ ok: boolean; text: string } | null>(null);
  // one id per draft, kept with what it was made for (recheck N3): a press after a lost answer is the same message, never a second one; a change, or an answer that came back, is a new id.
  // L1/L2: also dropped when the box is emptied, on Cancel, on "write again", and once the 5-second read shows that message (it was made after all)
  const replyDraft = React.useRef<{ key: string; id: string } | null>(null);
  const queueDraft = React.useRef<{ key: string; id: string } | null>(null);
  const boxRef = React.useRef<HTMLTextAreaElement>(null);
  const qRef = React.useRef<QueuedMessage | null>(p.initial);
  const busyRef = React.useRef(false);
  // what the API said last about the hello: with the page, with the answer to Send, with every 5-second read of a message
  const [hello, setHello] = React.useState<QueuedHello | null>(p.initial?.hello ?? p.hello ?? null);
  const put = (next: QueuedMessage | null) => {
    if (next?.hello) setHello(next.hello);
    qRef.current = next;
    setQ(next);
  };
  const moves = React.useRef(0); // a read asked before the person's own move is old news: it never undoes what that move showed
  const work = (on: boolean) => {
    moves.current += 1;
    busyRef.current = on;
    setBusy(on);
  };

  const cancelledLine = t("chats6.q.cancelled");
  const view: QView = viewOf(q, local, dismissed);
  const readOnly = READ_ONLY.includes(view);
  const shown = readOnly ? (q?.text ?? text) : text;

  /** The API said that it is cancelled (to Cancel, or a later read): the box is back with the words, and nothing older stands beside it. */
  const cancelled = React.useCallback(
    (text: string) => {
      queueDraft.current = null; // sending them again is a new message, never the cancelled one (L2)
      qRef.current = null;
      setQ(null);
      setLocal(null);
      setErr(null);
      setText(text);
      setLine({ ok: true, text: cancelledLine });
      setHello((h) => (h?.last === "scheduled" || h?.last === "needs_approval" || h?.last === "sending" ? null : h)); // its hello was stopped or went: the next read says which
    },
    [cancelledLine, setText],
  );
  /** After a cancel: what became of the short hello, once the read says so (nothing is said on a guess). */
  const sayHello = (now: QueuedMessage | null | undefined) => {
    if (!now?.hello || !isCancelled(now)) return;
    setHello(now.hello);
    const { last } = now.hello;
    const key = last === "cancelled" ? "chats6.q.cancelled.both" : last === "sent" || last === "sending" ? "chats6.q.cancelled.hello_went" : null;
    if (key) setLine((l) => (l?.text === cancelledLine ? { ok: true, text: t(key) } : l));
  };
  // the 5-second read while the chat is open and visible; it only watches (a message made on another device, the customer's reply, STOP). A read that fails keeps what is shown.
  const { poll, queue, cancel } = p.actions;
  const { onWent } = p;
  React.useEffect(() => {
    let stopped = false;
    const tick = async () => {
      if (document.visibilityState !== "visible" || busyRef.current) return;
      const asked = moves.current;
      const r = await poll().catch(() => null);
      if (stopped || !r || !r.ok || r.data === undefined || busyRef.current || asked !== moves.current) return;
      const before = qRef.current;
      if (r.data && r.data.status === "sent" && before && before.id === r.data.id && before.status !== "sent") {
        setLocal("sent"); // seen going out on this screen
        onWent();
      }
      if (r.data && before && before.id === r.data.id && viewOf(before, null) === "waiting" && isCancelled(r.data)) return cancelled(r.data.text); // the answer to Cancel was lost, or it was cancelled on another device
      if (r.data === null && before && LIVE.includes(viewOf(before, null))) return; // not read yet: keep the waiting message on screen
      if (r.data && queueDraft.current?.id === r.data.id) queueDraft.current = null; // the message of the lost answer was made: a new press is a new message (L2)
      if (viewOf(before, null) !== viewOf(r.data, null)) setErr(null); // what was said about the old state no longer stands
      if (r.data?.hello) setHello(r.data.hello);
      qRef.current = r.data;
      setQ(r.data);
    };
    const timer = setInterval(() => void tick(), POLL_MS);
    const onVisible = () => {
      if (document.visibilityState === "visible") void tick();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      stopped = true;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [poll, onWent, cancelled]);

  const idFor = (ref: React.MutableRefObject<{ key: string; id: string } | null>, key: string): string => {
    if (ref.current?.key !== key) ref.current = { key, id: crypto.randomUUID() };
    return ref.current.id;
  };
  async function sendNormally(words: string) {
    setLine(null);
    const r = await p.reply(idFor(replyDraft, `${language}\u0000${words}`), words, language, p.sendNow === true).catch(() => null);
    if (r === null || (r.ok && r.data.note === "unconfirmed")) return setLine({ ok: false, text: t("chats6.said.unconfirmed") });
    if (!r.ok) return setErr("reply");
    replyDraft.current = null;
    setText("");
    if (r.data.status === "sent") setLocal("sent");
    else setLine({ ok: r.data.status !== "failed" && r.data.status !== "blocked", text: replyWords(r.data, t, p.words) });
    onWent();
  }
  async function send(words: string) {
    if (busyRef.current || words === "") return;
    const clientId = idFor(queueDraft, words);
    const seen = view === "idle" ? (hello?.next?.text ?? null) : null; // only a hello that stands on the screen now was seen
    setErr(null);
    setLocal(null);
    setLine(null);
    setText(words);
    // optimistic: the status shows at once, the answer fixes it
    put({ id: clientId, text: words, status: "waiting_for_reply", sendAt: null, queuedAt: new Date().toISOString(), expiresAt: null, continueChat: null, failureCode: null });
    work(true);
    const r = await queue(clientId, words, seen).catch((): { ok: false; refusal: QueueRefusal } => ({ ok: false, refusal: "down" }));
    if (r.ok || r.refusal !== "down") queueDraft.current = null; // an answer came back: the next press is a new message; only a lost answer keeps the id
    if (r.ok) {
      if (r.data.continueChat === "not_approved") {
        // the hello cannot go, so the message cannot go: said at once, the words stay in the box, and the queued one is taken back
        put(null);
        setLocal("hello");
        work(false);
        void cancel(r.data.id).catch(() => null);
        return;
      }
      put(r.data);
      setText("");
      work(false);
      return;
    }
    put(null);
    switch (r.refusal) {
      case "stopped_by_customer":
        setLocal("stopped");
        break;
      case "consent_required":
      case "hello_not_approved":
        setLocal("hello");
        break;
      case "marketing_blocked":
        setLocal("hello_blocked");
        break;
      case "window_open":
        await sendNormally(words);
        break;
      case "already_queued": {
        const again = await poll().catch(() => null);
        if (again && again.ok && again.data) put(again.data);
        else setErr("already_queued");
        break;
      }
      default:
        setErr(r.refusal);
    }
    work(false);
  }
  /** It is cancelled only when the API says so: until then the message still waits on screen. Whatever else came back, the message itself is read again and the screen says what is true. */
  async function cancelIt() {
    const was = qRef.current;
    if (!was || busyRef.current) return;
    setErr(null);
    setLine(null);
    setLocal(null); // "Your message was sent" of an earlier message never stands beside this one
    work(true);
    const r = await cancel(was.id).catch((): { ok: false; refusal: QueueRefusal } => ({ ok: false, refusal: "down" }));
    const read = r.ok ? null : await poll().catch(() => null);
    const now = read && read.ok ? (read.data ?? null) : null;
    work(false);
    if (r.ok || (now !== null && now.id === was.id && isCancelled(now))) {
      cancelled(was.text);
      const asked = moves.current;
      const after = r.ok ? await poll().catch(() => null) : null;
      if (asked === moves.current) sayHello(after?.ok && after.data?.id === was.id ? after.data : now);
      return;
    }
    if (now !== null && now.id !== was.id) return put(now); // another message is there now: nothing is said about the old one
    if (now === null || viewOf(now, null) === "waiting") {
      put(now ?? was);
      return setErr("cancel"); // it still waits, or we cannot tell: it may go
    }
    put(now);
    if (now.status === "sent") {
      setLine({ ok: true, text: t("chats6.q.err.not_waiting") }); // "That message already went."
      onWent();
    }
  }
  function writeAgain() {
    if (!q) return;
    setDismissed(q.id);
    queueDraft.current = null; // (L2)
    replyDraft.current = null;
    setText(q.text);
    boxRef.current?.focus();
  }
  const change = (v: string) => {
    if (v.trim() === "") {
      queueDraft.current = null; // an emptied box drops the old ids: the same words typed later are a new message (L1)
      replyDraft.current = null;
    }
    setText(v);
    setErr(null);
    setLine(null); // an old status line goes once the person writes again (recheck N7)
    if (local === "sent") setLocal(null);
  };

  const call = (
    <Link href={p.callHref} className={pill2} data-part="queue-call">
      <Phone aria-hidden="true" className="size-4" />
      {t("chats6.q.call")}
    </Link>
  );
  /** Where the hello is, when it is not simply on its way: held for an OK, planned for the morning, or it did not go. null = nothing special. */
  const helloState = hello?.last === "needs_approval" || hello?.last === "scheduled" || hello?.last === "failed" ? hello.last : null;
  const approvals = p.approvalsHref ? (
    <Link href={p.approvalsHref} className={pill1} data-part="queue-approvals">
      {t("chats6.next.approvals")}
    </Link>
  ) : null;
  /** Before Send: what goes first, or why it cannot. */
  const helpLine =
    hello?.whyNot === "hello_not_approved" ? t("chats6.q.hello.line")
    : hello?.whyNot === "consent" ? t("chats6.q.hello.line")
    : hello?.whyNot === "marketing_blocked" || hello?.whyNot === "unavailable" ? t("chats6.q.hello.blocked")
    : hello?.whyNot === "daily_limit" ? t("chats6.q.err.daily_limit")
    : hello?.whyNot === "stopped" ? t("chats6.q.hello.stopped")
    : hello?.whyNot === "already" ? t(helloState ? `chats6.q.hello.${helloState}` : "chats6.q.hello.already", { name: p.first })
    : t("chats6.q.help");
  const status = (): React.ReactNode => {
    switch (view) {
      case "waiting":
        return (
          <>
            <div>
              <Chip tone="wait">{t(helloState === "needs_approval" ? "chats6.q.held" : "chats6.q.waiting")}</Chip>
            </div>
            <p className="m-0 text-sm leading-snug" data-part="queue-hello-state">
              {t(helloState ? `chats6.q.hello.${helloState}` : "chats6.q.waiting.line", { name: p.first })}
            </p>
            {err === "cancel" ? (
              <p role="alert" className="m-0 text-sm font-medium leading-snug text-red-text" data-part="queue-error">
                {t("chats6.q.err.cancel")}
              </p>
            ) : null}
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={() => void cancelIt()} disabled={busy} className={pill2} data-part="queue-cancel">
                <X aria-hidden="true" className="size-4" />
                {t("chats6.q.cancel")}
              </button>
              {helloState === "needs_approval" ? approvals : null}
              {call}
            </div>
          </>
        );
      case "sending":
        return (
          <>
            <div>
              <Chip tone="info">{t("chats6.q.sending")}</Chip>
            </div>
            <p className="m-0 text-sm leading-snug">{t("chats6.q.sending.line", { name: p.first })}</p>
          </>
        );
      case "sent":
        return (
          <>
            <div>
              <Chip tone="done">{t("chats6.q.sent")}</Chip>
            </div>
            <p className="m-0 text-[13px] leading-snug text-muted">{t("chats6.q.sent.line")}</p>
          </>
        );
      case "failed":
        return (
          <>
            <div>
              <Chip tone="fail">{t("chats6.q.notsent")}</Chip>
            </div>
            <p className="m-0 text-sm leading-snug">{t("chats6.q.failed.line", { name: p.first })}</p>
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={() => void send(q?.text ?? text)} disabled={busy} className={pill1} data-part="queue-retry">
                <RotateCcw aria-hidden="true" className="size-4" />
                {t("chats6.q.retry")}
              </button>
              {call}
            </div>
          </>
        );
      case "held":
        return (
          <>
            <div>
              <Chip tone="wait">{t("chats6.q.held")}</Chip>
            </div>
            <p className="m-0 text-sm leading-snug">{t("wa.said.waiting")}</p>
            <div className="flex flex-wrap gap-2">
              {approvals}
              {call}
            </div>
          </>
        );
      case "expired":
        return (
          <>
            <div>
              <Chip tone="fail">{t("chats6.q.notsent")}</Chip>
            </div>
            <p className="m-0 text-sm leading-snug">{t("chats6.q.expired.line")}</p>
            <div className="flex flex-wrap gap-2">
              {call}
              <button type="button" onClick={writeAgain} className={pill2} data-part="queue-write-again">
                <Pencil aria-hidden="true" className="size-4" />
                {t("chats6.q.write_again")}
              </button>
            </div>
          </>
        );
      case "stopped":
        return (
          <>
            <div>
              <Chip tone="info">{t("chats6.q.stopped.chip")}</Chip>
            </div>
            <p className="m-0 text-sm leading-snug">{t("chats6.q.stopped.line")}</p>
            <div>
              <Link href={p.dncHref} className="inline-flex min-h-11 items-center text-[14px] font-semibold text-brand-text underline underline-offset-4" data-part="queue-dnc">
                {t("chats6.q.dnc")}
              </Link>
            </div>
          </>
        );
      case "hello":
        return (
          <>
            <div>
              <Chip tone="wait">{t("chats6.q.hello.chip")}</Chip>
            </div>
            <p className="m-0 text-sm leading-snug">{t(local === "hello_blocked" ? "chats6.q.hello.blocked" : "chats6.q.hello.line")}</p>
            <div className="flex flex-wrap gap-2">{call}</div>
          </>
        );
      default:
        return (
          <>
            {line ? (
              <p role={line.ok ? "status" : "alert"} className={`m-0 text-sm font-medium leading-snug ${line.ok ? "text-ink" : "text-red-text"}`} data-part="queue-line">
                {line.text}
              </p>
            ) : null}
            {err ? (
              <p role="alert" className="m-0 text-sm font-medium leading-snug text-red-text" data-part="queue-error">
                {t(`chats6.q.err.${err}`)}
                {err !== "no_whatsapp" ? null : p.setupHref ? (
                  <Link href={p.setupHref} className="flex min-h-11 w-fit items-center font-semibold underline underline-offset-4" data-part="queue-connect">
                    {t("chats6.next.setup")}
                  </Link>
                ) : (
                  ` ${t("chats6.off.owner")}`
                )}
              </p>
            ) : (
              <p className="m-0 text-[13px] leading-snug text-muted" data-part="queue-help">
                {helpLine}
              </p>
            )}
            {hello?.next ? (
              <div className="flex flex-col gap-1 rounded-md border border-line bg-surface-2 px-3 py-2.5" data-part="queue-hello">
                <p className="m-0 text-[13px] font-semibold text-ink">{t("chats6.q.hello.first", { name: p.first })}</p>
                <p className="m-0 whitespace-pre-wrap break-words text-sm leading-snug text-ink">{hello.next.text}</p>
                {hello.next.needsApproval ? <p className="m-0 text-[13px] leading-snug text-muted">{t("chats6.q.hello.needs_ok")}</p> : null}
              </div>
            ) : null}
            <div className="flex flex-wrap gap-2">
              {hello?.whyNot === "already" && helloState === "needs_approval" ? approvals : null}
              {call}
            </div>
          </>
        );
    }
  };

  return (
    <form
      className="flex scroll-mb-24 flex-col gap-1.5 px-3.5 pb-3.5 pt-1"
      data-part="composer"
      data-orb-avoid=""
      data-mode="queue"
      data-view={view}
      onSubmit={(e) => {
        e.preventDefault();
        if (CAN_SEND.includes(view)) void send(text.trim());
      }}
    >
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
          <label htmlFor={`${id}-text`} className="text-[13px] font-bold text-ink" data-part="composer-to">
            {t("chats6.composer.to", { name: p.first })}
          </label>
          <button type="button" onClick={() => window.dispatchEvent(new Event(ASK_EVENT))} className="inline-flex min-h-11 items-center text-[13px] font-semibold text-brand-text underline underline-offset-4" data-part="ask-assistant">
            {t("chats6.composer.ask")}
          </button>
        </div>
        <ReplyBox id={`${id}-text`} inputRef={boxRef} value={shown} onChange={change} onSend={() => { if (CAN_SEND.includes(view) && text.trim() !== "") void send(text.trim()); }} maxLength={1000} placeholder={t("chats6.composer.placeholder", { name: p.first })} disabled={readOnly || busy} />
        <div data-part="queue-status" aria-live="polite" className="flex flex-col">
          <div key={view} data-state={view} className="flex flex-col gap-2.5">
            {status()}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2" data-part="composer-tools">
          <div className="flex flex-wrap items-center gap-2">
            <VoiceMic target={boxRef} focused />
          </div>
          <div className="ml-auto flex items-center gap-2">
            <select aria-label={t("wa.reply.language")} value={language} onChange={(e) => setLanguage(e.target.value)} className="min-h-11 shrink-0 rounded-md border border-line bg-surface px-3 text-[13px] text-ink">
              {LANGS.map((l) => (
                <option key={l} value={l}>
                  {t(`today.lang.${l}`)}
                </option>
              ))}
            </select>
            <button type="submit" disabled={busy || !CAN_SEND.includes(view) || text.trim() === ""} className={`${pill1} shrink-0`} data-part="queue-send">
              {t("wa.reply.send")}
            </button>
          </div>
        </div>
      </div>
    </form>
  );
}
