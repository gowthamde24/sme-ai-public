"use client";

import Link from "next/link";
import * as React from "react";

import { say } from "./today-words";

/**
 * The buttons of "Did they ask not to be called?" on a Today row (C1 refusal_to_check, 27 Dec 2026): "Read the call", and two equal, clearly different answers. "They asked not to be called" cannot be taken back, so it asks once
 * more ("Yes, they asked not to be called" / "Go back"); "No, calls are fine" answers at once. A chunk of its own (LazyRefusalButtons): the route-JS budget counts Today's first load.
 */
export function RefusalButtons({ words, href, main, quiet, answer, names }: { words: Readonly<Record<string, string>>; /** the call's person or people ("Lakshmi, Ravi"): with several, the second question names them all */ names: string; href: string; main: string; quiet: string; answer: (a: "asked" | "fine") => void }) {
  const [sure, setSure] = React.useState(false);
  const red = `${quiet} border-red-text! text-red-text!`;
  const set: [string, string, () => void][] = sure
    ? [["yes", red, () => answer("asked")], ["back", quiet, () => setSure(false)]]
    : [["asked", red, () => setSure(true)], ["fine", quiet, () => answer("fine")]];
  return (
    <>
      {sure ? (
        <p className="m-0 w-full text-sm text-ink">{say(words, "today.refusal.sure")}{names.includes(",") ? ` ${say(words, "today.refusal.sure.people", { names })}` : ""}</p>
      ) : (
        <Link prefetch={false} href={href} className={main}>
          {say(words, "today.step.refusal.row")}
        </Link>
      )}
      {set.map(([k, c, f]) => (
        <button key={k} type="button" onClick={f} className={c}>
          {say(words, `today.act.refusal.${k}`)}
        </button>
      ))}
    </>
  );
}
