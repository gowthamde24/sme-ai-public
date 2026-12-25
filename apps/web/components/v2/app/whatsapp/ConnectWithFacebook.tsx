"use client";

import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";

import type { Connected, ConnectInput } from "@/lib/api/whatsapp";
import { noSubscription, reloadDue, reloadStarted, useFullLoadGuard } from "./FullLoadGuard";
import { loadFacebookSdk, loginOptions, readSignupMessage, type FbSdk } from "@/lib/whatsapp/embedded-signup";

import { FailureNote } from "../cc/FailureNote";
import { card, h2, help, okLine, primary, type Failed } from "../cc/kit";
import { makeT, type Words } from "../words";
import type { Out } from "./wa-types";
import { waSentence } from "./wa-model";

export type SignupConfig = { appId: string; configId: string; graphVersion: string; /** The `extras` of `FB.login` ready-made by the API for its Embedded Signup version (v5), passed to Meta as they are; null = the v4 ones. */ launchExtras?: Record<string, unknown> | null; /** The API can record a number that stays on the WhatsApp Business app (its `onboarding_types` has "coexistence"). */ coexistence?: boolean };
/** How long the second half of Meta's answer may take after the first. Both come within seconds when the window is done; while NOTHING has come the shop is still in Meta's window and there is no limit. */
export const HALF_ANSWER_MS = 60_000;
type State = "idle" | "connecting" | "saving" | "connected" | "slow" | "cancelled" | "failed";

/**
 * "Connect with Facebook" (Meta Embedded Signup, Customer Zero): the Owner presses one button, Meta's window opens, the shop picks its WhatsApp Business account and number (a number on the WhatsApp Business app can stay on it), and we record it.
 * Meta's SDK is loaded only here, on first press (route-JS budget). Two answers arrive in either order: the short `code` (from `FB.login`) and the account and number (a window message); when both are in, they go to our API once. The states are plain:
 * connecting, connected (the number and the name WhatsApp verified), cancelled, failed (with Meta's reason in words when it gave one). `sdk` is for the tests.
 */
export function ConnectWithFacebook({ words, config, connect, onConnected, door = null, sdk = loadFacebookSdk }: { /** the way to the four ticks that open the shop for real customers, under "Connected" (null = they are done) */ door?: ReactNode; words: Words; config: SignupConfig; connect: (f: ConnectInput) => Promise<Out<Connected>>; onConnected?: (c: Connected) => void; sdk?: (appId: string, version: string) => Promise<FbSdk> }) {
  const t = makeT(words);
  const [state, setState] = useState<State>("idle");
  const [reason, setReason] = useState("");
  const [failure, setFailure] = useState<Failed | null>(null);
  const [done, setDone] = useState<Connected | null>(null);
  const got = useRef<{ code: string | null; ids: { wabaId: string | null; messagingAccountIds: string[]; phoneNumberId: string | null; coexistence: boolean; isOnBizApp: boolean | null } | null; sent: boolean }>({ code: null, ids: null, sent: false });
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const listener = useRef<((e: MessageEvent) => void) | null>(null);
  // the popup can answer back only if THIS document was loaded on a page with the popup-friendly opener policy (next.config.ts); an in-app move from another page keeps that page's policy. Then the page is loaded
  // once more, for real, before the button can be pressed (FullLoadGuard, also drawn here). `ready` is read without a timer: "not ready" in the server's snapshot, and on the client ready unless that reload is due,
  // so React settles it with the mount and the first screen a person (or a test) reads has the button on.
  const ready = useSyncExternalStore(noSubscription, () => !reloadStarted() && !reloadDue(window.location.pathname), () => false);
  useFullLoadGuard();

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
      if (listener.current) window.removeEventListener("message", listener.current);
    },
    [],
  );

  async function finishIfReady() {
    const g = got.current;
    if (g.sent) return;
    if (!g.code || !g.ids) {
      if (!listener.current) return; // Meta's window already said cancel or error: that answer stands
      // one half is here: the other gets a minute, then the page says that Meta has not finished and the button is on again. It keeps listening: a half that comes even later still connects
      timer.current ??= setTimeout(() => {
        setState("slow");
      }, HALF_ANSWER_MS);
      return;
    }
    g.sent = true;
    stopTimer();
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
  function stopTimer() {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  }
  function stopListening() {
    stopTimer();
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
    stopListening();
    const mine: typeof got.current = { code: null, ids: null, sent: false };
    got.current = mine;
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
      if (got.current !== mine) return; // an answer to an earlier press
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
        <>
          <p role="status" className={okLine} data-part="fb-connected">
            {t("wa.fb.connected", { phone: done.displayPhone ?? "", name: done.verifiedName ?? "" })}
          </p>
          {door}
        </>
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
      {state === "slow" ? (
        <p role="status" className={help} data-part="fb-slow">
          {t("wa.fb.slow")}
        </p>
      ) : null}
      {state === "cancelled" ? (
        <p role="status" className={help} data-part="fb-cancelled">
          {t("wa.fb.cancelled")}
        </p>
      ) : null}
      {state === "failed" ? (
        <div role="alert" className="flex flex-col gap-1" data-part="fb-failed">
          {failure ? <FailureNote failure={failure} words={words} own={(code) => (code === "conflict" ? t("wa.fb.conflict") : waSentence(code, t))} /> : <p className="m-0 text-sm font-medium text-red-text">{reason ? t("wa.fb.failed.why", { why: reason }) : t("wa.fb.failed")}</p>}
          {/* "wait a while" is not followed by "press the button again" */}
          {failure?.code === "whatsapp_number_wait" ? null : <p className={help}>{t("wa.fb.tryagain")}</p>}
        </div>
      ) : null}
    </section>
  );
}

export { needsFullLoad, reloadDue } from "./FullLoadGuard";

export default ConnectWithFacebook;
