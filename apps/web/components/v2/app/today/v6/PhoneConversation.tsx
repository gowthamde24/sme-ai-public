"use client";

import { ChevronLeft, MessageSquareText } from "lucide-react";
import dynamic from "next/dynamic";
import * as React from "react";

import { makeT, type Words } from "../../words";
import { LazyAskAnswer } from "../ask/LazyAskAnswer";
import { AskVoiceContext } from "../ask/ask-store";
import type { AskSession } from "../ask/use-ask-session";
import { useTalking } from "./v6-state";

const ChatThread = dynamic(() => import("../ask/ChatCardHost"), { ssr: false });
const back = "inline-flex min-h-11 items-center gap-1 rounded-md pl-1 pr-3 text-sm font-semibold text-ink hover:bg-surface-2";

/** The box sits between the app's top bar and the typing bar, whatever their height (the typing line grows, a keyboard opens); the closed box's button (`full` false) sits just above the typing bar. */
function useBetweenBars(box: React.RefObject<HTMLElement | null>, on: boolean, full: boolean): void {
  React.useLayoutEffect(() => {
    const el = box.current;
    if (!on || !el) return;
    const bar = () => document.querySelector<HTMLElement>('[data-part="phone-bar"]');
    const place = () => {
      if (full) el.style.setProperty("top", `${Math.max(0, Math.round(document.querySelector("header.sticky")?.getBoundingClientRect().bottom ?? 0))}px`);
      const lower = bar()?.getBoundingClientRect().top;
      el.style.setProperty("bottom", `${lower === undefined ? 0 : Math.max(0, Math.round(window.innerHeight - lower))}px`);
    };
    place();
    const watch = typeof ResizeObserver === "function" ? new ResizeObserver(place) : null;
    const lower = bar();
    if (lower) watch?.observe(lower);
    window.addEventListener("resize", place);
    window.visualViewport?.addEventListener("resize", place);
    return () => {
      watch?.disconnect();
      window.removeEventListener("resize", place);
      window.visualViewport?.removeEventListener("resize", place);
    };
  }, [box, on, full]);
}

/**
 * Today's conversation on a phone (owner, 8 Dec 2026): a box that takes the screen between the top bar and the typing bar, newest message in view, with "Back to Today" to the cards. It opens when a message is sent; before this the replies were
 * drawn at the end of the page, partly behind the typing bar. A conversation left with "Back" is one press away again.
 */
export function PhoneConversation({ session, words }: { session: AskSession; words: Words }) {
  const t = makeT(words);
  const voice = React.useContext(AskVoiceContext);
  const talking = useTalking();
  const [seen, setSeen] = React.useState(session.runs);
  const [open, setOpen] = React.useState(false);
  if (session.runs !== seen) {
    setSeen(session.runs); // a new message: show the conversation (state adjusted while rendering, not in an effect)
    setOpen(true);
  }
  const box = React.useRef<HTMLDivElement>(null);
  const shown = open && !talking;
  const again = !shown && !talking && (session.earlier.length > 0 || session.phase !== "idle");
  const chip = React.useRef<HTMLButtonElement>(null);
  useBetweenBars(box, shown, true);
  useBetweenBars(chip, again, false);
  if (!shown) {
    return again ? (
      <button ref={chip} type="button" data-part="phone-conversation-show" onClick={() => setOpen(true)} className="fixed left-1/2 z-20 mb-1 inline-flex min-h-11 -translate-x-1/2 items-center gap-2 whitespace-nowrap rounded-md border border-brand-edge bg-surface px-4 text-sm font-semibold text-brand-text shadow-[var(--v2-shadow-pop)]">
        <MessageSquareText className="size-4" aria-hidden="true" />
        {t("tv6.conv.show")}
      </button>
    ) : null;
  }
  const leave = (
    <button type="button" data-part="phone-conversation-back" onClick={() => setOpen(false)} className={back}>
      <ChevronLeft className="size-5" aria-hidden="true" />
      {t("tv6.conv.back")}
    </button>
  );
  return (
    <div ref={box} data-part="phone-conversation" onKeyDown={(e) => (e.key === "Escape" ? setOpen(false) : undefined)} className="fixed inset-x-0 z-20 flex min-h-0 flex-col bg-bg">
      {voice && session.mode !== "do" ? (
        <ChatThread variant="thread" session={session} chips={[]} voice={voice} fill={leave} />
      ) : (
        <>
          <div className="flex shrink-0 items-center border-b border-line px-2">{leave}</div>
          <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-3">
            <LazyAskAnswer session={session} chips={[]} earlierWord={session.w("ask.earlier")} conversational />
          </div>
        </>
      )}
    </div>
  );
}
