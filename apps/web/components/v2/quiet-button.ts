/**
 * An action that stands alone (an underlined word used to do this): the small quiet button, light border, round corners, 44 px high. Navigation stays a link in the markup; it only looks like a button.
 * Never beside the main button as a second loud one. Links inside a sentence use `inlineLink` (components/v2/app/ui.ts). Kept in a file of its own so a page outside the app (sign-up, sign-in) can use it
 * without loading the app's whole ui module.
 */
export const quietButton = "inline-flex min-h-11 items-center justify-center gap-1.5 rounded-xl border border-edge bg-surface px-3.5 text-[13px] font-semibold text-ink hover:bg-surface-2 disabled:opacity-60";
