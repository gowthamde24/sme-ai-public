"use client";

import * as React from "react";

/**
 * Fields that hold something of ANOTHER company (an API key, a host, a web address) must never receive the person's own sign-in to this app (owner, 8 Dec 2026: Chrome put the saved e-mail into "API host" and the
 * saved password into "Access key"; Save would have sent them to that company). A browser reads any form with a password field as a sign-in form and ignores autocomplete="off" there. So a key is NOT a password
 * field: it is a text field drawn as dots. Where a browser cannot draw the dots it stays a password field marked "new-password", which is never filled from a saved sign-in.
 */
export const NOT_A_LOGIN = {
  autoComplete: "off",
  autoCorrect: "off",
  autoCapitalize: "off",
  spellCheck: false,
  // the same wish, said to 1Password, LastPass, Bitwarden and Dashlane
  "data-1p-ignore": true,
  "data-lpignore": "true",
  "data-bwignore": true,
  "data-form-type": "other",
} as const;

const canDrawDots = (): boolean => typeof CSS !== "undefined" && typeof CSS.supports === "function" && CSS.supports("-webkit-text-security", "disc");
const never = () => () => undefined;
const stop = (e: React.ClipboardEvent) => e.preventDefault(); // a password field cannot be copied out of either

export const SecretInput = React.forwardRef<HTMLInputElement, Omit<React.InputHTMLAttributes<HTMLInputElement>, "type">>(function SecretInput({ className = "", ...rest }, ref) {
  const dots = React.useSyncExternalStore(never, canDrawDots, () => true);
  return <input {...rest} {...NOT_A_LOGIN} ref={ref} data-secret="" type={dots ? "text" : "password"} autoComplete={dots ? "off" : "new-password"} onCopy={stop} onCut={stop} className={`${className} [-webkit-text-security:disc] placeholder:[-webkit-text-security:none]`} />;
});
