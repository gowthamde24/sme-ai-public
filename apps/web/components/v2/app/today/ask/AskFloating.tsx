"use client";

import dynamic from "next/dynamic";
import { usePathname, useSearchParams } from "next/navigation";
import * as React from "react";

import { Orb } from "@/components/v2/Orb";

import { workspaceOf } from "../../nav";
import { orbStateOf } from "../../mark/orb-state";
import { chipsForPath, isTodayHome, orbHidden } from "./ask-chips";
import { ASK_EVENT } from "./ask-event";
import { useStoredAsk } from "./ask-store";
import { wakeAsk } from "./ask-wake";
import type { AskWords } from "./ask-words";
import type { BrowserVoice } from "./browser-voice";
import { NO_FRAME_DATA } from "../../contract";
import { useFrameData } from "../../frame-store";

/** The panel is a chunk of its own: it is drawn only after the orb is pressed (the route-JS budget counts what a page loads at first). */
const AskPanel = dynamic(() => import("./AskPanelHost"), { ssr: false });

/** Is the keyboard focus somewhere a letter is being typed? "/" then belongs to the field, not to us. */
function typing(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null;
  if (!el || !el.tagName) return false;
  return el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT" || el.isContentEditable;
}

/**
 * The floating way to ask (its small circle moves on its own; the panel it opens has the circle that follows the microphone and the voice), on every screen but Today and the live call (job DQ part 0): a 56 px circle at the bottom right (the same AI circle, breathing while idle, thinking or speaking as the assistant is, with a small dot when an answer
 * arrived that the person has not seen). Pressed, it opens the panel (AskPanel): a small chat bottom right on a laptop, a sheet 70 % high on a phone. "/" or Cmd/Ctrl+K opens it from the keyboard; Esc or the close button returns to the circle.
 * On Today the same keys put the cursor in the card's own line. Nothing here is fixed to the bottom as a bar: there is no bar.
 */
export function AskFloating({ words, chipWords, voice }: { words: AskWords; chipWords: AskWords; /** Present where "Talk to your assistant" is on: the orb then opens the voice chat (in the same lazy chunk as the panel), and the written panel is one tap away ("Type instead"). */ voice?: BrowserVoice | null }) {
  const ds = useFrameData(NO_FRAME_DATA).ds === true; // design system v6: Today has ONE orb (the command bar's on a desktop, the bottom bar's on a phone), so this one is not drawn there
  const session = useStoredAsk(); // null until the conversation's code has arrived: the orb is on the page at once, the panel opens as soon as there is something to open
  const finished = session?.finished ?? 0;
  const pathname = usePathname();
  const tab = useSearchParams()?.get("tab") ?? null;
  const rest = workspaceOf(pathname ?? "")?.rest ?? null;
  const today = rest !== null && isTodayHome(rest, tab); // on Today the orb is for the phone: a desktop has the command bar
  const here = rest !== null && (today || !orbHidden(rest, tab));
  const [open, setOpen] = React.useState(false);
  const [seenAt, setSeenAt] = React.useState(0); // how many finished answers the person has seen
  const orbRef = React.useRef<HTMLButtonElement>(null);
  const [shownFor, setShownFor] = React.useState(pathname);
  // a move to another screen closes the panel (state adjusted while rendering, not in an effect)
  if (shownFor !== pathname) {
    setShownFor(pathname);
    if (open) setOpen(false);
  }
  const unseen = !open && finished > seenAt;
  const openPanel = React.useCallback(() => {
    wakeAsk();
    setOpen(true);
    setSeenAt(finished);
  }, [finished]);
  const closePanel = React.useCallback(() => {
    setOpen(false);
    setSeenAt(finished);
    window.setTimeout(() => orbRef.current?.focus(), 0);
  }, [finished]);
  React.useEffect(() => {
    const go = () => {
      wakeAsk();
      if (today && (typeof window.matchMedia !== "function" || window.matchMedia("(min-width: 768px)").matches)) (document.getElementById("chat-input") ?? document.getElementById("ask-input"))?.focus(); // Today on a desktop: the command bar's own line
      else if (here) openPanel();
      else document.getElementById("ask-input")?.focus(); // (the live call: no orb)
    };
    const onKey = (e: KeyboardEvent) => {
      // "/" opens the assistant; ⌘K / Ctrl+K is the command palette's (owner, 6 Nov: the search never jumps to the assistant)
      const slash = e.key === "/" && !e.metaKey && !e.ctrlKey && !e.altKey && !typing(e.target);
      if (!slash) return;
      if (rest === null) return;
      e.preventDefault();
      go();
    };
    // the top bar's "Search or ask anything" (sidebar v2) asks for the same as ⌘K
    const onAsk = () => {
      if (rest !== null) go();
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener(ASK_EVENT, onAsk);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(ASK_EVENT, onAsk);
    };
  }, [rest, here, today, openPanel]);
  if (!here || (today && ds) || (session && !session.live)) return null; // (a conversation that has nothing to ask with draws no orb)
  const w = (key: string) => words[key] ?? key;
  const name = w("ask.orb.open");
  return (
    <>
      <button
        ref={orbRef}
        type="button"
        data-ask="orb"
        aria-label={unseen ? `${name}. ${w("ask.orb.new")}` : name}
        aria-haspopup="dialog"
        aria-expanded={open}
        title={name}
        onClick={() => (open ? closePanel() : openPanel())}
        onMouseEnter={() => {
          wakeAsk();
          void import("./AskPanelHost");
        }}
        onPointerDown={wakeAsk}
        onFocus={() => {
          wakeAsk();
          void import("./AskPanelHost");
        }}
        className={`${today ? "md:hidden " : ""}[body:has([data-orb-avoid])_&]:max-md:hidden [body:has([data-chat=conversation])_&]:hidden [body:has(main_:is(input,textarea,select):focus)_&]:max-md:hidden fixed bottom-[calc(4rem+env(safe-area-inset-bottom)+1rem)] right-4 z-30 grid size-14 place-items-center rounded-full round-ok border border-brand-edge/70 bg-surface shadow-[var(--v2-shadow-pop)] transition-transform duration-150 hover:scale-105 focus-visible:outline-2 motion-reduce:transition-none md:bottom-6 md:right-6 print:hidden ${open ? "max-md:hidden" : ""}`}
      >
        <Orb px={44} state={session?.floatOrb ?? "ambient"} />
        {unseen ? <span data-ask="dot" aria-hidden="true" className="absolute right-0 top-0 size-3.5 rounded-full border-2 border-surface bg-brand" /> : null}
      </button>
      {open && (session || voice) ? <AskPanel session={session} chips={chipsForPath(rest ?? "", tab).map((k) => chipWords[k] ?? k)} onClose={closePanel} voice={voice} /> : null}
    </>
  );
}

export { orbStateOf };
