"use client";

import { TEXT } from "@/lib/staff/words";

/**
 * The console's error screen: a screen that failed while drawing is replaced by one plain card inside the frame (the menu stays), with "Try again" (which asks the server for the screen again) and the error's reference for
 * support when Next gives one. Never the error's own words. English only, like the rest of the console.
 */
export default function ConsoleError({ error, retry }: { error: Error & { digest?: string }; retry: () => void }) {
  return (
    <div className="sc-card" data-part="console-error" role="alert">
      <div className="sc-ch"><h3>{TEXT.unavailableTitle}</h3></div>
      <p className="sc-empty">{TEXT.unavailableBody}</p>
      {error.digest ? <p className="sc-empty" data-part="reference">{TEXT.reference} <code>{error.digest}</code></p> : null}
      <p className="sc-empty"><button type="button" className="sc-btn sc-primary" onClick={() => retry()}>{TEXT.tryAgain}</button></p>
    </div>
  );
}
