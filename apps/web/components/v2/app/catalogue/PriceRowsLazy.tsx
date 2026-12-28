"use client";

import * as React from "react";

import type { PriceRows as Rows } from "./PriceRows";

type Props = React.ComponentProps<typeof Rows>;

/**
 * The price rows with their fields load right after the page is up (their code is not part of the price page's first-visit JavaScript: the route has a budget). Until then, and if the script cannot be loaded, the server-drawn rows
 * (`fallback`: photo, name, the price as text, in the final height) stand in their place, so the prices are readable at once. A failed load says so and offers "Try again"; nothing can be typed until the fields work.
 */
export function PriceRowsLazy({ fallback, failedText, retryText, retryClass, ...props }: Props & { /** the rows as the server drew them: an element, never a function (a server component cannot hand a client component a function) */ fallback: React.ReactNode; failedText: string; retryText: string; /** the look of the Try again button, handed down by the server */ retryClass: string }) {
  const [Real, setReal] = React.useState<typeof Rows | null>(null);
  const [failed, setFailed] = React.useState(false);
  const [attempt, setAttempt] = React.useState(0);
  React.useEffect(() => {
    let live = true;
    import("./PriceRows").then(
      (m) => live && (setFailed(false), setReal(() => m.PriceRows)),
      () => live && setFailed(true),
    );
    return () => {
      live = false;
    };
  }, [attempt]);
  if (Real) return <Real {...props} />;
  return (
    <>
      {failed ? (
        <p role="alert" data-part="rows-failed" className="m-0 mb-3 flex flex-wrap items-center gap-3 text-sm text-red-text">
          {failedText}
          <button type="button" className={retryClass} onClick={() => (setFailed(false), setAttempt((n) => n + 1))}>
            {retryText}
          </button>
        </p>
      ) : null}
      {fallback}
    </>
  );
}
