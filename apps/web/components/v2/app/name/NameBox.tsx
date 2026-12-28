"use client";

import { useEffect, useId, useRef, useState, useTransition, type FormEvent, type KeyboardEvent } from "react";

import { quietButton } from "@/components/v2/quiet-button";
import { nameProblem, tidyName, type EditNameError, type EditNameResult } from "@/lib/names/edit-name";

import { btnMain, fieldInput } from "../ui";
import type { Words } from "../words";

/** The box of "Edit name": the present name, Save and Cancel. Enter saves, Esc cancels; the same name again just closes; a name that cannot be saved stays in the box with the reason under it. */
export function NameBox({ words, name, save, close }: { words: Words; name: string; save: (name: string) => Promise<EditNameResult>; close: (saved: boolean) => void }) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [value, setValue] = useState(name);
  const [error, setError] = useState<EditNameError | null>(null);
  const [busy, start] = useTransition();
  useEffect(() => input.current?.select(), []);

  const fail = (why: EditNameError) => {
    setError(why);
    input.current?.focus();
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    const tidy = tidyName(value);
    const problem = nameProblem(tidy);
    if (problem) return fail(problem);
    if (tidy === name) return close(false);
    start(async () => {
      const out = await save(tidy).catch((): EditNameResult => ({ ok: false, error: "down" }));
      if (out.ok) close(true);
      else fail(out.error);
    });
  };
  const keys = (e: KeyboardEvent) => {
    if (e.key !== "Escape" || e.nativeEvent.isComposing) return;
    e.stopPropagation(); // the chat closes its wide view on Esc: not while a name is being written
    if (!busy) close(false);
  };
  return (
    <form onSubmit={submit} onKeyDown={keys} noValidate className="flex w-full max-w-md flex-col gap-2" data-part="edit-name-box">
      <label htmlFor={id} className="text-[13px] font-semibold text-ink">
        {words["ename.label"]}
      </label>
      <input
        ref={input}
        id={id}
        type="text"
        dir="auto"
        autoFocus
        autoComplete="off"
        autoCapitalize="words"
        spellCheck={false}
        enterKeyHint="done"
        value={value}
        readOnly={busy}
        onChange={(e) => {
          setValue(e.target.value);
          setError(null);
        }}
        aria-invalid={error !== null}
        aria-describedby={error ? `${id}-why` : undefined}
        className={fieldInput}
      />
      {error ? (
        <p id={`${id}-why`} role="alert" className="m-0 text-[13px] font-semibold text-ink">
          {words[`ename.err.${error}`]}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <button type="submit" className={btnMain} disabled={busy}>
          {words[busy ? "ename.saving" : "ename.save"]}
        </button>
        <button type="button" className={quietButton} disabled={busy} onClick={() => close(false)}>
          {words["ename.cancel"]}
        </button>
      </div>
    </form>
  );
}
