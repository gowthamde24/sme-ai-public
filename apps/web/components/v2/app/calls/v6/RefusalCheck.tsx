"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import { quietButton } from "@/components/v2/quiet-button";
import type { RefusalCheck as Check } from "@/lib/api/calls";

import { makeT, type Words } from "../../words";

export type RefusalResult = { ok: true; answer: "asked" | "fine"; onDoNotCall: boolean | null; callsNow?: Check["callsNow"] } | { ok: false; error: "forbidden" | "nothing" | "on_list" | "invalid" | "down" };
export type RefusalProps = { words: Words; check: Check; answer: ((a: "asked" | "fine") => Promise<RefusalResult>) | null };

const askedBtn = `${quietButton} border-red-text! text-red-text!`;

/**
 * "Did they ask not to be called?" on the call's page (C1 refusal_to_check, 27 Dec 2026; Owner and Admin answer, Sales only sees the state): the question near the top while it is open, with the SAME two answers as on
 * Today; "They asked not to be called" is asked once more because it cannot be taken back. With `fine` the small "They asked not to be called" button stays; with `asked` only the fact. There is no recording: the text says to
 * READ the marked line below. After an answer, one short line says what happens.
 */
export function RefusalCheck({ words, check, answer }: RefusalProps) {
  const t = makeT(words);
  const router = useRouter();
  const [state, setState] = React.useState(check.state);
  const [sure, setSure] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  // what calls_now says now (it changes with the answer); null = an API without it: the older words
  const [now, setNow] = React.useState(check.callsNow);
  const [said, setSaid] = React.useState<{ ok: boolean; text: string } | null>(null);
  const may = check.canAnswer && answer !== null;
  // the saved people an answer is about, all of them, never cut (an answer puts every one of them on the list, and nobody else)
  const names = check.people.join(", ");
  async function send(a: "asked" | "fine") {
    if (!answer || busy) return;
    setBusy(true);
    setSaid(null);
    const r = await answer(a).catch((): RefusalResult => ({ ok: false, error: "down" }));
    setBusy(false);
    if (!r.ok) return setSaid({ ok: false, text: t(`calls6.refusal.err.${r.error}`) });
    setSure(false);
    setState(a);
    setNow(r.callsNow ?? null);
    setSaid({ ok: true, text: t(r.callsNow ? `calls6.refusal.now.${a}.${r.callsNow}` : a === "fine" ? "calls6.refusal.done.fine" : r.onDoNotCall === false ? "calls6.refusal.done.nolist" : "calls6.refusal.done.asked") });
    router.refresh();
  }
  return (
    <section aria-label={t("calls6.refusal.title")} data-part="refusal-check" data-state={state} className="flex min-w-0 flex-col gap-2 rounded-xl border border-amber-text bg-amber-bg p-3.5 text-[14px] text-ink">
      {state === "open" ? (
        <>
          <h3 className="m-0 text-[15px] font-bold">{t("calls6.refusal.title")}</h3>
          {names ? <p className="m-0 [overflow-wrap:anywhere]" data-part="refusal-people">{t("calls6.refusal.about", { names })}</p> : null}
          <p className="m-0">{t(!may ? "calls6.refusal.sales" : check.line !== null ? "calls6.refusal.read.line" : "calls6.refusal.read.all")}</p>
          <p className="m-0 text-muted">{t(now && now !== "free" ? `calls6.refusal.now.open.${now}` : check.holdsCalls ? "calls6.refusal.holds" : "calls6.refusal.nonumber")}</p>
          {may ? (
            sure ? (
              <div className="flex flex-col gap-2" data-part="refusal-sure">
                <p className="m-0 font-semibold [overflow-wrap:anywhere]">{t("calls6.refusal.sure")}{check.people.length > 1 ? ` ${t("calls6.refusal.sure.people", { names })}` : ""}</p>
                <div className="flex flex-wrap gap-2">
                  <button type="button" disabled={busy} onClick={() => void send("asked")} className={askedBtn}>
                    {t("calls6.refusal.yes")}
                  </button>
                  <button type="button" disabled={busy} onClick={() => setSure(false)} className={quietButton}>
                    {t("calls6.refusal.back")}
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex flex-wrap gap-2">
                <button type="button" data-act="refusal-asked" disabled={busy} onClick={() => setSure(true)} className={askedBtn}>
                  {t("calls6.refusal.asked")}
                </button>
                <button type="button" data-act="refusal-fine" disabled={busy} onClick={() => void send("fine")} className={quietButton}>
                  {t("calls6.refusal.fine")}
                </button>
              </div>
            )
          ) : (
            <p className="m-0 text-sm text-muted">{t("calls6.refusal.owner_only")}</p>
          )}
        </>
      ) : state === "asked" ? (
        <>
          <p className="m-0 font-semibold">{t(now ? "calls6.refusal.is_asked.plain" : check.holdsCalls ? "calls6.refusal.is_asked" : "calls6.refusal.is_asked.plain")}</p>
          {now && !said?.ok ? <p className="m-0">{t(`calls6.refusal.now.asked.${now === "no_number" ? "no_number" : "listed"}`)}</p> : null}
        </>
      ) : (
        <>
          <p className="m-0">{t("calls6.refusal.is_fine")}</p>
          {now && !said?.ok ? <p className="m-0">{t(`calls6.refusal.now.fine.${now}`)}</p> : null}
          {may ? (
            sure ? (
              <div className="flex flex-col gap-2" data-part="refusal-sure">
                <p className="m-0 font-semibold [overflow-wrap:anywhere]">{t("calls6.refusal.sure")}{check.people.length > 1 ? ` ${t("calls6.refusal.sure.people", { names })}` : ""}</p>
                <div className="flex flex-wrap gap-2">
                  <button type="button" disabled={busy} onClick={() => void send("asked")} className={askedBtn}>
                    {t("calls6.refusal.yes")}
                  </button>
                  <button type="button" disabled={busy} onClick={() => setSure(false)} className={quietButton}>
                    {t("calls6.refusal.back")}
                  </button>
                </div>
              </div>
            ) : (
              <button type="button" data-act="refusal-asked" onClick={() => setSure(true)} className={`${askedBtn} self-start`}>
                {t("calls6.refusal.asked")}
              </button>
            )
          ) : null}
        </>
      )}
      {said ? (
        <p role={said.ok ? "status" : "alert"} className={`m-0 font-medium ${said.ok ? "text-green-text" : "text-red-text"}`} data-part="refusal-said">
          {said.text}
        </p>
      ) : null}
    </section>
  );
}
