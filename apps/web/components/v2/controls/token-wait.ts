"use client";

import { type FormEvent, useCallback, useRef, useState } from "react";

/** How long a press waits for Cloudflare's token before it goes on without one. */
export const TOKEN_WAIT_MS = 5000;

/**
 * The person-check box takes a second or two after the page opens to get its token; a password manager fills the form faster. Pressing the button before the token
 * exists would send none, and the server refuses a missing token. This waits for the token, at most `ms`, then goes on with whatever there is (with no token the
 * server answers with its calm sentence, as for a blocked box). `active`: the box is drawn on this form (when it is not, nothing waits).
 *
 * - `onToken`: give it to the Turnstile box.
 * - `wait()`: for a form that sends from script: the token, or null when none came in time.
 * - `onSubmit`: for a form that posts with `action`: holds the press until there is a token (or the wait is over), then submits once more.
 * - `holding`: true while a press waits (the button shows as busy).
 */
export function useTokenWait(active: boolean, ms = TOKEN_WAIT_MS) {
  const token = useRef<string | null>(null);
  const waiters = useRef<((v: string | null) => void)[]>([]);
  const pass = useRef(false);
  const held = useRef(false);
  const [holding, setHolding] = useState(false);

  const onToken = useCallback((v: string | null) => {
    token.current = v;
    const ready = waiters.current;
    waiters.current = [];
    for (const done of ready) done(v);
  }, []);

  const wait = useCallback((): Promise<string | null> => {
    if (!active || token.current) return Promise.resolve(token.current);
    return new Promise((resolve) => {
      const done = (v: string | null) => {
        clearTimeout(timer);
        resolve(v);
      };
      const timer = setTimeout(() => {
        waiters.current = waiters.current.filter((w) => w !== done);
        resolve(token.current);
      }, ms);
      waiters.current.push(done);
    });
  }, [active, ms]);

  const onSubmit = useCallback(
    (e: FormEvent<HTMLFormElement>) => {
      if (pass.current) {
        pass.current = false;
        return;
      }
      if (!active || (token.current && !held.current)) return;
      e.preventDefault();
      if (held.current) return; // a second press while the first one waits
      held.current = true;
      setHolding(true);
      const form = e.currentTarget;
      void wait().then(() => {
        held.current = false;
        setHolding(false);
        pass.current = true;
        form.requestSubmit();
      });
    },
    [active, wait],
  );

  return { onToken, wait, onSubmit, holding };
}
