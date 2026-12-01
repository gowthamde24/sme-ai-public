"use client";

import { useEffect, useState } from "react";

import type { InstagramReply } from "@/app/app/tenants/[tenantId]/integrations/instagram-actions";
import type { InstagramAccount, InstagramReturn, InstagramState } from "@/lib/api/instagram";

import { alertBox, btnMain, btnQuiet, checkBox, checkRow, fieldHelp, noteBox, warnBox } from "../ui";
import { makeT, type Words } from "../words";

export type InstagramActions = {
  connect: () => Promise<InstagramReply<string>>;
  accounts: () => Promise<InstagramReply<InstagramAccount[]>>;
  select: (id: string) => Promise<InstagramReply<InstagramState>>;
  disconnect: () => Promise<InstagramReply<InstagramState>>;
};

/**
 * The Instagram card of Integrations (C1's docs/contracts/instagram-dm.md, screens 1 to 4): coming soon with no button; not connected (what it does, what the shop needs, a tick, Connect); connected (the account, the last
 * message, Disconnect behind a question); needs attention (the reason, Connect again). `actions` absent = nothing can be changed (the sample of `mock` mode). Nothing is sent by itself, and the card says so.
 */
export function InstagramCard({ words, initial, back, when, actions, open = (url: string) => window.location.assign(url) }: { words: Words; initial: InstagramState; /** how the way back from Meta ended */ back: InstagramReturn | null; /** the last message's time, written on the server */ when: string | null; actions?: InstagramActions; open?: (url: string) => void }) {
  const t = makeT(words);
  const [s, setS] = useState(initial);
  const [agreed, setAgreed] = useState(false);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [accounts, setAccounts] = useState<InstagramAccount[] | null>(null);

  const run = async <T,>(move: () => Promise<InstagramReply<T>>, then: (data: T) => void) => {
    setBusy(true);
    setError(null);
    const r = await move().catch(() => ({ ok: false, error: "down" }) as const);
    if (r.ok) then(r.data);
    else setError(t(r.error === "mfa" ? "ig.err.mfa" : r.error === "forbidden" ? "ig.err.forbidden" : "ig.err"));
    setBusy(false);
  };
  // back from Meta with "yes": the accounts it shared are offered at once
  const choosing = back === "connected" && s.state !== "connected" && actions !== undefined;
  useEffect(() => {
    if (!choosing) return;
    let live = true;
    void actions.accounts().then((r) => {
      if (!live) return;
      if (r.ok) setAccounts(r.data);
      else setError(t("ig.err"));
    });
    return () => {
      live = false;
    };
    // asked once, when the page opens
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [choosing]);

  const connectButton = (word: string) => (
    <button type="button" className={`${btnMain} self-start`} disabled={busy || !actions || !agreed} onClick={() => actions && void run(actions.connect, open)}>
      {word}
    </button>
  );
  const tick = (
    <label className={checkRow}>
      <input type="checkbox" className={checkBox} checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
      <span>{t("ig.consent")}</span>
    </label>
  );
  return (
    <div className="flex flex-col gap-3" data-part="instagram" data-state={s.state}>
      <p className="m-0 text-[15px] leading-snug text-muted">{t("ig.what")}</p>
      {back && !(back === "connected" && s.state === "connected") ? <p role="alert" className={`${back === "connected" ? noteBox : warnBox} m-0`}>{t(`ig.ret.${back}`)}</p> : null}
      {s.state === "not_available" ? <p className="m-0 text-sm text-muted">{t("ig.na")}</p> : null}
      {s.state === "connected" ? (
        <>
          <p className="m-0 text-base font-semibold [overflow-wrap:anywhere]">{t("ig.connected", { username: s.username ?? "" })}</p>
          <p className="m-0 text-sm text-muted">{[when ? t("ig.last", { when }) : t("ig.nomessage"), t("ig.week", { n: s.conversations7d })].join(" · ")}</p>
        </>
      ) : null}
      {s.state === "needs_attention" ? <p role="alert" className={`${warnBox} m-0`}>{t(s.problem ? `ig.problem.${s.problem}` : "ig.problem")}</p> : null}
      {s.state === "not_connected" || s.state === "needs_attention" ? (
        <>
          {s.state === "not_connected" ? <p className={fieldHelp}>{t("ig.need")}</p> : null}
          {accounts === null ? (
            <>
              {tick}
              {connectButton(t(s.state === "needs_attention" ? "ig.again" : "ig.connect"))}
            </>
          ) : accounts.length === 0 ? (
            <p role="alert" className={`${warnBox} m-0`}>{t("ig.noaccounts")}</p>
          ) : (
            <ul className="m-0 flex list-none flex-col gap-2 p-0">
              {accounts.map((a) => (
                <li key={a.id} className="flex flex-wrap items-center justify-between gap-2">
                  <span className="[overflow-wrap:anywhere]">{a.name}</span>
                  <button type="button" className={btnQuiet} disabled={busy} onClick={() => actions && void run(() => actions.select(a.id), (next) => (setS(next), setAccounts(null)))}>
                    {t("ig.use")}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </>
      ) : null}
      {s.state === "connected" || s.state === "needs_attention" ? (
        asking ? (
          <div role="alertdialog" aria-label={t("ig.disconnect")} className={`${noteBox} m-0 flex flex-col gap-2`}>
            <p className="m-0">{t("ig.disconnect.sure")}</p>
            <div className="flex flex-wrap gap-2">
              <button type="button" className={btnQuiet} disabled={busy || !actions} onClick={() => actions && void run(actions.disconnect, (next) => (setS(next), setAsking(false), setAgreed(false)))}>
                {t("ig.disconnect.yes")}
              </button>
              <button type="button" className={btnQuiet} onClick={() => setAsking(false)}>
                {t("ig.disconnect.no")}
              </button>
            </div>
          </div>
        ) : (
          <button type="button" className={`${btnQuiet} self-start`} onClick={() => setAsking(true)}>
            {t("ig.disconnect")}
          </button>
        )
      ) : null}
      {error ? <p role="alert" className={`${alertBox} m-0`}>{error}</p> : null}
      {s.state === "not_available" ? null : <p className={fieldHelp}>{t("ig.rule")}</p>}
    </div>
  );
}
