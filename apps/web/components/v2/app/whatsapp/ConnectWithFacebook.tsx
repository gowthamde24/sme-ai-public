"use client";

import { useEffect, useRef, useState } from "react";

import type { Connected, ConnectInput } from "@/lib/api/whatsapp";
import { isMetaPopupPage } from "@/lib/security/meta-popup-pages";
import { loadFacebookSdk, loginOptions, readSignupMessage, type FbSdk } from "@/lib/whatsapp/embedded-signup";

import { FailureNote } from "../cc/FailureNote";
import { card, h2, help, okLine, primary, type Failed } from "../cc/kit";
import { makeT, type Words } from "../words";
import type { Out } from "./wa-types";
import { waSentence } from "./wa-model";

export type SignupConfig = { appId: string; configId: string; graphVersion: string; /** The `extras` of `FB.login` ready-made by the API for its Embedded Signup version (v5), passed to Meta as they are; null = the v4 ones. */ launchExtras?: Record<string, unknown> | null; /** The API can record a number that stays on the WhatsApp Business app (its `onboarding_types` has "coexistence"). */ coexistence?: boolean };
type State = "idle" | "connecting" | "saving" | "connected" | "cancelled" | "failed";

/**
 * "Connect with Facebook" (Meta Embedded Signup, Customer Zero): the Owner presses one button, Meta's window opens, the shop picks its WhatsApp Business account and number (a number on the WhatsApp Business app can stay on it), and we record it.
 * Meta's SDK is loaded only here, on first press (route-JS budget). Two answers arrive in either order: the short `code` (from `FB.login`) and the account and number (a window message); when both are in, they go to our API once. The states are plain:
 * connecting, connected (the number and the name WhatsApp verified), cancelled, failed (with Meta's reason in words when it gave one). `sdk` is for the tests.
 */
export function ConnectWithFacebook({ words, config, connect, onConnected, sdk = loadFacebookSdk }: { words: Words; config: SignupConfig; connect: (f: ConnectInput) => Promise<Out<Connected>>; onConnected?: (c: Connected) => void; sdk?: (appId: string, version: string) => Promise<FbSdk> }) {
  const t = makeT(words);
  const [state, setState] = useState<State>("idle");
  const [reason, setReason] = useState("");
  const [failure, setFailure] = useState<Failed | null>(null);
  const [done, setDone] = useState<Connected | null>(null);
  const got = useRef<{ code: string | null; ids: { wabaId: string | null; messagingAccountIds: string[]; phoneNumberId: string | null; coexistence: boolean; isOnBizApp: boolean | null } | null; sent: boolean }>({ code: null, ids: null, sent: false });
  const listener = useRef<((e: MessageEvent) => void) | null>(null);
  // the popup can answer back only if THIS document was loaded on a page with the popup-friendly opener policy (next.config.ts); an in-app move from another page keeps that page's policy. Then the page is loaded
  // once more, for real, before the button can be pressed (pathname only; a one-time guard per page in this tab, so a reload that did not help never loops). `ready` keeps the button off until this is checked.
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (needsFullLoad(window.location.pathname)) {
      window.location.reload();
      return;
    }
    const id = window.setTimeout(() => setReady(true), 0);
    return () => window.clearTimeout(id);
  }, []);

  useEffect(
    () => () => {
      if (listener.current) window.removeEventListener("message", listener.current);
    },
    [],
  );

  async function finishIfReady() {
    const g = got.current;
    if (g.sent || !g.code || !g.ids) return;
    g.sent = true;
    setState("saving");
    const ids = g.ids;
    // version 4 names the account `waba_id`, version 5 `messaging_account_ids` (and may not name the number): the API takes either; `coexistence` (the v4 field) only where the API said it can record it; `is_on_biz_app` is v5's own fact
    const r = await connect({
      code: g.code,
      ...(ids.wabaId !== null ? { wabaId: ids.wabaId } : {}),
      ...(ids.messagingAccountIds.length > 0 ? { messagingAccountIds: ids.messagingAccountIds } : {}),
      ...(ids.phoneNumberId !== null ? { phoneNumberId: ids.phoneNumberId } : {}),
      ...(ids.isOnBizApp !== null ? { isOnBizApp: ids.isOnBizApp } : config.coexistence && ids.coexistence ? { coexistence: true as const } : {}),
    });
    stopListening();
    if (!r.ok) {
      setFailure(r);
      setState("failed");
      return;
    }
    setDone(r.data);
    setState("connected");
    onConnected?.(r.data);
  }
  function stopListening() {
    if (listener.current) window.removeEventListener("message", listener.current);
    listener.current = null;
  }
  function fail(why: string) {
    stopListening();
    setReason(why);
    setFailure(null);
    setState("failed");
  }

  async function start() {
    got.current = { code: null, ids: null, sent: false };
    setReason("");
    setFailure(null);
    setDone(null);
    setState("connecting");
    let fb: FbSdk;
    try {
      fb = await sdk(config.appId, config.graphVersion);
    } catch {
      return fail("");
    }
    stopListening();
    listener.current = (e: MessageEvent) => {
      const m = readSignupMessage(e);
      if (!m) return;
      if (m.kind === "cancel") {
        stopListening();
        setState("cancelled");
      } else if (m.kind === "error") fail(m.reason);
      else {
        got.current.ids = { wabaId: m.wabaId, messagingAccountIds: m.messagingAccountIds, phoneNumberId: m.phoneNumberId, coexistence: m.coexistence, isOnBizApp: m.isOnBizApp };
        void finishIfReady();
      }
    };
    window.addEventListener("message", listener.current);
    fb.login((r) => {
      const code = r.authResponse?.code;
      if (!code) {
        if (!got.current.ids) {
          stopListening();
          setState("cancelled");
        }
        return;
      }
      got.current.code = code;
      void finishIfReady();
    }, loginOptions(config.configId, config.launchExtras ?? null));
  }

  const busy = state === "connecting" || state === "saving";
  return (
    <section className={card} aria-labelledby="wa-fb-title" data-part="connect-facebook" data-fb-state={state}>
      <h2 id="wa-fb-title" className={h2}>
        {t("wa.fb.title")}
      </h2>
      <p className="text-base">{t("wa.fb.body")}</p>
      {config.coexistence ? <p className={help}>{t("wa.fb.coexistence")}</p> : null}
      {state === "connected" && done ? (
        <p role="status" className={okLine} data-part="fb-connected">
          {t("wa.fb.connected", { phone: done.displayPhone ?? "", name: done.verifiedName ?? "" })}
        </p>
      ) : (
        <div>
          <button type="button" onClick={() => void start()} disabled={busy || !ready} className={primary} data-act="connect-facebook">
            {state === "saving" ? t("wa.fb.saving") : state === "connecting" ? t("wa.fb.connecting") : t("wa.fb.button")}
          </button>
        </div>
      )}
      {state === "connecting" ? (
        <p role="status" className={help}>
          {t("wa.fb.waiting")}
        </p>
      ) : null}
      {state === "cancelled" ? (
        <p role="status" className={help} data-part="fb-cancelled">
          {t("wa.fb.cancelled")}
        </p>
      ) : null}
      {state === "failed" ? (
        <div role="alert" className="flex flex-col gap-1" data-part="fb-failed">
          {failure ? <FailureNote failure={failure} words={words} own={(code) => waSentence(code, t)} /> : <p className="m-0 text-sm font-medium text-red-text">{reason ? t("wa.fb.failed.why", { why: reason }) : t("wa.fb.failed")}</p>}
          <p className={help}>{t("wa.fb.tryagain")}</p>
        </div>
      ) : null}
    </section>
  );
}

const RELOAD_KEY = "fb.coop.reloaded";

/**
 * True when this document was NOT loaded on the page it shows (an in-app move: the opener policy is still the one of the page it was loaded on) and this tab has not already reloaded for this page.
 * Compares pathnames only. Marks the reload before it happens, so it is done at most once per page per tab (also when session storage cannot be read: then never, rather than in a loop).
 */
export function needsFullLoad(here: string, loadedUrl: string | null = loadedDocumentUrl(), storage: Pick<Storage, "getItem" | "setItem"> | null = safeSession()): boolean {
  if (!isMetaPopupPage(here) || loadedUrl === null) return false;
  let loaded: string;
  try {
    loaded = new URL(loadedUrl).pathname;
  } catch {
    return false;
  }
  if (loaded === here || isMetaPopupPage(loaded)) return false;
  if (!storage) return false;
  try {
    if (storage.getItem(RELOAD_KEY) === here) return false;
    storage.setItem(RELOAD_KEY, here);
    return true;
  } catch {
    return false;
  }
}
function loadedDocumentUrl(): string | null {
  const nav = typeof performance !== "undefined" && typeof performance.getEntriesByType === "function" ? (performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming | undefined) : undefined;
  return nav?.name ?? null;
}
function safeSession(): Storage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

export default ConnectWithFacebook;
