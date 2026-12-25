"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import { say, type TodayWords } from "../today/today-words";
import { errorLine, primary } from "../visits/styles";
import type { ItemOutcome } from "./catalogue-types";

/** The last step after the photos: "Show to customers". Nothing is shown before the owner or an admin presses it; then the page is read again and says that the item is shown. */
export function ShowItem({ show, words, href }: { show: () => Promise<ItemOutcome>; words: TodayWords; href: string }) {
  const router = useRouter();
  const [pending, start] = React.useTransition();
  const [problem, setProblem] = React.useState<string | null>(null);
  return (
    <div data-part="show-item" className="flex flex-col items-start gap-2">
      <button
        type="button"
        disabled={pending}
        onClick={() =>
          start(async () => {
            setProblem(null);
            const r = await show().catch(() => ({ ok: false as const, error: say(words, "today.err.generic") }));
            if (!r.ok) return setProblem(r.error);
            router.replace(`${href}?saved=1`);
            router.refresh();
          })
        }
        className={primary}
      >
        {pending ? say(words, "today.act.working") : say(words, "catalogue.item.show")}
      </button>
      {problem ? (
        <p role="alert" className={errorLine}>
          {problem}
        </p>
      ) : null}
    </div>
  );
}
