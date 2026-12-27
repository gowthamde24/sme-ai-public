"use client";

import * as React from "react";

import type { NewVersions as Data, VersionLanguage } from "@/lib/api/new-versions";
import type { FailedTemplate } from "@/lib/api/whatsapp";

import { Card } from "../Card";
import { FailureNote } from "../cc/FailureNote";
import type { Failed } from "../cc/kit";
import { makeT, type Say, type Words } from "../words";
import { waSentence } from "./wa-model";
import type { Out } from "./wa-types";

export type SubmitNewVersions = () => Promise<Out<{ submitted: number; failed: FailedTemplate[]; versions: Data }>>;

const STATE_WORD = { new: "wa.tpl.plain.draft", waiting: "wa.tpl.plain.submitted", approved: "wa.tpl.plain.approved", refused: "wa.tpl.plain.rejected", stopped: "wa.nv.stopped" } as const;
/** WhatsApp's closed reason words, as three plain sentences; any other word says only that no reason was given. */
const WHY: Record<string, string> = { INVALID_FORMAT: "wa.nv.why.format", TAG_CONTENT_MISMATCH: "wa.nv.why.kind", INCORRECT_CATEGORY: "wa.nv.why.kind", ABUSIVE_CONTENT: "wa.nv.why.rules", SCAM: "wa.nv.why.rules", PROMOTIONAL: "wa.nv.why.kind" };
const LATER = ["rate_limited", "unavailable"];

/** What the person reads under a language: which version customers get, and why WhatsApp said no. */
function lineOf(x: VersionLanguage, t: Say): string | null {
  if (x.state === "approved") return t("wa.nv.in_use.new");
  if (x.state !== "refused" && x.state !== "stopped") return null;
  return [t(WHY[x.rejectCode ?? ""] ?? "wa.nv.why.none"), x.inUse === "old" ? t("wa.nv.in_use.old") : null].filter(Boolean).join(" ");
}

/**
 * "New versions of 3 messages are ready" on the message templates page (owner, 27 Dec 2026): the words to read, ONE button that sends them to WhatsApp, then what WhatsApp says to each language. The old version stays in use until the
 * new one is approved in that language (the database decides that, not this page). The words are shown as a customer would get them, with a made-up customer and this business's name. Drawn only when there is something to send or to wait for.
 */
export function NewVersions({ words, data: initial, business, submit }: { words: Words; data: Data; business: string; submit: SubmitNewVersions }) {
  const t = makeT(words);
  const [own, setOwn] = React.useState<{ from: Data; data: Data }>({ from: initial, data: initial });
  const data = own.from === initial ? own.data : initial;
  const [busy, setBusy] = React.useState(false);
  const pressed = React.useRef(false); // two quick presses are one: the button is off only after the next paint
  const [failure, setFailure] = React.useState<Failed | null>(null);
  const [said, setSaid] = React.useState<string[]>([]);
  if (data.messages.length === 0) return null;
  const ready = data.messages.filter((m) => m.languages.some((x) => x.state === "new")).length;

  const send = async () => {
    if (pressed.current) return;
    pressed.current = true;
    setBusy(true);
    setFailure(null);
    setSaid([]);
    const r = await submit().catch((): Failed => ({ ok: false, kind: "unavailable", error: t("today.err.generic") }));
    pressed.current = false;
    setBusy(false);
    if (!r.ok) return setFailure(r);
    const later = r.data.failed.filter((f) => LATER.includes(f.code)).length;
    const access = r.data.failed.some((f) => f.code === "not_allowed");
    const other = r.data.failed.filter((f) => !LATER.includes(f.code) && f.code !== "not_allowed").length;
    setSaid([r.data.submitted > 0 || r.data.failed.length === 0 ? t("wa.nv.done") : null, later > 0 ? t("wa.nv.fail.later", { n: later }) : null, access ? t("wa.nv.fail.access") : null, other > 0 ? t("wa.nv.fail.other", { n: other }) : null].filter((s): s is string => s !== null));
    setOwn({ from: initial, data: r.data.versions });
  };

  const filled = (x: VersionLanguage, booked: boolean) => x.text.replaceAll("{{1}}", "Ravi").replaceAll("{{2}}", business).replaceAll("{{3}}", booked ? "Wed 04 Nov, 03:00 PM" : "Sat 07 Nov, 11:00 AM");
  return (
    <Card data-part="new-versions" headingId="new-versions-title" aria-labelledby="new-versions-title" title={ready === 0 ? t("wa.nv.title.sent") : t(ready === 1 ? "wa.nv.title.one" : "wa.nv.title.other", { n: ready })}>
      <p className="m-0 text-[15px] text-muted">{t("wa.nv.note")}</p>
      <ul className="m-0 mt-3 flex list-none flex-col p-0">
        {data.messages.map((m) => (
          <li key={m.replaces} data-version={m.replaces} className="border-t border-line py-4">
            <h3 className="m-0 text-[17px] font-semibold text-ink">{t(`wa.nv.name.${m.replaces}`)}</h3>
            <ul className="m-0 mt-2 flex list-none flex-col gap-3 p-0">
              {m.languages.map((x) => {
                const line = lineOf(x, t);
                return (
                  <li key={x.language} data-language={x.language} data-state={x.state} className="min-w-0">
                    <p className="m-0 flex flex-wrap items-baseline gap-x-3 text-[15px]">
                      <span className="font-semibold text-ink">{t(`today.lang.${x.language}`)}</span>
                      <span className={x.state === "refused" || x.state === "stopped" ? "font-semibold text-brand-text" : "text-muted"}>{t(STATE_WORD[x.state])}</span>
                    </p>
                    <p lang={x.language} className="m-0 mt-1 break-words text-base text-ink">
                      {filled(x, m.replaces === "visit_booked")}
                    </p>
                    {line ? <p className="m-0 mt-1 text-[15px] text-muted">{line}</p> : null}
                  </li>
                );
              })}
            </ul>
          </li>
        ))}
      </ul>
      <FailureNote failure={failure} words={words} own={(code) => waSentence(code, t)} />
      {said.length > 0 ? (
        <p role="status" className="m-0 mb-3 text-base font-medium text-ink">
          {said.join(" ")}
        </p>
      ) : null}
      {data.toSend > 0 ? (
        <button type="button" data-part="send-new-versions" disabled={busy} onClick={() => void send()} className="inline-flex min-h-11 w-full items-center justify-center rounded-xl bg-brand px-4 text-[15px] font-bold text-on-brand disabled:opacity-60 sm:w-auto">
          {busy ? t("dta.btn.working") : t("wa.nv.send")}
        </button>
      ) : null}
    </Card>
  );
}
