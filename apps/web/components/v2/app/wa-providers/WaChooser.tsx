"use client";

import { useState } from "react";

import choices from "@/lib/wa-providers/choices.json";

import { SetUpForMe } from "../connect/SetUpForMe";
import { fieldHelp, noteBox } from "../ui";
import { makeT, type Words } from "../words";

type Choice = { id: string; kind: "connect" | "help" };
const CHOICES = choices.choices as readonly Choice[];

/**
 * "How is your WhatsApp set up?" (owner, 9 Dec 2026): eight plain answers, one guide under the chosen one. Nothing here connects anything by itself and nothing says WhatsApp messaging is on: the top line says it is not switched
 * on yet. A provider this page can connect (its card is further down the same page) gets a button that goes to that card; every other answer says "We set this up with you" and offers the request box. Words in four languages.
 */
export function WaChooser({ words }: { words: Words }) {
  const t = makeT(words);
  const [pick, setPick] = useState<string | null>(null);
  const chosen = CHOICES.find((c) => c.id === pick) ?? null;
  return (
    <section data-part="wa-chooser" aria-labelledby="wa-ch-h" className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-4 md:p-5">
      <div>
        <h2 id="wa-ch-h" className="m-0 text-[17px] font-semibold text-ink">{t("wa.ch.title")}</h2>
        <p className={fieldHelp}>{t("wa.ch.sub")}</p>
      </div>
      <fieldset className="m-0 flex flex-col gap-1 border-0 p-0">
        <legend className="sr-only">{t("wa.ch.title")}</legend>
        {CHOICES.map((c) => (
          <label key={c.id} className={`flex min-h-11 cursor-pointer items-center gap-3 rounded-lg border px-3 text-[15px] ${pick === c.id ? "border-ink bg-surface-2" : "border-line"}`}>
            <input type="radio" name="wa-setup" value={c.id} checked={pick === c.id} onChange={() => setPick(c.id)} className="size-5 accent-ink" />
            {t(`wa.ch.${c.id}`)}
          </label>
        ))}
      </fieldset>
      {chosen ? (
        <div data-part="wa-guide" data-choice={chosen.id} role="group" aria-label={t(`wa.ch.${chosen.id}`)} className={`${noteBox} !mt-0 flex flex-col gap-2`}>
          <p className="m-0 text-[15px] text-ink">{t(`wa.ch.${chosen.id}.d`)}</p>
          <p className="m-0 text-[14px] text-muted"><b>{t("wa.ch.need")}</b> {t(`wa.ch.${chosen.id}.need`)}</p>
          {chosen.kind === "connect" ? (
            <p className="m-0">
              <a href={`#wp-${chosen.id}`} data-part="wa-go" className="inline-flex min-h-11 items-center font-semibold text-brand-text underline underline-offset-4">{t("wa.ch.connect", { name: t(`wp.name.${chosen.id}`) })}</a>
            </p>
          ) : (
            <>
              <p className="m-0 text-[15px] font-semibold text-ink">{t("wa.ch.setup")}</p>
              <SetUpForMe tool="whatsapp" words={words} />
            </>
          )}
        </div>
      ) : null}
    </section>
  );
}
