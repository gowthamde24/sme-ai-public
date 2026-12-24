"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import { say, type TodayWords } from "../today/today-words";
import { card, errorLine, okLine } from "../visits/styles";
import type { SetTell } from "./catalogue-types";

/** One switch on the item's page: does the assistant know this item on calls? It alone is saved; the catalogue stays as it is. The parent draws it only when the API sent the field, and gives it a `key` of the saved state. */
export function AssistantSwitch({ on, set, words }: { on: boolean; set: SetTell; words: TodayWords }) {
  const router = useRouter();
  const id = React.useId();
  const [now, setNow] = React.useState(on);
  const [pending, start] = React.useTransition();
  const [said, setSaid] = React.useState<{ ok: boolean; text: string } | null>(null);
  return (
    <div data-part="assistant-switch" className={card}>
      <label className="flex min-h-11 items-center gap-3 text-base font-semibold">
        <input
          type="checkbox"
          role="switch"
          className="size-6 shrink-0 accent-brand-text"
          checked={now}
          disabled={pending}
          aria-describedby={id}
          onChange={(e) => {
            const want = e.target.checked;
            start(async () => {
              setSaid(null);
              const r = await set(want).catch(() => ({ ok: false as const, error: say(words, "today.err.generic") }));
              if (!r.ok) return setSaid({ ok: false, text: r.error });
              setNow(want);
              setSaid({ ok: true, text: say(words, want ? "catalogue.tell.on" : "catalogue.tell.off") });
              router.refresh();
            });
          }}
        />
        {say(words, "catalogue.tell.label")}
      </label>
      <p id={id} className="m-0 text-sm text-muted">
        {say(words, "catalogue.tell.help")}
      </p>
      {said ? (
        <p role={said.ok ? "status" : "alert"} className={said.ok ? okLine : errorLine}>
          {said.text}
        </p>
      ) : null}
    </div>
  );
}
