"use client";

import * as React from "react";

/**
 * The layout of the Chats page on a wide screen (owner, 27 Dec 2026: "make the chat expandable, like real WhatsApp"): the customer's profile panel on the right is closed by default (the chat uses the width), a button in
 * the chat header opens it (a click on the name does too) and another one expands the chat over the list; Esc brings the list back. The choice is remembered in this browser. On a phone nothing of this applies: the profile is
 * its own page (`?card=1`), the list and the chat are screens of their own.
 */
type Layout = { expanded: boolean; toggleExpanded: () => void; profile: boolean; setProfile: (on: boolean) => void };
const Ctx = React.createContext<Layout | null>(null);
/** null outside the page (a test or a screen that draws a Conversation alone): the buttons that need it are not drawn */
export const useChatLayout = (): Layout | null => React.useContext(Ctx);

const KEY = "sme.chats.expanded";
const listeners = new Set<() => void>();
const subscribeExpanded = (cb: () => void): (() => void) => {
  listeners.add(cb);
  window.addEventListener("storage", cb);
  return () => (listeners.delete(cb), window.removeEventListener("storage", cb));
};
const readExpanded = (): boolean => {
  try {
    return window.localStorage.getItem(KEY) === "1";
  } catch {
    return memory;
  }
};
let memory = false;
const writeExpanded = (on: boolean): void => {
  memory = on;
  try {
    window.localStorage.setItem(KEY, on ? "1" : "0");
  } catch {
    /* the choice lasts for this page only */
  }
  listeners.forEach((l) => l());
};
const COLS: Record<string, string> = {
  "false-false": "lg:grid-cols-[330px_minmax(0,1fr)]",
  "false-true": "lg:grid-cols-[minmax(0,1fr)_320px] min-[1500px]:grid-cols-[330px_minmax(0,1fr)_320px]", // below 1500 px the open profile takes the list's place (the list is back when it closes), so the chat and its box keep their width
  "true-false": "lg:grid-cols-[minmax(0,1fr)]",
  "true-true": "lg:grid-cols-[minmax(0,1fr)_320px]",
};

export function ChatGrid({ list, listHidden, conversation, conversationHidden, profile: profileNode, profileOnPhone, closeLabel }: { list: React.ReactNode; listHidden: boolean; conversation: React.ReactNode; conversationHidden: boolean; profile: React.ReactNode; profileOnPhone: boolean; closeLabel: string }) {
  // whether the chat is expanded is kept in this browser (read without a flash after the first draw; a browser that keeps nothing: the default)
  const expanded = React.useSyncExternalStore(subscribeExpanded, readExpanded, () => false);
  const [profile, setProfile] = React.useState(false);
  const toggleExpanded = React.useCallback(() => {
    writeExpanded(!readExpanded());
  }, []);
  React.useEffect(() => {
    if (!expanded && !profile) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || e.defaultPrevented) return;
      if (profile) setProfile(false);
      else if (expanded) toggleExpanded();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [expanded, profile, toggleExpanded]);
  const value = React.useMemo(() => ({ expanded, toggleExpanded, profile, setProfile }), [expanded, toggleExpanded, profile]);
  return (
    <Ctx.Provider value={value}>
      <div data-part="chat-grid" data-expanded={expanded ? "yes" : undefined} data-profile={profile ? "yes" : undefined} className={`mt-4 grid grid-cols-[minmax(0,1fr)] overflow-clip rounded-[var(--v2-r-card)] border border-line bg-surface shadow-[var(--v2-shadow)] ${listHidden ? "max-lg:mt-0 max-lg:h-dvh max-lg:rounded-none max-lg:border-0" : ""} lg:h-[calc(100vh-10rem)] lg:min-h-[400px] ${COLS[`${expanded}-${profile}`]}`}>
        <div className={`${listHidden ? "hidden lg:flex" : "flex"} ${expanded ? "lg:hidden" : ""} ${profile ? "lg:max-[1499px]:hidden" : ""} min-h-0 flex-col lg:border-r lg:border-line`}>{list}</div>
        <div className={`${conversationHidden ? "hidden" : "flex"} min-h-0 min-w-0 flex-col lg:flex`}>{conversation}</div>
        <div className={`${profileOnPhone ? "block" : "hidden"} ${profile ? "lg:block" : "lg:hidden"} min-h-0 overflow-y-auto lg:border-l lg:border-line`} data-part="profile-panel">
          <button type="button" onClick={() => setProfile(false)} className="m-3 mb-0 hidden min-h-11 items-center rounded-xl border border-edge bg-surface px-3.5 text-[13px] font-semibold text-ink hover:bg-surface-2 lg:inline-flex" data-part="profile-close">
            {closeLabel}
          </button>
          {profileNode}
        </div>
      </div>
    </Ctx.Provider>
  );
}
