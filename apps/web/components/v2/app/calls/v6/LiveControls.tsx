"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import { EndCall, TakeOver } from "../CallClient";
import { btnMain, btnQuiet, fieldInput } from "../../ui";
import { makeT, type Words } from "../../words";

export type LiveControlsProps = {
  words: Words;
  /** Whisper (Owner, Admin): the server action; null = not drawn */
  whisper: ((text: string) => Promise<{ ok: true } | { ok: false; error: string; why?: string }>) | null;
  /** End call (Owner, Admin) */
  end: (() => Promise<{ ok: true } | { ok: false; error: string }>) | null;
  /** Take over (Owner, Admin, only where the API says this call can be taken over) */
  takeOver: { url: string; tokenUrl: string } | null;
  ringing: boolean;
};

/**
 * The live panel's controls (design system v6): Whisper (real: C1's `POST /calls/{id}/whisper`, only the assistant hears it), Take over (the existing take-over with the microphone, only where the API says it works for this call)
 * and End (the existing End call with its second yes). Every part is the one the call page already has, so what is said, checked and audited is the same.
 */
export function LiveControls({ words, whisper, end, takeOver, ringing }: LiveControlsProps) {
  const t = makeT(words);
  const [text, setText] = React.useState("");
  const [sent, setSent] = React.useState<"idle" | "ok" | "err">("idle");
  const [refused, setRefused] = React.useState<string | null>(null); // the API would not take this note: the sentence for its reason (honesty, price, pressure, secret, scam, advice, or the general one), never "the call may have ended"
  // what was whispered in this panel (the API keeps the last five for the call, so the list does the same): the page cannot show them back, and a person who typed one wants to see it went
  const [said, setSaid] = React.useState<{ at: string; text: string }[]>([]);
  const router = useRouter();
  const [busy, start] = React.useTransition();
  return (
    <section className="flex flex-col gap-3 rounded-xl border border-line bg-surface-2 p-4" data-part="live-controls" aria-label={t("calls6.live.controls")}>
      <div className="flex flex-wrap items-center gap-2">
        {takeOver ? <TakeOver w={words} url={takeOver.url} tokenUrl={takeOver.tokenUrl} /> : null}
        {end ? <EndCall w={words} end={end} ringing={ringing} /> : null}
      </div>
      {whisper ? (
        <form
          className="flex flex-col gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            const words = text.trim();
            if (!words) return;
            start(async () => {
              const r = await whisper(words).catch(() => ({ ok: false as const, error: "down" }));
              setSent(r.ok ? "ok" : "err");
              setRefused(!r.ok && r.error === "not_accepted" ? (("why" in r && r.why) || "other") : null);
              if (r.ok) {
                setText("");
                setSaid((l) => [...l.slice(-4), { at: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }), text: words }]);
                router.refresh(); // read the call again at once: the lines that follow are the assistant's answer to it
              }
            });
          }}
        >
          <label htmlFor="whisper-text" className="text-sm font-semibold">
            {t("calls6.whisper.label")}
          </label>
          <div className="flex gap-2">
            <input id="whisper-text" value={text} maxLength={300} onChange={(e) => (setText(e.target.value), setSent("idle"))} placeholder={t("calls6.whisper.placeholder")} className={fieldInput} />
            <button type="submit" disabled={busy || text.trim() === ""} className={btnMain}>
              {t("calls6.whisper.send")}
            </button>
          </div>
          <p data-part="whisper-skip" className="m-0 text-xs text-muted">
            {t("calls6.whisper.skip")}
          </p>
          {sent === "ok" ? (
            <p role="status" className="m-0 text-sm font-medium text-green-text">
              {t("calls6.whisper.status")}
            </p>
          ) : null}
          {sent === "err" ? (
            <p role="alert" className="m-0 text-sm font-medium text-red-text">
              {t(refused === null ? "calls6.whisper.err" : refused !== "other" && words[`calls6.whisper.err.${refused}`] ? `calls6.whisper.err.${refused}` : "calls6.whisper.err.not_accepted")}
            </p>
          ) : null}
          {said.length > 0 ? (
            <div data-part="whisper-list" className="flex flex-col gap-1">
              <p className="m-0 text-xs font-semibold text-muted">{t("calls6.whisper.list")}</p>
              <ul className="m-0 flex list-none flex-col gap-0.5 p-0 text-sm text-ink">
                {said.map((w, i) => (
                  <li key={`${w.at}-${i}`}>
                    <span className="tabular-nums text-muted">{w.at}</span> {w.text}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </form>
      ) : null}
    </section>
  );
}
