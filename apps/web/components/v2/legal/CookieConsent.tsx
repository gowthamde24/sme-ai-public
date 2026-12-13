"use client";

import dynamic from "next/dynamic";
import { usePathname } from "next/navigation";

import type { Consent } from "@/lib/consent/consent";
import { openCookieSettings, saveConsent, useConsentState } from "@/lib/consent/store";

import type { CookieWords } from "./cookie-words";

// the settings panel is a chunk of its own: loaded when Settings is pressed (cookie-panel.tsx)
const Panel = dynamic(() => import("./cookie-panel").then((m) => m.Panel), { ssr: false });


const button = "inline-flex min-h-11 items-center justify-center rounded-lg border px-4 text-base font-semibold";
const primary = `${button} border-brand-edge bg-brand text-on-brand hover:brightness-95`;
const secondary = `${button} border-edge bg-surface text-ink hover:bg-surface-2`;

/**
 * The cookie notice and the cookie settings (job BH), mounted once in the root layout. The notice is a slim one-line bar (owner/planner, 21 Nov 2026; the full wording and the Privacy link are in the settings behind it) and does not block anything (it sits at the end of the page and sticks to the bottom of the window while you scroll, so at the end of a page it is below the footer, never over it): it is shown once, until the visitor presses OK or saves a choice in
 * the settings (the choice is remembered in the `sme_consent` cookie; `initial` is what the server read from it, so a visitor who has answered never sees it, and nothing flickers). The settings panel opens from the
 * "Cookie settings" link of any footer. Analytics is OFF by default and nothing here, or anywhere in the app, loads analytics.
 */
export function CookieConsent({ initial, words }: { initial: Consent; words: CookieWords }) {
  const { consent, settingsOpen } = useConsentState(initial);
  // inside the app a phone has a bottom bar (64 px and the safe area): the notice sits above it, not over it (found by the staging smoke of 26 Oct: on a first visit the notice hid the "More" button)
  const aboveBar = (usePathname() ?? "").startsWith("/app");
  // (the home page's own bottom bar waits while this notice is up: design/v9.css, .v2-sticky)
  const open = !consent.decided && !settingsOpen;
  return (
    <>
      {open ? (
        // a small bar docked at the bottom (12 Dec 2026: it covered the first screen on a phone): smaller text and buttons, the same two choices
        <section role="region" aria-labelledby="cookie-notice-h" data-cookie="notice" className={`flex min-h-11 items-center gap-2 border-t border-edge bg-surface px-3 py-0.5 text-ink shadow-[var(--v2-shadow)] ${aboveBar ? "max-md:mb-[calc(4rem+env(safe-area-inset-bottom))]" : ""}`}>
          <h2 id="cookie-notice-h" className="sr-only font-sans">
            {words["cookie.notice.title"]}
          </h2>
          <p className="m-0 min-w-0 flex-1 text-[13px] leading-tight">{words["cookie.bar.text"]}</p>
          <button type="button" onClick={() => saveConsent(false)} className={`${primary} !min-h-10 !px-4 !text-sm`}>
            {words["cookie.bar.ok"]}
          </button>
          <button type="button" onClick={openCookieSettings} className={`${secondary} !min-h-10 !px-2.5 !text-[13px]`}>
            {words["cookie.bar.settings"]}
          </button>
        </section>
      ) : null}
      {settingsOpen ? <Panel key="panel" words={words} consent={consent} /> : null}
    </>
  );
}
