"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useRef, useState } from "react";

import type { WaitlistWords } from "@/components/v2/site/WaitlistForm";
import type { WaitlistLang, WaitlistResult } from "@/lib/waitlist/types";

import { BIZ_EVENT, chosenBiz } from "./events";

// the form's code and its inputs arrive only when the sheet is first opened: nothing to type into is in the page at load
const WaitlistForm = dynamic(() => import("@/components/v2/site/WaitlistForm").then((m) => m.WaitlistForm), { ssr: false });

export type SheetForm = { lang: string; types: readonly { slug: string; name: string }[]; langs: readonly { code: WaitlistLang; name: string }[]; words: WaitlistWords; turnstile: string | null; action: (input: unknown) => Promise<WaitlistResult> };

/** Every "Get free early access" on the page is a link to the section at the foot (so it still goes somewhere without script); with script it opens this sheet instead. */
export const EARLY_LINK = 'a[href="#early-access"], a[data-early]';

/**
 * The early-access form in a sheet (owner, 11 Dec 2026): from the bottom on a phone, a dialog on a desktop. The same form, words, consent, check and action as before; only where it is drawn changed. It is a native modal
 * <dialog> (Escape closes it, the page behind cannot be reached), the browser's Back closes it, and once opened it stays, so what was typed is still there on the next opening.
 */
export function EarlySheet({ form, title, close }: { form: SheetForm; title: string; close: string }) {
  const [made, setMade] = useState(false);
  const [open, setOpen] = useState(false);
  const [type, setType] = useState<{ value: string; label: string } | null>(null);
  const ref = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const pushed = useRef(false);

  const show = useCallback((from: HTMLElement | null) => {
    opener.current = from;
    setMade(true);
    setOpen(true);
  }, []);
  const hide = useCallback(() => setOpen(false), []);

  useEffect(() => {
    const click = (e: MouseEvent) => {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const link = (e.target as Element | null)?.closest?.(EARLY_LINK) as HTMLElement | null;
      if (!link) return;
      e.preventDefault();
      show(link);
    };
    const business = (e: Event) => setType((e as CustomEvent<{ value: string; label: string }>).detail);
    // a business chosen before this sheet started listening (an advert's ?biz=, read by the picker first) still fills the form
    const before = chosenBiz();
    if (before) setType(before);
    document.addEventListener("click", click);
    window.addEventListener(BIZ_EVENT, business);
    return () => {
      document.removeEventListener("click", click);
      window.removeEventListener(BIZ_EVENT, business);
    };
  }, [show]);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) {
      el.showModal();
      document.documentElement.style.overflow = "hidden";
      window.history.pushState({ ...window.history.state, s19Sheet: true }, "");
      pushed.current = true;
    } else if (!open && el.open) {
      el.close();
      document.documentElement.style.overflow = "";
      if (pushed.current) {
        pushed.current = false;
        window.history.back();
      }
      opener.current?.focus?.();
    }
  }, [open, made]);

  useEffect(() => {
    const back = () => {
      if (!pushed.current) return;
      pushed.current = false;
      setOpen(false);
    };
    window.addEventListener("popstate", back);
    return () => {
      window.removeEventListener("popstate", back);
      document.documentElement.style.overflow = "";
    };
  }, []);

  if (!made) return null;
  // the chosen tile pre-fills the kind of business; a form already filled in keeps what was typed (the key changes only while the form has not been touched)
  return (
    <dialog
      ref={ref}
      className="sheet9"
      data-part="early-sheet"
      aria-labelledby="sheet9-h"
      onClose={hide}
      onCancel={(e) => {
        e.preventDefault();
        hide();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) hide(); // the backdrop
      }}
    >
      <div className="sheet9-in">
        <div className="sheet9-top">
          <h2 id="sheet9-h">{title}</h2>
          <button type="button" className="sheet9-close" onClick={hide} aria-label={close}>
            <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
              <path d="M6 6l12 12M18 6 6 18" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
            </svg>
          </button>
        </div>
        <div className="cta-form" data-part="early-access-form">
          <WaitlistForm lang={form.lang} types={form.types} langs={form.langs} words={form.words} turnstile={form.turnstile} action={form.action} privacyHref="/privacy" preset={type} />
        </div>
      </div>
    </dialog>
  );
}
