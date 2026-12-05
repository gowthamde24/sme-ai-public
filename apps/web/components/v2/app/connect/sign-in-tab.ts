"use client";

import * as React from "react";

import { BRAND_NAME } from "@/design/brand";

/**
 * Signing in at another tool (Zoho, Salesforce, HubSpot, Pipedrive, Google Calendar) in a NEW TAB (owner, 5 Dec 2026: when the provider's page needs time, a forgotten password, a new account, a code, the same-tab move lost the
 * person's place and he never landed back in this app). The button opens a BLANK tab at once, inside the click (a window opened after the sign-in address has been asked for can be refused by the browser), clears the tab's link back to us
 * (so the provider's page cannot reach into this app), and sends it to the provider when the address arrives. A tab the browser refused is the old same-tab move. The tab that gets the person back (`OauthReturn`) saves the ticket there,
 * says it is done, tells THIS tab with a same-site message that carries only "<tool> connected" or one closed word (never the ticket), and tries to close itself. This tab waits calmly, keeps asking the page's own data (a connection saved by the other tab shows by itself), and stops after 10 minutes.
 */
export const CHANNEL = "connect-signin";
const FLAG = "connect.signin.tab";
export const MAX_WAIT_MS = 10 * 60 * 1000;
const POLL_EVERY_S = 5;

export type Say = { type: "connected" | "failed" | "ack"; tool: string; word?: string };
export type Phase = { kind: "idle" } | { kind: "waiting" } | { kind: "connected" } | { kind: "timeout" } | { kind: "failed"; word: string };
export type StartResult = { ok: true; url: string } | { ok: false; error: string; step?: string };

/** Opens the blank tab. MUST be called straight from the click (before any await). `null` = the browser refused it. */
export function openSignInTab(): Window | null {
  try {
    window.sessionStorage.setItem(FLAG, "1"); // a new tab starts with a copy of this tab's session storage: the flag tells the tab that gets the person back that it is the sign-in tab
  } catch {
    /* no storage: the return tab just does not try to close itself */
  }
  const tab = window.open("", "_blank");
  try {
    window.sessionStorage.removeItem(FLAG); // this tab is not the sign-in tab
  } catch {
    /* nothing to remove */
  }
  if (!tab) return null;
  try {
    tab.opener = null; // the provider's page must not be able to reach back into this app (reverse tab-napping)
    tab.document.title = BRAND_NAME;
    tab.document.body.textContent = "…";
  } catch {
    /* a tab that cannot be written to is still navigated below */
  }
  return tab;
}
/** True in the tab that was opened for a sign-in (it got a copy of the flag when it was opened). */
export function isSignInTab(): boolean {
  try {
    return window.sessionStorage.getItem(FLAG) === "1";
  } catch {
    return false;
  }
}
/** Tells the tab that is waiting (same site only): which tool, and connected or ONE closed word. Never a ticket, never an address. */
export function announce(say: Say): void {
  try {
    const channel = new BroadcastChannel(CHANNEL);
    channel.postMessage(say);
    channel.close();
  } catch {
    /* no channel in this browser: the waiting tab finds out by its refresh */
  }
}

/**
 * The tab that got the person back asks "is a tab waiting for this?": it tells the waiting tab (`announce`), and the waiting tab answers `ack`. Only a reply proves that another tab is waiting (a flag in session storage is not enough: not
 * every browser copies it into the new tab). Resolves true when the reply came within `ms`, false when not (a same-tab visit: nobody is waiting).
 */
export function waitForAck(tool: string, ms = 1500): Promise<boolean> {
  return new Promise((resolve) => {
    if (typeof BroadcastChannel === "undefined") return resolve(false);
    const channel = new BroadcastChannel(CHANNEL);
    const done = (answer: boolean) => {
      window.clearTimeout(timer);
      channel.close();
      resolve(answer);
    };
    const timer = window.setTimeout(() => done(false), ms);
    channel.onmessage = (event: MessageEvent<Say>) => {
      if (event.data && event.data.type === "ack" && event.data.tool === tool) done(true);
    };
  });
}

/**
 * The waiting side. `begin(start)` opens the blank tab (call it straight from the click), asks for the sign-in address, and moves the tab there (or this tab, if the browser refused the new one). `onChange` is a refresh of the
 * page's own data (every 5 s while waiting, and when the other tab says it is done).
 */
export function useSignInTab({ tool, onChange, connected = false }: { tool: string; onChange: () => void; /** the page's own data says this tool IS connected (from the card, not from a message): the waiting is over */ connected?: boolean }) {
  const [raw, setPhase] = React.useState<Phase>({ kind: "idle" });
  const [tabGone, setTabGone] = React.useState(false);
  const tab = React.useRef<Window | null>(null);
  const change = React.useRef(onChange);
  React.useEffect(() => {
    change.current = onChange;
  });
  // the card turning connected ends the waiting, whoever told us (the message, the refresh, or a reload)
  const phase: Phase = connected && raw.kind === "waiting" ? { kind: "connected" } : raw;
  React.useEffect(() => {
    if (typeof BroadcastChannel === "undefined") return;
    const channel = new BroadcastChannel(CHANNEL);
    channel.onmessage = (event: MessageEvent<Say>) => {
      const say = event.data;
      if (!say || say.tool !== tool || (say.type !== "connected" && say.type !== "failed")) return;
      channel.postMessage({ type: "ack", tool } satisfies Say); // "I am here": the other tab may say it can be closed
      tab.current = null;
      setTabGone(false);
      setPhase(say.type === "connected" ? { kind: "connected" } : { kind: "failed", word: typeof say.word === "string" && /^[a-z_]{1,30}$/.test(say.word) ? say.word : "error" });
      change.current();
    };
    return () => channel.close();
  }, [tool]);
  const waiting = phase.kind === "waiting";
  React.useEffect(() => {
    if (!waiting) return;
    let seconds = 0;
    const timer = window.setInterval(() => {
      seconds += 1;
      // window.closed is only a HINT: a provider that cuts the link between tabs makes it read "closed" while the person is still signing in, so it never ends the waiting
      if (tab.current?.closed) setTabGone(true);
      if (seconds * 1000 >= MAX_WAIT_MS) {
        tab.current?.close();
        tab.current = null;
        setPhase({ kind: "timeout" });
        return;
      }
      if (seconds % POLL_EVERY_S === 0) change.current(); // the page's own data: a connection saved by the other tab shows here even if no message came
    }, 1000);
    return () => window.clearInterval(timer);
  }, [waiting]);
  const begin = async (start: () => Promise<StartResult>): Promise<StartResult> => {
    const opened = openSignInTab(); // FIRST: it only counts as the person's own click if nothing was awaited before it
    const result = await start();
    if (!result.ok) {
      opened?.close();
      return result;
    }
    if (opened && !opened.closed) {
      tab.current = opened;
      setTabGone(false);
      setPhase({ kind: "waiting" });
      opened.location.href = result.url;
    } else {
      window.location.assign(result.url); // the browser refused the new tab: the old way
    }
    return result;
  };
  const cancel = () => {
    tab.current?.close();
    tab.current = null;
    setTabGone(false);
    setPhase({ kind: "idle" });
  };
  return { phase, begin, cancel, tabGone };
}
