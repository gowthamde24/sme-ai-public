"use client";

import * as React from "react";

import { onEmployeePage } from "@/lib/assistant-work/page-employee";
import type { OwnNow, OwnPart } from "@/lib/employees/own";

import { ASK_EVENT } from "../../today/ask/ask-event";
import { useStoredAsk } from "../../today/ask/ask-store";
import { btnMain, fieldHelp, fieldTextarea, surface } from "../../ui";
import { VoiceMic } from "../../voice-input/LazyVoiceMic";
import { makeT, type Words } from "../../words";
import { useRefreshAfterAsk } from "./use-refresh-after-ask";

const LETTERS = 1000;

/**
 * "Tell <name> what to change" (owner, 25 Dec 2026): on the page of the main assistant and of each copy, the six things as they are now and under them one box with a microphone. The words go to the assistant's chat, which opens with the
 * old and the new value on a card; nothing changes before the yes. While this is on the screen every message to the assistant belongs to THIS employee (page-employee.ts). The box is not drawn where there is no assistant to ask.
 */
export function TellBox({ id, name, now, words }: { id: string; name: string; now: OwnNow; words: Words }) {
  const t = makeT(words);
  const ask = useStoredAsk();
  const box = React.useRef<HTMLTextAreaElement>(null);
  const [text, setText] = React.useState("");
  const field = React.useId();
  useRefreshAfterAsk();
  const { byChat } = now;
  React.useEffect(() => (byChat ? onEmployeePage(id) : undefined), [byChat, id]);
  const live = byChat && ask?.live === true;
  const busy = ask?.phase === "asking";
  const shown = (part: OwnPart, value: string | string[] | null): string => {
    const v = Array.isArray(value) ? value.join(", ") : (value ?? "");
    return v === "" ? t("emp.tell.none") : part === "tone" ? t(`otp.style.${v}`) : v;
  };
  const send = () => {
    const said = text.trim();
    if (!ask || !said || busy) return;
    window.dispatchEvent(new Event(ASK_EVENT));
    const go = () => void ask.ask(said);
    if (ask.mode === "do") {
      ask.setMode("ask"); // the chat stood on "Do it" (a task for customers): this is a question to the assistant
      window.setTimeout(go, 0);
    } else go();
    setText("");
  };
  return (
    <section data-part="emp-tell" className={surface}>
      <h3 className={`${live ? "mt-5" : "mt-0"} mb-2 text-[15px] font-semibold text-ink`}>{t("emp.tell.now")}</h2>
      <dl data-part="emp-now" className="m-0 grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-x-3 gap-y-2 text-[15px] sm:grid-cols-[minmax(9rem,auto)_1fr] sm:gap-x-4">
        {now.items.map((i) => (
          <React.Fragment key={i.part}>
            <dt className="min-w-0 break-words text-muted">{t(`emp.tell.part.${i.part}`)}</dt>
            <dd data-now={i.part} className="m-0 min-w-0 break-words text-ink">
              {shown(i.part, i.shown)}
              {i.fromMain ? <span className="text-muted"> · {t("emp.tell.same")}</span> : null}
            </dd>
          </React.Fragment>
        ))}
      </dl>
      {live ? (
        <form
          className="mt-5 border-t border-line pt-4"
          onSubmit={(e) => {
            e.preventDefault();
            send();
          }}
        >
          <h2 className="m-0 text-lg font-bold text-ink">
            <label htmlFor={field}>{t("emp.tell.h", { name })}</label>
          </h2>
          <p id={`${field}-n`} className={`${fieldHelp} mb-2`}>
            {t("emp.tell.note")}
          </p>
          <div className="flex items-start gap-2">
            <textarea ref={box} id={field} rows={2} data-voice="allow" aria-describedby={`${field}-n`} value={text} maxLength={LETTERS} placeholder={t("emp.tell.ph")} onChange={(e) => setText(e.target.value)} className={`${fieldTextarea} min-w-0 flex-1`} />
            <VoiceMic target={box} size="icon" />
          </div>
          <button type="submit" disabled={text.trim() === "" || busy} className={`${btnMain} mt-3`}>
            {t("emp.tell.send")}
          </button>
        </form>
      ) : null}
    </section>
  );
}
