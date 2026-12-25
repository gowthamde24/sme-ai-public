"use client";

import * as React from "react";

import type { AssistantStatus } from "@/lib/assistant-status/types";

import { StatusSwitch } from "../ds/StatusSwitch";
import { MissingBox, PauseAsk, useGoLive, type GoLiveAct } from "../my-assistant/GoLiveButton";
import { alertBox } from "../ui";
import { makeT, type Words } from "../words";

/** The top row of the main assistant's card with its switch (the Owner's; owner, 24 Dec 2026): the SAME Go live / Pause as My assistant. Turning off is asked once; while something is missing the switch is off and the way to fix it stands under the row. */
export function MainSwitch({ name, status, words, base, act, top, children }: { name: string; status: AssistantStatus; words: Words; base: string; act: GoLiveAct; top: React.ReactNode; children: React.ReactNode }) {
  const t = makeT(words);
  const uid = React.useId();
  const box = React.useRef<HTMLDivElement>(null);
  const go = useGoLive({ state: status.state, canGoLive: status.canGoLive, missing: status.missing, act });
  const back = () => box.current?.focus();
  return (
    <>
      <div ref={box} tabIndex={-1} className="flex items-start gap-3 outline-none">
        {top}
        <StatusSwitch on={go.live} label={name} onText={t("emp.status.on")} offText={t(`nav.assistant.${status.state}`)} busy={go.busy || go.ask} disabled={go.blocked} onChange={go.press} />
      </div>
      {go.ask ? (
        <PauseAsk
          t={t}
          name={name}
          onYes={() => {
            back();
            go.run();
          }}
          onNo={() => {
            back();
            go.keep();
          }}
        />
      ) : null}
      {go.showMissing ? <MissingBox id={uid} t={t} lack={go.lack} base={base} /> : null}
      {go.done ? (
        <p role="status" className="sr-only">
          {t(go.done === "live" ? "mya.live.done" : "mya.pause.done")}
        </p>
      ) : null}
      {children}
      {go.error ? (
        <p role="alert" className={`${alertBox} m-0`}>
          {t(`mya.err.${go.error}`)}
        </p>
      ) : null}
    </>
  );
}
