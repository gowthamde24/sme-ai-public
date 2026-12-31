"use client";

import * as React from "react";

/** The check page holds Send until the check of the children's names is done (or 8 seconds have passed): the name note, which is read on the server and streams in, tells the page it is done through this. */
export const NameCheckContext = React.createContext<{ done: () => void } | null>(null);

/** Drawn by the streamed name note as soon as it has an answer (a warning, "not complete", or nothing to say). */
export function NameCheckDone() {
  const ctx = React.useContext(NameCheckContext);
  React.useEffect(() => ctx?.done(), [ctx]);
  return null;
}

/** After this many seconds Send opens anyway, with "We could not check every name". */
export const NAME_CHECK_WAIT_MS = 8000;
