"use client";

import dynamic from "next/dynamic";
import * as React from "react";

import type { Template } from "@/lib/api/whatsapp";

import { cardBox } from "../Card";
import { makeT, type Words } from "../words";
import type { NewTemplateFormProps } from "./NewTemplateForm";

const load = () => import("./NewTemplateForm").then((m) => m.NewTemplateForm);

/** While the form's own file comes: a quiet box about as high as the form (the middle of what was measured in four languages on phone, tablet and laptop), so what is below it hardly moves. */
function Coming() {
  return <div aria-hidden="true" data-part="new-template-coming" className={`${cardBox} min-h-[1570px] sm:min-h-[1200px] lg:min-h-[845px]`} />;
}
const Form = dynamic<NewTemplateFormProps>(load, { loading: Coming });

/**
 * The "New template" button and, once it is pressed, its form. The form (examples, text box, preview, repairs) is a file of its own that comes with the press: most visits to the page never open it (route-JS budget, scripts/audit-route-js.mjs).
 * A finger or a mouse that comes near the button starts the download. `startOpen`: the page was opened with ?new=1, and the form is drawn with the page.
 */
export function NewTemplate({ onSaved, startOpen = false, ...form }: Omit<NewTemplateFormProps, "onSaved" | "onClose" | "words"> & { words: Words; onSaved: (saved: Template) => void; startOpen?: boolean }) {
  const t = makeT(form.words);
  const [open, setOpen] = React.useState(startOpen);
  const [round, setRound] = React.useState(startOpen ? 1 : 0); // 0 = never opened; a saved form makes room for a fresh one
  const early = () => void load().catch(() => undefined); // (a failed early try is silent: the press tries again)
  return (
    <>
      {open ? null : (
        <p className="m-0">
          <button type="button" className="inline-flex min-h-11 items-center justify-center rounded-lg bg-brand px-4 text-sm font-bold text-on-brand disabled:opacity-60" data-part="new-template" onPointerEnter={early} onFocus={early} onClick={() => (setRound((n) => n || 1), setOpen(true))}>
            {t("wa.tpl.new.open")}
          </button>
        </p>
      )}
      {round > 0 ? (
        // "Not now" only hides it: what was typed is still there when it is opened again
        <div hidden={!open}>
          <Form
            key={round}
            {...form}
            onClose={() => setOpen(false)}
            onSaved={(saved) => {
              setOpen(false);
              setRound((n) => n + 1);
              if (saved) onSaved(saved);
            }}
          />
        </div>
      ) : null}
    </>
  );
}
